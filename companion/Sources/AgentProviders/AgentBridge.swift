import Foundation

/// Create an instance when the user opts into local connections. Construction
/// alone performs no I/O. After shutdown create a fresh bridge to reconnect.
public actor AgentBridge {
    private let codex: CodexClient
    private let claude: ClaudeClient
    private let folder: BridgeFolder
    public nonisolated let codexOnly: Bool
    private var inFlight: (feed: UUID, task: Task<[SessionList], Never>)?
    private var latest = [AgentSession]()
    private var notes = [String]()
    private var closed = false
    private var sending = false
    private var ownsPulse = false
    private let turnTargets: Set<String>?
    private var lanes = [Provider: SessionLane]()
    private var listener: AsyncStream<SessionUpdate>.Continuation?
    private var directory: BridgeDirectory?
    private var presence: Task<Void, Never>?
    private var counts = ObservationCounts()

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
        turnTargets = config.turnTargets
        codexOnly = config.turnTargets != nil
        codex = CodexClient(config)
        claude = ClaudeClient(config)
        folder = config.folder
    }

    public func sessions() async -> [AgentSession] {
        guard !closed, !Task.isCancelled else { return [] }
        if listener != nil { return latest }
        if let pending = inFlight {
            let results = await pending.task.value
            guard !closed, pending.feed == folder.feedGeneration else { return [] }
            return ordered(results)
        }
        renewPulse()
        let feed = folder.feedGeneration
        let task = Task { [codex, claude, codexOnly] in
            if codexOnly { return [await codex.sessions()] }
            async let left = codex.sessions()
            async let right = claude.sessions()
            return await [left, right]
        }
        inFlight = (feed, task)
        let values = await task.value
        if inFlight?.feed == feed { inFlight = nil }
        guard !closed, feed == folder.feedGeneration else { return [] }
        notes = values.map(\.diagnostic)
        if !ownsPulse && !folder.observeOnly {
            notes.append("未取得本机桥接权限。请检查是否已有其他 Companion 正在运行。")
        }
        latest = ordered(values)
        return latest
    }

    private func ordered(_ results: [SessionList]) -> [AgentSession] {
        let feed = folder.feedGeneration
        return results.flatMap(\.rows).map { value in
            var row = value
            row.feedGeneration = feed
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

    public func observationCounts() -> ObservationCounts { counts }

    /// The ordinary panel and the read-only verifier share this event path.
    /// A slow provider must not hold up the other provider's snapshot.
    public func updates() async -> AsyncStream<SessionUpdate> {
        let (stream, sink) = AsyncStream<SessionUpdate>.makeStream(bufferingPolicy: .bufferingNewest(8))
        guard !closed, listener == nil, !Task.isCancelled else {
            sink.finish()
            return stream
        }
        listener = sink
        sink.onTermination = { [weak self] _ in Task { await self?.shutdown() } }
        renewPulse()
        lanes[.codex] = SessionLane()
        if !codexOnly { lanes[.claude] = SessionLane() }
        watchDirectory()
        await codex.observe { [weak self] in Task { await self?.serviceChanged() } }
        guard !closed else { return stream }
        for provider in lanes.keys { schedule(provider, full: true, immediate: true) }
        presence = Task { [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(for: .seconds(5), tolerance: .milliseconds(300)) } catch { return }
                guard let self else { return }
                await self.maintainPresence()
            }
        }
        return stream
    }

    private func watchDirectory() {
        guard directory == nil, !closed, ownsPulse || folder.observeOnly else { return }
        directory = BridgeDirectory(folder, targets: turnTargets) { [weak self] change in
            Task { await self?.directoryChanged(change) }
        }
    }

    private func directoryChanged(_ change: BridgeDirectory.Change) {
        guard !closed else { return }
        switch change {
        case let .provider(provider):
            guard lanes[provider] != nil else { return }
            counts.fileEvents += 1
            schedule(provider)
        case .detached:
            directory?.cancel()
            directory = nil
            ownsPulse = false
            rebuildFeed()
        }
    }

    private func serviceChanged() {
        guard !closed else { return }
        counts.serviceEvents += 1
        schedule(.codex)
    }

    private func maintainPresence() {
        guard !closed else { return }
        let changed = renewPulse()
        counts.pulses += 1
        let watched = directory != nil
        watchDirectory()
        if changed || (!watched && directory != nil) {
            rebuildFeed()
        } else {
            listener?.yield(.alive)
        }
    }

    /// A wake or ownership transition requires a fresh binding check. Do not
    /// replay the pre-suspend selection or any cached authorization.
    public func resetFeed() {
        guard !closed else { return }
        rebuildFeed(renew: true)
    }

    private func rebuildFeed(renew: Bool = false) {
        folder.invalidateFeed()
        inFlight?.task.cancel()
        inFlight = nil
        if renew, listener != nil {
            renewPulse()
            watchDirectory()
        }
        latest.removeAll()
        notes.removeAll()
        listener?.yield(.snapshot([], []))
        for (provider, lane) in lanes {
            lane.result = nil
            lane.worker?.cancel()
            lane.worker = nil
            schedule(provider, full: true, immediate: true)
        }
    }

    private func schedule(_ provider: Provider, full: Bool = false, immediate: Bool = false) {
        guard !closed, let lane = lanes[provider] else { return }
        lane.dirty = true
        lane.force = lane.force || full
        guard lane.worker == nil else { return }
        lane.alarm?.cancel()
        lane.worker = Task { [weak self] in
            // Coalesce atomic writes and the matching server notification.
            // This is a leading-edge delay, not a timer extended by each event.
            if !immediate {
                guard await Self.waitForBatch() else { return }
            }
            await self?.read(provider)
        }
    }

    private static func waitForBatch() async -> Bool {
        guard !Task.isCancelled else { return false }
        let deadline = DispatchTime.now() + .milliseconds(15)
        let timer = DispatchSource.makeTimerSource(flags: .strict, queue: .global())
        // Cancelling the worker ends the stream wait even if no event has fired.
        let (ticks, sink) = AsyncStream<Void>.makeStream(bufferingPolicy: .bufferingNewest(1))
        timer.setEventHandler { sink.yield(()) }
        timer.schedule(deadline: deadline)
        timer.activate()
        defer { timer.cancel(); sink.finish() }
        for await _ in ticks {
            guard !Task.isCancelled else { return false }
            if DispatchTime.now() >= deadline { return true }
            timer.schedule(deadline: deadline)
        }
        return false
    }

    private func read(_ provider: Provider) async {
        guard !closed, !Task.isCancelled, let lane = lanes[provider] else { return }
        let full = provider == .codex || lane.force || lane.reconcile <= Date()
        lane.force = false
        lane.dirty = false
        let value: SessionList
        switch provider {
        case .codex:
            counts.codexReads += 1
            value = await codex.sessions()
        case .claude:
            if full { counts.claudeLaunches += 1 }
            value = await claude.sessions(localOnly: !full)
        }
        guard !closed, !Task.isCancelled else { return }
        lane.worker = nil
        lane.result = value
        publishUpdates()
        let now = Date()
        let deadline = lane.nextDeadline(for: value, full: full, now: now)
        if lane.dirty {
            schedule(provider)
        } else {
            let delay = max(0.06, deadline.timeIntervalSince(now) + 0.03)
            lane.alarm = Task { [weak self] in
                do { try await Task.sleep(for: .seconds(delay), tolerance: .milliseconds(40)) } catch { return }
                guard let self, !Task.isCancelled else { return }
                await self.maintenance(provider)
            }
        }
    }

    private func maintenance(_ provider: Provider) {
        guard !closed, !Task.isCancelled else { return }
        counts.maintenanceReads += 1
        schedule(provider, immediate: true)
    }

    private func publishUpdates() {
        let results = Provider.allCases.compactMap { lanes[$0]?.result }
        var diagnostics = results.map(\.diagnostic)
        if !ownsPulse && !folder.observeOnly {
            diagnostics.append("未取得本机桥接权限。请检查是否已有其他 Companion 正在运行。")
        }
        let rows = ordered(results)
        // Advancing liveness timestamps alone must not invalidate SwiftUI.
        let changed = diagnostics != notes || !rows.elementsEqual(latest) { current, prior in
            var comparable = prior
            comparable.updatedAt = current.updatedAt
            return comparable == current
        }
        latest = rows
        notes = diagnostics
        if changed { listener?.yield(.snapshot(rows, diagnostics)) }
    }

    /// A missed lease is a change even when the same generation reacquires it.
    @discardableResult
    private func renewPulse() -> Bool {
        let owned = ownsPulse
        do {
            let continued = try folder.pulse()
            ownsPulse = !folder.observeOnly
            return ownsPulse && (!owned || !continued)
        } catch {
            ownsPulse = false
            return owned
        }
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
        guard session.feedGeneration == folder.feedGeneration,
              let row = latest.first(where: { $0.id == session.id && $0.provider == session.provider }),
              row.feedGeneration == session.feedGeneration, row.binding == session.binding else {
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
        case .codex:
            // A quota timeout may have retired the observed proxy. Reconcile
            // its binding even if the failed channel can no longer signal us.
            defer { schedule(.codex) }
            quota = try await codex.quota(for: row)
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
        do { try folder.pulse(requireCurrent: true) }
        catch {
            ownsPulse = false
            rebuildFeed()
            throw error
        }
        guard let feed = current.feedGeneration, !sending, current.canSend, session.canSend, current.phase == session.phase,
              current.label == session.label else { throw BridgeError.expired }
        let permit = BridgeFolder.DeliveryPermit(owner: folder, feed: feed)
        sending = true
        defer { sending = false }
        switch current.provider {
        case .codex: try await codex.send(prompt, to: current, permit: permit)
        case .claude: try await claude.send(prompt, to: current, permit: permit)
        }
    }

    /// AppKit's termination callback may be the last synchronous code the
    /// process executes. Revoke the capability before asynchronous CLI cleanup.
    public nonisolated func revokePulse() { folder.stop() }

    public func shutdown() async {
        guard !closed else { return }
        closed = true
        revokePulse()
        listener?.finish()
        listener = nil
        directory?.cancel()
        directory = nil
        presence?.cancel()
        presence = nil
        for lane in lanes.values { lane.cancel() }
        lanes.removeAll()
        inFlight?.task.cancel()
        inFlight = nil
        latest.removeAll()
        notes.removeAll()
        async let left: Void = codex.shutdown()
        async let right: Void = claude.shutdown()
        _ = await (left, right)
    }
}
