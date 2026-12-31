import Foundation

struct SessionList: Sendable {
    let rows: [AgentSession]
    let diagnostic: String
    var unavailable = false
    var expires: Date?
}

/// Mutable RPC state is exclusively owned by queue, including teardown.
final class CodexClient: @unchecked Sendable {
    private let queue = SerialCLI(.codex)
    private let limitQueue = SerialCLI(.codex)
    private let executable: URL?
    private let desktopNetwork: (@Sendable (Deadline) -> [String: String])?
    private let monitorSocket: URL?
    private let turnTargets: Set<String>?
    private var codexOnly: Bool { turnTargets != nil }
    private let folder: BridgeFolder
    private var server: CodexRPC?
    private var retryProxy = Date.distantPast
    private var retryCLI = Date.distantPast
    private var usedColdRetry = false
    private var observedLimits: Quota?
    private var accountRevision = 0
    private var binding = UUID()
    private var visible = Set<String>()
    private var index = Set<String>()
    private var newRoots = Set<String>()
    private var activity = [String: CodexActivity]()
    private var latestRequest = UUID()
    private var notifications: (@Sendable () -> Void)?

    init(_ config: ClientConfig) {
        executable = config.codex
        desktopNetwork = config.desktopNetwork
        monitorSocket = config.monitoring ? config.monitorSocket : nil
        turnTargets = config.turnTargets
        folder = config.folder
    }

    func shutdown() async {
        async let stopLimits: Void = limitQueue.close()
        await queue.close { self.notifications = nil; self.clear() }
        await stopLimits
    }

    func observe(_ notify: @escaping @Sendable () -> Void) async {
        try? await queue.perform { [self] _ in
            guard notifications == nil else { return }
            notifications = notify
            if let server, server.shared {
                do { try listen(server) } catch { clear() }
            }
        }
    }

    private func listen(_ rpc: CodexRPC) throws {
        guard let notifications else { return }
        try rpc.observe(on: queue.ioQueue, changed: notifications) { [weak self, weak rpc] in
            guard let self, let rpc, server === rpc else { return }
            clear()
            // Bound reconnect attempts if a daemon keeps dropping the proxy.
            retryProxy = Date().addingTimeInterval(1)
            // Avoid launching an unrelated stdio instance in this short gap.
            retryCLI = retryProxy
            notifications()
        }
    }

    private func clear() {
        // A previously initialized transport may have unread bytes or a partial
        // frame after timeout. Never reuse it. Initial startup failures keep
        // their backoff; established connections can reconnect on the next poll.
        if let server {
            retryCLI = .distantPast
            if server.shared { retryProxy = .distantPast }
        }
        server?.close()
        server = nil
        observedLimits = nil
        accountRevision = 0
        visible.removeAll()
        index.removeAll()
        newRoots.removeAll()
        activity.removeAll()
        binding = UUID()
    }

    private func connection(_ deadline: Deadline) throws -> CodexRPC {
        guard let executable else { throw BridgeError.unavailable }
        guard !codexOnly || monitorSocket != nil else { throw BridgeError.unavailable }
        if server?.running == false { clear() }
        if server?.shared != true && Date() >= retryProxy {
            let started = Date()
            do {
                let shared = try CodexRPC(executable: executable, shared: true,
                                          deadline: deadline.limited(to: monitorSocket == nil ? 1 : 2),
                                          socket: monitorSocket)
                try deadline.check()
                try listen(shared)
                clear()
                server = shared
                usedColdRetry = false
            } catch {
                // A replaced read must not suppress the next generation's
                // startup or launch a fallback on behalf of a cancelled task.
                try deadline.check()
                if monitorSocket != nil {
                    retryProxy = started + 2
                    throw error
                }
                if error as? BridgeError == .timeout && !usedColdRetry {
                    // Keep the one-second handshake limit. Only a cold timeout
                    // earns one early recheck after falling back to stdio.
                    usedColdRetry = true
                    retryProxy = Date() + 1
                } else {
                    retryProxy = started + 45
                }
            }
        }
        if let server { return server }
        guard monitorSocket == nil else { throw BridgeError.unavailable }
        guard Date() >= retryCLI else { throw BridgeError.unavailable }
        try deadline.check()
        let started = Date()
        let network = desktopNetwork?(deadline) ?? [:]
        do {
            let local = try CodexRPC(executable: executable, shared: false, deadline: deadline, network: network)
            server = local
            return local
        } catch {
            // An actual startup timeout still counts as a failure. A cancelled
            // deadline propagates instead and leaves the next read eligible.
            do { try deadline.check() } catch BridgeError.timeout {}
            retryCLI = started + 10
            throw error
        }
    }

