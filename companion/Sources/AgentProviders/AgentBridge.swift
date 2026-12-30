import Foundation

/// Create an instance when the user opts into local connections. Construction
/// alone performs no I/O. After shutdown create a fresh bridge to reconnect.
public actor AgentBridge {
    private let codex: CodexClient
    private let claude: ClaudeClient
    private let folder: BridgeFolder
    private var inFlight: Task<[SessionList], Never>?
    private var latest = [AgentSession]()
    private var notes = [String]()
    private var closed = false
    private var sending = false

    /// Observation mode does not create, activate, update or prune the bridge
    /// directory. It may read already existing, fresh metadata and CLI snapshots.
    public init(observeOnly: Bool = false) {
        var config = ClientConfig.system()
        config.observeOnly = observeOnly
        self.init(config: config)
    }

    init(config: ClientConfig) {
        codex = CodexClient(config)
        claude = ClaudeClient(config)
        folder = config.folder
    }

    public func sessions() async -> [AgentSession] {
        guard !closed, !Task.isCancelled else { return [] }
        if let task = inFlight {
            let results = await task.value
            guard !closed else { return [] }
            return ordered(results)
        }
        do { try folder.pulse() } catch { /* CLI snapshots still work without optional hooks. */ }
        let task = Task { [codex, claude] in
            async let left = codex.sessions()
            async let right = claude.sessions()
            return await [left, right]
        }
        inFlight = task
        let values = await task.value
        inFlight = nil
        guard !closed else { return [] }
        notes = values.map(\.diagnostic)
        latest = ordered(values)
        return latest
    }

    private func ordered(_ results: [SessionList]) -> [AgentSession] {
        results.flatMap(\.rows).map { value in
            var row = value
            if folder.observeOnly { row.canSend = false }
            return row
        }.sorted {
            if $0.provider != $1.provider { return $0.provider == .codex }
            if ($0.phase == .unknown) != ($1.phase == .unknown) { return $0.phase != .unknown }
            if $0.label != $1.label { return $0.label < $1.label }
            return $0.id < $1.id
        }
    }

    public func diagnostics() -> [String] { notes }

    private func bound(_ session: AgentSession) throws -> AgentSession {
        guard !closed, !Task.isCancelled else { throw BridgeError.disconnected }
        guard let row = latest.first(where: { $0.id == session.id && $0.provider == session.provider }),
              row.binding == session.binding else {
            throw BridgeError.expired
        }
        return row
    }

    public func refreshQuota(for session: AgentSession) async throws -> Quota? {
        let row = try bound(session)
        let quota: Quota?
        switch row.provider {
        case .codex: quota = try await codex.quota(for: row)
        case .claude: quota = try await claude.quota(for: row)
        }
        _ = try bound(row)
        return quota
    }

    /// Call only after a local on-screen confirmation of this precise text and
    /// session. A return means queued, not that the agent executed the request.
    public func send(_ text: String, to session: AgentSession) async throws {
        guard !folder.observeOnly else { throw BridgeError.rejected }
        let prompt = try Snapshot.prompt(text)
        let current = try bound(session)
        guard !sending, current.canSend, session.canSend, current.phase == session.phase,
              current.label == session.label else { throw BridgeError.expired }
        sending = true
        defer { sending = false }
        switch current.provider {
        case .codex: try await codex.send(prompt, to: current)
        case .claude: try await claude.send(prompt, to: current)
        }
    }

    public func shutdown() async {
        guard !closed else { return }
        closed = true
        inFlight?.cancel()
        latest.removeAll()
        notes.removeAll()
        folder.stop()
        async let left: Void = codex.shutdown()
        async let right: Void = claude.shutdown()
        _ = await (left, right)
    }
}
