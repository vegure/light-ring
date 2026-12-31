import Foundation
import Testing
@testable import AgentProviders

@Suite("Recovery heartbeat", .serialized)
struct RecoveryHeartbeatTests {
    private let state = FileManager.default.temporaryDirectory.appendingPathComponent("recovery-" + UUID().uuidString)
    private let id = UUID().uuidString.lowercased()
    private var pulse: URL { state.appendingPathComponent("active") }

    // Simulate only the heartbeat's age. No sleeping Mac or live CLI required.
    private func expire() throws {
        try FileManager.default.setAttributes([.modificationDate: Date().addingTimeInterval(-2192)],
                                              ofItemAtPath: pulse.path)
    }

    @Test(arguments: [false, true])
    func recheckBeforeFirstSnapshot(takenOver: Bool) async throws {
        defer { try? FileManager.default.removeItem(at: state) }
        let bridge = AgentBridge(config: ClientConfig(codex: nil, claude: nil, state: state, monitoring: true))
        let peer = ClientConfig(codex: nil, claude: nil, state: state, monitoring: true).folder
        let updates = await bridge.updates()
        defer { withExtendedLifetime(updates) {} }
        try #require(await bridge.ownsObservation())
        let hook: Object = ["kind": "hook", "id": id, "at": Date().timeIntervalSince1970, "event": "UserPromptSubmit"]
        try JSONSerialization.data(withJSONObject: hook).write(to: state.appendingPathComponent("codex-hook-\(id).json"),
                                                               options: .atomic)
        try expire()
        if takenOver { try peer.pulse() }
        let expectedOwner = try Data(contentsOf: pulse)

        await bridge.resetFeed()
        let owns = await bridge.ownsObservation()
        #expect(owns == !takenOver)
        // Await both providers, well before the first scheduled heartbeat.
        for _ in 0..<100 {
            if await bridge.diagnostics().count >= 2 { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        let notes = await bridge.diagnostics()
        let rows = await bridge.sessions()
        #expect(notes.count >= 2)
        #expect(notes.contains { $0.contains("桥接权限") } == takenOver)
        #expect(rows.map(\.id) == (takenOver ? [] : [id]))
        #expect(rows.allSatisfy { $0.phase == .running && !$0.canSend })
        #expect(try Data(contentsOf: pulse) == expectedOwner)
        #expect(await bridge.observationCounts().pulses == 0)
        await bridge.shutdown()
        #expect(peer.hasCurrentPulse() == takenOver)
    }

    @Test func staleConfirmationCannotRenewAnExpiredPulse() async throws {
        defer { try? FileManager.default.removeItem(at: state) }
        let config = ClientConfig(codex: nil, claude: nil, state: state)
        let bridge = AgentBridge(config: config)
        _ = await bridge.sessions()
        let lease = UUID().uuidString.lowercased()
        let mod: Object = ["kind": "mod", "id": id, "at": Date().timeIntervalSince1970,
                           "lease": lease, "status": "idle", "canSend": true]
        try JSONSerialization.data(withJSONObject: mod).write(to: state.appendingPathComponent("claude-mod-\(id).json"))
        let row = try #require(await bridge.sessions().first { $0.canSend })
        // No receiver. Even a buggy implementation must never reach a real pipe.
        try Data().write(to: state.appendingPathComponent("send-\(id)-\(lease)"))
        try expire()
        await #expect(throws: BridgeError.expired) { try await bridge.send("fixture", to: row) }
        #expect(!config.folder.hasCurrentPulse())
        await bridge.shutdown()
    }

    @Test(arguments: [false, true])
    func snapshotsFenceOldConfirmationsAfterBrokenLeaseOrReset(reset: Bool) async throws {
        defer { try? FileManager.default.removeItem(at: state) }
        let bridge = AgentBridge(config: ClientConfig(codex: nil, claude: nil, state: state))
        _ = await bridge.sessions()
        let lease = UUID().uuidString.lowercased()
        let mod: Object = ["kind": "mod", "id": id, "at": Date().timeIntervalSince1970,
                           "lease": lease, "status": "idle", "canSend": true]
        try JSONSerialization.data(withJSONObject: mod).write(to: state.appendingPathComponent("claude-mod-\(id).json"))
        let original = try #require(await bridge.sessions().first { $0.canSend })
        let same = try #require(await bridge.sessions().first { $0.canSend })
        #expect(original.feedGeneration != nil && same.feedGeneration == original.feedGeneration)
        if reset { await bridge.resetFeed() } else { try expire() }
        let fresh = try #require(await bridge.sessions().first { $0.canSend })
        #expect(fresh.binding == original.binding && fresh.feedGeneration != original.feedGeneration)
        // A regression cannot block on a pipe or accidentally reach a receiver.
        try Data().write(to: state.appendingPathComponent("send-\(id)-\(lease)"))
        await #expect(throws: BridgeError.expired) { try await bridge.send("fixture", to: original) }
        await #expect(throws: BridgeError.expired) { try await bridge.refreshQuota(for: original) }
        #expect(try await bridge.refreshQuota(for: fresh) == nil)
        await bridge.shutdown()
    }

    @Test func futureHeartbeatDisablesDeliveryWithoutPermittingTakeover() throws {
        defer { try? FileManager.default.removeItem(at: state) }
        let owner = ClientConfig(codex: nil, claude: nil, state: state).folder
        let peer = ClientConfig(codex: nil, claude: nil, state: state).folder
        try owner.pulse()
        let generation = owner.feedGeneration
        let permit = BridgeFolder.DeliveryPermit(owner: owner, feed: generation)
        let original = try Data(contentsOf: pulse)
        try FileManager.default.setAttributes([.modificationDate: Date().addingTimeInterval(60)],
                                              ofItemAtPath: pulse.path)
        #expect(!owner.hasCurrentPulse())
        #expect(throws: BridgeError.expired) {
            try permit.commit(until: Deadline(1)) { Issue.record("Future heartbeat allowed delivery") }
        }
        #expect(throws: BridgeError.expired) { try owner.pulse(requireCurrent: true) }
        #expect(throws: BridgeError.unavailable) { try peer.pulse() }
        peer.stop()
        #expect(try Data(contentsOf: pulse) == original)
        #expect(try !owner.pulse())
        #expect(owner.hasCurrentPulse() && owner.feedGeneration != generation)
        #expect(throws: BridgeError.expired) { try permit.check() }
        owner.stop()
    }

    @Test func committedOrStoppedPermitCannotSubmitAgain() throws {
        defer { try? FileManager.default.removeItem(at: state) }
        let owner = ClientConfig(codex: nil, claude: nil, state: state).folder
        try owner.pulse()
        let permit = BridgeFolder.DeliveryPermit(owner: owner, feed: owner.feedGeneration)
        var submissions = 0
        #expect(throws: BridgeError.unknownDelivery) {
            try permit.commit(until: Deadline(1)) {
                submissions += 1
                throw BridgeError.unknownDelivery
            }
        }
        #expect(throws: BridgeError.expired) {
            try permit.commit(until: Deadline(1)) { submissions += 1 }
        }
        let next = BridgeFolder.DeliveryPermit(owner: owner, feed: owner.feedGeneration)
        owner.stop()
        #expect(throws: BridgeError.disconnected) {
            try next.commit(until: Deadline(1)) { submissions += 1 }
        }
        #expect(submissions == 1)
    }
}
