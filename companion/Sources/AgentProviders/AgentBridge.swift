import Foundation

/// Create an instance when the user opts into local connections. Construction
/// alone performs no I/O. After shutdown create a fresh bridge to reconnect.
public actor AgentBridge {
    private let codex: CodexClient
    private let claude: ClaudeClient
    private let folder: BridgeFolder
    public nonisolated let codexOnly: Bool
    private var inFlight: Task<[SessionList], Never>?
    private var latest = [AgentSession]()
    private var notes = [String]()
    private var closed = false
    private var sending = false
    private var ownsPulse = false

    /// Observation mode does not create, activate, update or prune the bridge
    /// directory. It may read already existing, fresh metadata and CLI snapshots.
    public init(observeOnly: Bool = false) {
        var config = ClientConfig.system()
        config.observeOnly = observeOnly
        self.init(config: config)
    }

    /// Read-only with a heartbeat for active Hooks and the local Claude Mod.
    /// No voice/text submission, no Claude quota or identity requests.
    public static func monitor(codexSocket: URL? = nil) -> AgentBridge {
        var config = ClientConfig.system()
        config.monitoring = true
        config.monitorSocket = codexSocket
        return AgentBridge(config: config)
    }

    /// Only these two ephemeral roots on this socket. Never fall back to the
    /// default profile, the account index, quota requests or another CLI.
    public static func monitorTurns(socket: URL, first: UUID, second: UUID) -> AgentBridge {
        var config = ClientConfig.system()
        config.monitoring = true
        config.monitorSocket = socket
        config.turnTargets = [first.uuidString.lowercased(), second.uuidString.lowercased()]
        return AgentBridge(config: config)
    }

    init(config: ClientConfig) {
        codexOnly = config.turnTargets != nil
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
        renewPulse()
        let task = Task { [codex, claude, codexOnly] in
            if codexOnly { return [await codex.sessions()] }
            async let left = codex.sessions()
            async let right = claude.sessions()
            return await [left, right]
        }
        inFlight = task
        let values = await task.value
        inFlight = nil
        guard !closed else { return [] }
        notes = values.map(\.diagnostic)
        if !ownsPulse && !folder.observeOnly {
            notes.append("未取得本机桥接权限。请检查是否已有其他 Companion 正在运行。")
        }
        latest = ordered(values)
        return latest
    }

    private func ordered(_ results: [SessionList]) -> [AgentSession] {
        results.flatMap(\.rows).map { value in
            var row = value
            if !folder.allowsDelivery || !ownsPulse { row.canSend = false }
            if folder.monitoring && row.provider == .claude { row.quota = nil }
            return row
        }.sorted {
            if $0.provider != $1.provider { return $0.provider == .codex }
            if ($0.phase == .unknown) != ($1.phase == .unknown) { return $0.phase != .unknown }
            if $0.label != $1.label { return $0.label < $1.label }
            return $0.id < $1.id
        }
    }

    public func diagnostics() -> [String] { notes }

    private func renewPulse() {
        do {
            try folder.pulse()
            ownsPulse = !folder.observeOnly
        } catch { ownsPulse = false }
    }

    public func beginObservation() -> Bool {
        guard !closed, folder.monitoring else { return false }
        renewPulse()
        return ownsObservation()
    }

    /// Acceptance must never attest to an observer running on somebody else's
    /// delivery-enabled heartbeat.
    public func ownsObservation() -> Bool {
        !closed && folder.monitoring && ownsPulse && folder.hasCurrentPulse()
    }

    private func bound(_ session: AgentSession) throws -> AgentSession {
        guard !closed, !Task.isCancelled else { throw BridgeError.disconnected }
        guard let row = latest.first(where: { $0.id == session.id && $0.provider == session.provider }),
              row.binding == session.binding else {
            throw BridgeError.expired
        }
        return row
    }

    public func refreshQuota(for session: AgentSession) async throws -> Quota? {
        // The live turn observer only consumes lifecycle metadata.
        guard !codexOnly else { return nil }
        let row = try bound(session)
        let quota: Quota?
        switch row.provider {
        case .codex: quota = try await codex.quota(for: row)
        case .claude:
            guard !folder.monitoring else { return nil }
            quota = try await claude.quota(for: row)
        }
        _ = try bound(row)
        return quota
    }

    /// Call only after a local on-screen confirmation of this precise text and
    /// session. A return means queued, not that the agent executed the request.
    public func send(_ text: String, to session: AgentSession) async throws {
        guard folder.allowsDelivery else { throw BridgeError.rejected }
        let prompt = try Snapshot.prompt(text)
        let current = try bound(session)
        guard ownsPulse else { throw BridgeError.rejected }
        try folder.pulse()
        guard !sending, current.canSend, session.canSend, current.phase == session.phase,
              current.label == session.label else { throw BridgeError.expired }
        sending = true
        defer { sending = false }
        switch current.provider {
        case .codex: try await codex.send(prompt, to: current)
        case .claude: try await claude.send(prompt, to: current)
        }
    }

    /// AppKit's termination callback may be the last synchronous code the
    /// process executes. Revoke the capability before asynchronous CLI cleanup.
    public nonisolated func revokePulse() { folder.stop() }

    public func shutdown() async {
        guard !closed else { return }
        closed = true
        inFlight?.cancel()
        latest.removeAll()
        notes.removeAll()
        revokePulse()
        async let left: Void = codex.shutdown()
        async let right: Void = claude.shutdown()
        _ = await (left, right)
    }
}
