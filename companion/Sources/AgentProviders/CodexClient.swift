import Foundation

struct SessionList: Sendable {
    let rows: [AgentSession]
    let diagnostic: String
}

/// Mutable RPC state is exclusively owned by queue, including teardown.
final class CodexClient: @unchecked Sendable {
    private let queue = SerialCLI(.codex)
    private let executable: URL?
    private let folder: BridgeFolder
    private var server: CodexRPC?
    private var retryProxy = Date.distantPast
    private var retryCLI = Date.distantPast
    private var observedLimits: Quota?
    private var accountRevision = 0
    private var binding = UUID()
    private var visible = Set<String>()

    init(_ config: ClientConfig) {
        executable = config.codex
        folder = config.folder
    }

    func shutdown() async {
        await queue.close { self.clear() }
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
        binding = UUID()
    }

    private func connection(_ deadline: Deadline) throws -> CodexRPC {
        guard let executable else { throw BridgeError.unavailable }
        if server?.running == false { clear() }
        if server?.shared != true && Date() >= retryProxy {
            retryProxy = Date().addingTimeInterval(45)
            if let shared = try? CodexRPC(executable: executable, shared: true, deadline: deadline.limited(to: 1)) {
                clear()
                server = shared
            }
        }
        if let server { return server }
        guard Date() >= retryCLI else { throw BridgeError.unavailable }
        try deadline.check()
        retryCLI = Date().addingTimeInterval(10)
        let local = try CodexRPC(executable: executable, shared: false, deadline: deadline)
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
                clear()
            }
            for record in folder.records(for: .codex, now: Date()) where record.kind == "hook" {
                let id = record.session.id
                if let value = rows[id], value.phase != .unknown { continue }
                var session = record.session
                // A matching local summary and a recent live hook are both required.
                session.canSend = rows[id] != nil && (session.phase == .idle || session.phase == .running)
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
            return SessionList(rows: values, diagnostic: status)
        }) ?? unavailable
    }

    func quota(for session: AgentSession) async throws -> Quota? {
        try await queue.perform({ [self] deadline in
            observedLimits = nil
            guard let expected = session.binding, visible.contains(session.id),
                  expected == binding else { return nil }
            let rpc = try connection(deadline)
            guard expected == binding else { throw BridgeError.expired }
            let result: Object
            do {
                do {
                    result = try rpc.request("account/rateLimits/read",
                                             ["excludeResetCreditDetails": true], deadline)
                } catch RPCFailure.unsupportedParameters {
                    // Older protocol: retry only an explicit invalid-params
                    // reply. Never repeat a slow request or grant any credits.
                    result = try rpc.request("account/rateLimits/read", nil, deadline)
                }
                _ = rpc.takeLimits()
                guard accountRevision == rpc.accountRevision else { throw BridgeError.expired }
            } catch {
                // Fully decoded application errors leave framing intact. An
                // interrupted read or account change retires this connection.
                if error as? BridgeError != .unavailable || rpc.accountRevision != accountRevision {
                    clear()
                }
                throw error
            }
            let date = Date()
            observedLimits = Snapshot.quota(result, provider: .codex, observed: date, now: date)
            return observedLimits
        }, seconds: 8)
    }

    func send(_ text: String, to session: AgentSession) async throws {
        try await queue.perform { [self] deadline in
            guard let executable, Snapshot.uuid(session.id) == session.id else { throw BridgeError.expired }
            let rpc = try connection(deadline)
            var current = try read(session.id, rpc, deadline)
            if current.phase == .unknown,
               let hook = folder.records(for: .codex, now: Date()).first(where: {
                   $0.kind == "hook" && $0.session.id == session.id
               }) {
                current = hook.session
            }
            guard session.binding == binding, rpc.accountRevision == accountRevision, visible.contains(session.id),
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
