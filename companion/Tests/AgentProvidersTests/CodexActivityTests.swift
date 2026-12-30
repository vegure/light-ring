import Foundation
import Testing
@testable import AgentProviders

@Suite("Codex root lifecycle")
struct CodexActivityTests {
    private let epoch = Date(timeIntervalSince1970: 1_800_000_000)

    private func hook(_ phase: AgentPhase, _ seconds: Double, turn: String? = "first",
                      began: Double? = nil) -> BridgeFolder.Record {
        let session = AgentSession(id: "test", provider: .codex, label: "test", phase: phase,
                                   updatedAt: epoch.addingTimeInterval(seconds))
        return .init(session: session, kind: "hook", lease: nil, quotaAt: nil, invalidatedAt: nil,
                     turn: turn, beganAt: epoch + (began ?? seconds))
    }

    @Test func explicitEndOnlyAndNoReplayAfterANewTurn() {
        var state = CodexActivity(since: epoch)
        let end = hook(.success, 1)
        #expect(state.display(.idle, sawActivity: false, hook: end, now: epoch + 1) == .idle)
        #expect(state.display(.running, sawActivity: true, hook: end, now: epoch + 2) == .running)
        #expect(state.display(.idle, sawActivity: false, hook: end, now: epoch + 3) == .idle)
        #expect(state.display(.idle, sawActivity: false, hook: hook(.success, 4, turn: nil), now: epoch + 4) == .idle)
        let done = hook(.success, 5, turn: "second")
        #expect(state.display(.idle, sawActivity: true, hook: done, now: epoch + 5) == .success)
        #expect(state.display(.idle, sawActivity: false, hook: done, now: epoch + 6) == .success)
        #expect(state.display(.running, sawActivity: true, hook: done, now: epoch + 7) == .running)
        #expect(state.display(.idle, sawActivity: false, hook: done, now: epoch + 8) == .idle)
    }

    @Test func busyPrecedesStopAndMatchingCancellationIsRetained() {
        var state = CodexActivity(since: epoch)
        let running = hook(.running, 0)
        let cancelled = hook(.stopped, 3)
        #expect(state.display(.running, sawActivity: true, hook: running, now: epoch) == .running)
        #expect(state.display(.approval, sawActivity: true, hook: hook(.success, 1, turn: "old"), now: epoch + 1) == .approval)
        #expect(state.display(.idle, sawActivity: false, hook: nil, now: epoch + 2) == .idle)
        #expect(state.display(.idle, sawActivity: false, hook: cancelled, now: epoch + 3) == .stopped)
        #expect(state.display(.idle, sawActivity: false, hook: cancelled, now: epoch + 12) == .idle)

        var early = CodexActivity(since: epoch)
        let finish = hook(.success, 1)
        #expect(early.display(.running, sawActivity: true, hook: finish, now: epoch + 1) == .running)
        #expect(early.display(.idle, sawActivity: false, hook: finish, now: epoch + 2) == .success)
        #expect(early.display(.failed, sawActivity: false, hook: finish, now: epoch + 3) == .failed)
        #expect(early.display(.idle, sawActivity: false, hook: finish, now: epoch + 4) == .idle)
    }

    @Test func rejectsPreviousBindingAndLateDuplicatesOnANewTurn() {
        var state = CodexActivity(since: epoch + 2)
        let stale = hook(.success, 1, began: 0)
        #expect(state.display(.running, sawActivity: true, hook: stale, now: epoch + 2) == .running)
        #expect(state.display(.idle, sawActivity: false, hook: stale, now: epoch + 3) == .idle)
        let late = hook(.success, 4, began: 0)
        #expect(state.display(.idle, sawActivity: false, hook: late, now: epoch + 4) == .idle)
        let done = hook(.success, 5, turn: "new", began: 4.5)
        #expect(state.display(.idle, sawActivity: true, hook: done, now: epoch + 5) == .success)
        #expect(state.display(.running, sawActivity: true, hook: nil, now: epoch + 6) == .running)
        let replay = hook(.success, 7, turn: "new", began: 6)
        #expect(state.display(.idle, sawActivity: false, hook: replay, now: epoch + 7) == .idle)
    }

    @Test func hookArrivingMidSnapshotBelongsToTheNextSample() {
        var state = CodexActivity(since: epoch)
        let started = hook(.running, 1.1)
        // The first row still said idle when sampled at t=1. The Hook and
        // status broadcast arrived while the other rows were being read.
        #expect(state.display(.idle, sawActivity: true, hook: started, now: epoch + 1) == .idle)
        #expect(state.display(.running, sawActivity: false, hook: started, now: epoch + 2) == .running)
        let end = hook(.stopped, 2.5, began: 1.1)
        #expect(state.display(.idle, sawActivity: false, hook: end, now: epoch + 3) == .stopped)
    }
}