    private func read(_ id: String, _ server: CodexRPC, _ deadline: Deadline) throws -> AgentSession {
        let response = try server.request("thread/read", ["threadId": id, "includeTurns": false], deadline)
        guard let row = response["thread"] as? Object, let session = Snapshot.codex(row, now: Date(), shared: server.shared),
              id == session.id else { throw BridgeError.invalidSnapshot }
        return session
    }

    private func list(_ server: CodexRPC, deadline: Deadline) throws -> [String: AgentSession] {
        // Reading multiple roots is not atomic. A new Hook after the first
        // read belongs to the next sample, even if this poll still sees idle.
        let sampledAt = Date()
        var rows = [String: AgentSession]()
        var roots = Set<String>()
        let revision = server.accountRevision
        server.beginSnapshot()
        if revision != accountRevision {
            newRoots.removeAll()
            activity.removeAll()
        }
        var params: Object = ["limit": 12, "sortKey": "updated_at",
                              "currentAccountOnly": true, "useStateDbOnly": true]
        var loaded = Set<String>()
        if server.shared {
            let result = try server.request("thread/loaded/list", ["limit": 32], deadline)
            guard let data = result["data"] as? [String] else { throw BridgeError.invalidSnapshot }
            loaded = Set(data.prefix(32).compactMap(Snapshot.uuid))
            if let turnTargets {
                guard data.count == 2, loaded.count == 2, loaded == turnTargets,
                      result["nextCursor"] == nil || result["nextCursor"] is NSNull else {
                    throw BridgeError.invalidSnapshot
                }
            }
            if !loaded.isEmpty {
                params["includedThreadIds"] = loaded.sorted()
                params["limit"] = 32
            }
        }
        // Keep only current-account indexed metadata. This avoids N+1 requests and
        // asks the store not to repair its database by scanning chat transcripts.
        newRoots.formIntersection(loaded)
        // The dedicated turn observer reads only loaded ephemeral roots on
        // the specified socket. It never opens the account's thread directory.
        if !codexOnly && (monitorSocket == nil || !loaded.isEmpty) {
            let response = try server.request("thread/list", params, deadline)
            guard let list = response["data"] as? [Object] else { throw BridgeError.invalidSnapshot }
            for row in list.prefix(32) {
                guard let id = Snapshot.uuid(row["id"]), loaded.isEmpty || loaded.contains(id) else { continue }
                rows[id] = Snapshot.codex(row, now: Date(), shared: loaded.contains(id))
                if loaded.contains(id), Snapshot.isRoot(row, id: id) { roots.insert(id) }
            }
        }
        index = Set(rows.keys)
        // The official state DB omits new empty and ephemeral sessions.
        // Only ask the same live server about IDs it has just advertised.
        // Never fetch turns, resume a thread or grant delivery based on this.
        for id in loaded.subtracting(index).sorted().prefix(32) {
            let response: Object
            do {
                response = try server.request("thread/read", ["threadId": id, "includeTurns": false], deadline)
            } catch BridgeError.unavailable { continue } // unloaded during the snapshot
            guard let raw = response["thread"] as? Object, Snapshot.isRoot(raw, id: id),
                  var live = Snapshot.codex(raw, now: Date(), shared: true), live.id == id else { continue }
            if raw["ephemeral"] as? Bool != true {
                // An interactive CLI can allocate a non-ephemeral root before
                // its first turn. Do not expose any unindexed history/labels.
                guard !codexOnly, raw["ephemeral"] as? Bool == false,
                      newRoots.contains(id) || (raw["preview"] as? String == "" && live.phase == .idle),
                      let created = Snapshot.number(raw["createdAt"]),
                      (-2...600).contains(Date().timeIntervalSince1970 - created) else { continue }
                newRoots.insert(id)
            }
            roots.insert(id)
            live.canSend = false
            rows[id] = live
        }
        guard server.accountRevision == revision else { throw BridgeError.expired }
        server.confirmSnapshot(rows, revision: revision)
        newRoots.formIntersection(roots)
        // Keep the display label stable when a fresh CLI root enters the
        // index. Never change the binding or relax the delivery check for it.
        for id in newRoots { rows[id]?.label = "Codex · 新会话" }
        activity = activity.filter { roots.contains($0.key) }
        let starts = server.takeActivity()
        let records = roots.isEmpty ? [] : folder.records(for: .codex, now: sampledAt, only: roots)
        for id in roots {
            guard var row = rows[id], row.source == .shared else {
                activity[id] = nil
                continue
            }
            let hook = records.first { $0.kind == "hook" && $0.session.id == id }
            let phase = activity[id, default: CodexActivity(since: sampledAt)].display(
                row.phase, sawActivity: starts.contains(id), hook: hook, now: sampledAt)
            if phase != row.phase {
                row.phase = phase
                row.updatedAt = activity[id]?.endedAt ?? row.updatedAt
                row.canSend = false
                rows[id] = row
            }
        }
        visible = Set(rows.keys)
        if server.accountRevision != accountRevision {
            accountRevision = server.accountRevision
            binding = UUID()
            observedLimits = nil
        }
        if let update = server.takeLimits(), observedLimits != nil {
            observedLimits = Snapshot.quota(update, provider: .codex, observed: Date(), now: Date())
        }
        if var cached = observedLimits {
            let now = Date()
            if let date = cached.short?.resetsAt, date <= now { cached.short = nil }
            if let date = cached.weekly?.resetsAt, date <= now { cached.weekly = nil }
            observedLimits = now.timeIntervalSince(cached.observedAt) < 90 && (cached.short != nil || cached.weekly != nil)
                ? cached : nil
        }
        return rows
    }

