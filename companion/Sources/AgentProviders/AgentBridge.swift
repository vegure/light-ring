import Foundation

/// Create an instance when the user opts into local connections. Construction
/// alone performs no I/O. After shutdown create a fresh bridge to reconnect.
public actor AgentBridge {
    private let codex: CodexClient
    private let folder: BridgeFolder
    private var inFlight: (feed: UUID, task: Task<SessionList, Never>)?
    private var latest = [AgentSession]()
    private var notes = [String]()
    private var closed = false
    private var sending = false
    private var ownsPulse = false
    private let turnTargets: Set<String>?
    private let lane = SessionLane()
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

    /// Read-only with a heartbeat for active Codex Hooks. No task submission.
    public static func monitor(codexSocket: URL? = nil) -> AgentBridge {
        var config = ClientConfig.system()
        config.monitoring = true
        config.monitorSocket = codexSocket
        return AgentBridge(config: config)
    }

    /// Only these two ephemeral roots on this socket. Never fall back to the
    /// default profile, the account index, or quota requests.
    public static func monitorTurns(socket: URL, first: UUID, second: UUID) -> AgentBridge {
        var config = ClientConfig.system()
        config.monitoring = true
        config.monitorSocket = socket
        config.turnTargets = [first.uuidString.lowercased(), second.uuidString.lowercased()]
        return AgentBridge(config: config)
    }

    init(config: ClientConfig) {
        turnTargets = config.turnTargets
        codex = CodexClient(config)
        folder = config.folder
    }

    public func sessions() async -> [AgentSession] {
        guard !closed, !Task.isCancelled else { return [] }
        if listener != nil { return latest }
        if let pending = inFlight {
            let result = await pending.task.value
            guard !closed, pending.feed == folder.feedGeneration else { return [] }
            return ordered(result)
        }
        renewPulse()
        let feed = folder.feedGeneration
        let task = Task { [codex] in await codex.sessions() }
        inFlight = (feed, task)
        let result = await task.value
        if inFlight?.feed == feed { inFlight = nil }
        guard !closed, feed == folder.feedGeneration else { return [] }
        publishUpdates(result)
        return latest
    }

    private func ordered(_ result: SessionList) -> [AgentSession] {
        let feed = folder.feedGeneration
        return result.rows.map { value in
            var row = value
            row.feedGeneration = feed
            if !folder.allowsDelivery || !ownsPulse { row.canSend = false }
            return row
        }.sorted {
            if ($0.phase == .unknown) != ($1.phase == .unknown) { return $0.phase != .unknown }
            if $0.label != $1.label { return $0.label < $1.label }
            return $0.id < $1.id
        }
    }

    public func diagnostics() -> [String] { notes }

    public func observationCounts() -> ObservationCounts { counts }

    /// The ordinary panel and the read-only verifier share this event path.
    public func updates() async -> AsyncStream<SessionUpdate> {
        let (stream, sink) = AsyncStream<SessionUpdate>.makeStream(bufferingPolicy: .bufferingNewest(8))
        guard !closed, listener == nil, !Task.isCancelled else {
            sink.finish()
            return stream
        }
        listener = sink
        sink.onTermination = { [weak self] _ in Task { await self?.shutdown() } }
        // A prior one-shot read was never delivered to this subscriber.
        // Start with a fresh snapshot even when every row is unchanged.
        latest.removeAll()
        notes.removeAll()
        renewPulse()
        watchDirectory()
        await codex.observe { [weak self] in Task { await self?.serviceChanged() } }
        guard !closed else { return stream }
        schedule(immediate: true)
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
        case .hooks:
            counts.fileEvents += 1
            schedule()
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
        schedule()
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
        lane.cancel()
        schedule(immediate: true)
    }

    private func schedule(immediate: Bool = false) {
        guard !closed, listener != nil else { return }
        lane.dirty = true
        guard lane.worker == nil else { return }
        lane.alarm?.cancel()
        lane.worker = Task { [weak self] in
            // Coalesce atomic writes and the matching server notification.
            // This is a leading-edge delay, not a timer extended by each event.
            if !immediate {
                guard await Self.waitForBatch() else { return }
            }
            await self?.read()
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

    private func read() async {
        guard !closed, !Task.isCancelled else { return }
        lane.dirty = false
        counts.codexReads += 1
        let value = await codex.sessions()
        guard !closed, !Task.isCancelled else { return }
        lane.worker = nil
        publishUpdates(value)
        let now = Date()
        let deadline = lane.nextDeadline(for: value, now: now)
        if lane.dirty {
            schedule()
        } else {
            let delay = max(0.06, deadline.timeIntervalSince(now) + 0.03)
            lane.alarm = Task { [weak self] in
                do { try await Task.sleep(for: .seconds(delay), tolerance: .milliseconds(40)) } catch { return }
                guard let self, !Task.isCancelled else { return }
                await self.maintenance()
            }
        }
    }

    private func maintenance() {
        guard !closed, !Task.isCancelled else { return }
        counts.maintenanceReads += 1
        schedule(immediate: true)
    }

    private func publishUpdates(_ result: SessionList) {
        var diagnostics = [result.diagnostic]
        if !ownsPulse && !folder.observeOnly {
            diagnostics.append("未取得本机桥接权限。请检查是否已有其他 Companion 正在运行。")
        }
        let rows = ordered(result)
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
        guard turnTargets == nil else { return nil }
        let row = try bound(session)
        // A quota timeout may have retired the observed proxy. Reconcile
        // its binding even if the failed channel can no longer signal us.
        defer { schedule() }
        let quota = try await codex.quota(for: row)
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
        try await codex.send(prompt, to: current, permit: permit)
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
        lane.cancel()
        inFlight?.task.cancel()
        inFlight = nil
        latest.removeAll()
        notes.removeAll()
        await codex.shutdown()
    }
}
