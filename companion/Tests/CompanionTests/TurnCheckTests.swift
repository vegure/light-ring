import AgentProviders
import Foundation
import RingCore
import Testing
@testable import Companion

@Suite("Read-only Codex turn observer") @MainActor
struct TurnCheckTests {
    @Test func identifiesBothLiveThreadsAcrossReorderingAndRejectsAnotherBinding() throws {
        let a = UUID(), b = UUID(), binding = UUID()
        let input = "\(a.uuidString) \(b.uuidString.lowercased())"
        let pair = try #require(TurnCheck.Targets(input))
        #expect(TurnCheck.Targets(a.uuidString) == nil)
        #expect(TurnCheck.Targets(input + " extra") == nil)
        #expect(TurnCheck.Targets("\(a.uuidString) \(a.uuidString.lowercased())") == nil)
        func session(_ id: UUID) -> AgentSession {
            var s = AgentSession(id: id.uuidString.lowercased(), provider: .codex, label: "Test",
                                 phase: .idle, binding: binding)
            s.source = .shared
            return s
        }
        let first = session(a), second = session(b)
        #expect(pair.match([second, first], binding: nil)?.0 == first)
        #expect(pair.match([first, second], binding: binding)?.1 == second)
        #expect(pair.match([first, second], binding: UUID()) == nil)
        #expect(pair.match([first, session(UUID())], binding: binding) == nil)
        #expect(pair.match([first, first], binding: binding) == nil)
        #expect(pair.match([first, second, session(UUID())], binding: binding) == nil)
        var wrong = second
        wrong.source = .hook
        #expect(pair.match([first, wrong], binding: binding) == nil)
        wrong = second
        wrong.binding = UUID()
        #expect(pair.match([first, wrong], binding: nil) == nil)
        wrong = second
        wrong.canSend = true
        #expect(pair.match([first, wrong], binding: binding) == nil)
    }

    @Test func validatesAnimationAtMultipleTimesAndRejectsUnrelatedFrames() {
        for phase: AgentPhase in [.idle, .running, .approval, .success, .stopped] {
            let row = AgentSession(id: "test", provider: .codex, label: "Test", phase: phase)
            let frame = RingSnapshot(session: row, token: 1)
            let demo = RingSnapshot(session: row, token: 1, demo: true)
            let other: AgentPhase = phase == .idle ? .running : .idle
            #expect(TurnCheck.validPixels(frame, phase: phase, cap: 30))
            #expect(!TurnCheck.validPixels(frame, phase: other, cap: 30))
            #expect(!TurnCheck.validPixels(frame, phase: phase, cap: 0))
            #expect(!TurnCheck.validPixels(demo, phase: phase, cap: 30))
        }
        // Same running phase and token, but a separate progress strip on the
        // outer ring. The pixel check must reject this even if the blue dot moves.
        let row = AgentSession(id: "test", provider: .codex, label: "Test", phase: .running)
        let overlay = RingSnapshot(session: row, token: 1, progress: WorkProgress(1, of: 2))
        #expect(!TurnCheck.validPixels(overlay, phase: .running, cap: 30))
    }
}