    func sessions() async -> SessionList {
        let unavailable = SessionList(rows: [], diagnostic: "Codex · 本机服务不可用", unavailable: true)
        return (try? await queue.perform { [self] deadline in
            var rows = [String: AgentSession]()
            var status = executable == nil ? "Codex · 未找到 CLI" : unavailable.diagnostic
            do {
                let rpc = try connection(deadline)
                rows = try list(rpc, deadline: deadline)
                status = rpc.shared ? "Codex · 本机共享服务" : "Codex · 独立服务，活动状态依赖 Hooks"
            } catch {
                if monitorSocket != nil {
                    let stage = server == nil ? "连接" : "会话列表"
                    let reason = (error as? RPCFailure)?.diagnostic ?? (error as? BridgeError)?.errorDescription
                    status = "Codex · " + stage + "失败 · " + (reason ?? "未知原因")
                }
                clear()
            }
            // Never supplement a pinned endpoint with another client's Hooks.
            let fallback = monitorSocket == nil && !codexOnly ? folder.records(for: .codex, now: Date()) : []
            for record in fallback where record.kind == "hook" {
                let id = record.session.id
                if let value = rows[id], value.phase != .unknown { continue }
                var session = record.session
                if let indexed = rows[id] { session.label = indexed.label }
                // A Hook's session_id may be shared by a thread tree. Only
                // direct, loaded root threads can authorize a delivery target.
                session.canSend = false
                rows[id] = session
            }
            let values = rows.values.map { value in
                var row = value
                if visible.contains(row.id) {
                    row.quota = observedLimits
                    row.binding = binding
                }
                return row
            }
            let hooks = values.filter { $0.source == .hook }.count
            if hooks != 0 { status = "Codex · Hooks 已连接 \(hooks) 个会话" }
            // Slow stdio startup may have already crossed the retry deadline.
            let nextProxy = server?.shared == false ? retryProxy : nil
            return SessionList(rows: values, diagnostic: status, unavailable: server == nil && executable != nil,
                               expires: nextProxy)
        }) ?? unavailable
    }

