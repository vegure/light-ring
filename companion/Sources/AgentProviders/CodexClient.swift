import Foundation

struct SessionList: Sendable {
    let rows: [AgentSession]
    let diagnostic: String
}

/// Mutable RPC state is exclusively owned by queue, including teardown.
final class CodexClient: @unchecked Sendable {
    private let queue = SerialCLI(.codex)
    private let limitQueue = SerialCLI(.codex)
    private let executable: URL?
    private let desktopNetwork: (@Sendable (Deadline) -> [String: String])?
    private let monitorSocket: URL?
    private let folder: BridgeFolder
    private var server: CodexRPC?
    private var retryProxy = Date.distantPast
    private var retryCLI = Date.distantPast
    private var observedLimits: Quota?
    private var accountRevision = 0
    private var binding = UUID()
    private var visible = Set<String>()
    private var index = Set<String>()
    private var latestRequest = UUID()

    init(_ config: ClientConfig) {
        executable = config.codex
        desktopNetwork = config.desktopNetwork
        monitorSocket = config.monitoring ? config.monitorSocket : nil
        folder = config.folder
    }

    func shutdown() async {
        async let stopLimits: Void = limitQueue.close()
        await queue.close { self.clear() }
        await stopLimits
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
        binding = UUID()
    }

    private func connection(_ deadline: Deadline) throws -> CodexRPC {
        guard let executable else { throw BridgeError.unavailable }
        if server?.running == false { clear() }
        if server?.shared != true && Date() >= retryProxy {
            retryProxy = Date().addingTimeInterval(monitorSocket == nil ? 45 : 2)
            do {
                let shared = try CodexRPC(executable: executable, shared: true,
                                          deadline: deadline.limited(to: monitorSocket == nil ? 1 : 2),
                                          socket: monitorSocket)
                clear()
                server = shared
            } catch {
                if monitorSocket != nil { throw error }
            }
        }
        if let server { return server }
        guard monitorSocket == nil else { throw BridgeError.unavailable }
        guard Date() >= retryCLI else { throw BridgeError.unavailable }
        try deadline.check()
        retryCLI = Date().addingTimeInterval(10)
        let network = desktopNetwork?(deadline) ?? [:]
        let local = try CodexRPC(executable: executable, shared: false, deadline: deadline, network: network)
        server = local
        return local
    }

    private func read(_ id: String, _ server: CodexRPC, _ deadline: Deadline) throws -> AgentSession {
        let response = try server.request("thread/read", ["threadId": id, "includeTurns": false], deadline)
        guard let row = response["thread"] as? Object, let session = Snapshot.codex(row, now: Date(), shared: server.shared),
              id == session.id else { throw BridgeError.invalidSnapshot }
        return session
    }

    private func list(_ server: CodexRPC, deadline: Deadline) throws -> [String: AgentSession] {
        var rows = [String: AgentSession]()
        var params: Object = ["limit": 12, "sortKey": "updated_at",
                              "currentAccountOnly": true, "useStateDbOnly": true]
        var loaded = Set<String>()
        if server.shared {
            let result = try server.request("thread/loaded/list", ["limit": 32], deadline)
            guard let data = result["data"] as? [String] else { throw BridgeError.invalidSnapshot }
            loaded = Set(data.prefix(32).compactMap(Snapshot.uuid))
            if !loaded.isEmpty {
                params["includedThreadIds"] = loaded.sorted()
                params["limit"] = 32
            }
        }
        // Keep only current-account indexed metadata. This avoids N+1 requests and
        // asks the store not to repair its database by scanning chat transcripts.
        let response = try server.request("thread/list", params, deadline)
        guard let list = response["data"] as? [Object] else { throw BridgeError.invalidSnapshot }
        for row in list.prefix(32) {
            guard let id = Snapshot.uuid(row["id"]), loaded.isEmpty || loaded.contains(id) else { continue }
            rows[id] = Snapshot.codex(row, now: Date(), shared: loaded.contains(id))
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
            guard let raw = response["thread"] as? Object, raw["parentThreadId"] as? String == nil,
                  raw["forkedFromId"] as? String == nil, raw["attachedToThreadId"] as? String == nil,
                  var live = Snapshot.codex(raw, now: Date(), shared: true), live.id == id else { continue }
            if raw["ephemeral"] as? Bool != true {
                // An interactive CLI can allocate a non-ephemeral root before
                // its first turn. Do not expose any unindexed history/labels.
                guard raw["ephemeral"] as? Bool == false, raw["preview"] as? String == "",
                      Snapshot.uuid(raw["sessionId"]) == id, live.phase == .idle,
                      let created = Snapshot.number(raw["createdAt"]),
                      (-2...600).contains(Date().timeIntervalSince1970 - created) else { continue }
                live.label = "Codex · 新会话"
            }
            live.canSend = false
            rows[id] = live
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
        let unavailable = SessionList(rows: [], diagnostic: "Codex · 本机服务不可用")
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
            for record in folder.records(for: .codex, now: Date()) where record.kind == "hook" {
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
            return SessionList(rows: values, diagnostic: status)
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

    func send(_ text: String, to session: AgentSession) async throws {
        try await queue.perform { [self] deadline in
            guard let executable, Snapshot.uuid(session.id) == session.id else { throw BridgeError.expired }
            let rpc = try connection(deadline)
            let current = try read(session.id, rpc, deadline)
            guard current.canSend, session.source == .shared, session.binding == binding,
                  rpc.accountRevision == accountRevision, index.contains(session.id),
                  current.phase == session.phase, current.phase == .idle || current.phase == .running else {
                throw BridgeError.expired
            }
            try deadline.check()
            do {
                // No shell or --resume. Success only attests queue acceptance.
                _ = try ClientProcess.run(executable, ["queue", "--thread", session.id, "--message", text],
                                          until: deadline)
            } catch { throw BridgeError.unknownDelivery }
        }
    }
}