    private enum LimitRead: Sendable {
        case result(Quota?)
        case local(URL, [String: String])
    }

    func quota(for session: AgentSession) async throws -> Quota? {
        let request = UUID()
        let read: LimitRead = try await queue.perform({ [self] deadline in
            latestRequest = request
            observedLimits = nil
            guard let expected = session.binding, visible.contains(session.id),
                  expected == binding else { return .result(nil) }
            let rpc = try connection(deadline)
            guard expected == binding else { throw BridgeError.expired }
            // An existing daemon cannot inherit the GUI's loopback proxy. For
            // an indexed session use a dedicated, official read-only client.
            // Never switch servers for a pinned socket or an ephemeral thread.
            if rpc.shared, monitorSocket == nil, index.contains(session.id), let executable,
               let network = desktopNetwork?(deadline), network["HTTPS_PROXY"] != nil {
                return .local(executable, network)
            }
            do {
                let quota = try rpc.limits(deadline)
                guard accountRevision == rpc.accountRevision else { throw BridgeError.expired }
                observedLimits = quota
                return .result(quota)
            } catch {
                // Fully decoded application errors leave framing intact. An
                // interrupted read or account change retires this connection.
                if error as? BridgeError != .unavailable || rpc.accountRevision != accountRevision {
                    clear()
                }
                throw error
            }
        }, seconds: 8)
        switch read {
        case let .result(quota): return quota
        case let .local(executable, network):
            // Keep session polling and Hooks responsive while waiting for the network.
            let quota = try await limitQueue.perform({ deadline in
                let local = try CodexRPC(executable: executable, shared: false, deadline: deadline, network: network)
                defer { local.close() }
                let revision = local.accountRevision
                try local.requireCurrentThread(session.id, deadline)
                guard revision == local.accountRevision else { throw BridgeError.expired }
                let value = try local.limits(deadline)
                try local.requireCurrentThread(session.id, deadline)
                guard revision == local.accountRevision else { throw BridgeError.expired }
                return value
            }, seconds: 8)
            return try await queue.perform { [self] deadline in
                guard latestRequest == request, let rpc = server, rpc.shared, rpc.running,
                      session.binding == binding, index.contains(session.id) else { throw BridgeError.expired }
                do {
                    try rpc.requireCurrentThread(session.id, deadline)
                    guard rpc.accountRevision == accountRevision else { throw BridgeError.expired }
                } catch {
                    clear()
                    throw error
                }
                _ = rpc.takeLimits()
                observedLimits = quota
                return quota
            }
        }
    }

    func send(_ text: String, to session: AgentSession, permit: BridgeFolder.DeliveryPermit) async throws {
        try await queue.perform { [self] deadline in
            try permit.check()
            guard let executable, Snapshot.uuid(session.id) == session.id else { throw BridgeError.expired }
            let rpc = try connection(deadline)
            let current: AgentSession
            do {
                current = try read(session.id, rpc, deadline)
            } catch {
                // Interrupted preflight reads can leave a late reply on the pipe.
                // No delivery has been attempted. Never retry the send here.
                if error as? BridgeError != .unavailable || rpc.accountRevision != accountRevision {
                    clear()
                }
                throw error
            }
            guard current.canSend, session.source == .shared, session.binding == binding,
                  rpc.accountRevision == accountRevision, index.contains(session.id),
                  current.phase == session.phase, current.phase == .idle || current.phase == .running else {
                throw BridgeError.expired
            }
            var attempted = false
            do {
                // No shell or --resume. Success only attests queue acceptance.
                _ = try ClientProcess.run(executable, ["queue", "--thread", session.id, "--message", text],
                                          until: deadline) { process in
                    try permit.commit(until: deadline) {
                        attempted = true
                        try process.run()
                    }
                }
            } catch {
                if attempted { throw BridgeError.unknownDelivery }
                throw error
            }
        }
    }
}
