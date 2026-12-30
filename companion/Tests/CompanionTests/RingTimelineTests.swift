import AgentProviders
import Foundation
import RingCore
import SwiftUI
import Testing
@testable import Companion

@Suite("Virtual ring redraw schedule")
struct RingTimelineTests {
    private let start = Date(timeIntervalSinceReferenceDate: 800_000_000)

    private func frame(_ phase: AgentPhase, quota: Bool = false, mic: Int? = nil) -> RingSnapshot {
        let row = AgentSession(id: "test", provider: .codex, label: "Test", phase: phase)
        return RingSnapshot(session: row, token: 1, quota: quota, microphone: mic)
    }

    private func clock(_ phase: AgentPhase, reduced: Bool = false) throws -> RingTimeline {
        try #require(RingTimeline(frame: frame(phase), began: start, cap: 30, reduced: reduced))
    }

    @Test func staticFramesNeedNoClock() {
        for overlay in [frame(.running, quota: true), frame(.idle, mic: 50)] {
            #expect(RingTimeline(frame: overlay, began: start, cap: 30, reduced: false) == nil)
        }
        #expect(RingTimeline(frame: frame(.running), began: start, cap: 0, reduced: false) == nil)
        let blocked = frame(.approval, quota: true, mic: 50)
        #expect(RingTimeline(frame: blocked, began: start, cap: 30, reduced: false)?.phase == .approval)
    }

    @Test func darkIntervalsAreSkippedAndRestoringDoesNotRestartThePulse() throws {
        let timeline = try clock(.idle)
        let ticks = timeline.entries(from: start, mode: .normal).prefix(32).map(timeline.milliseconds)
        #expect(ticks.filter { $0 < 6000 }.count == 30)
        #expect(ticks.contains(1200) && ticks.contains(6000))
        #expect(!ticks.contains { $0 > 1200 && $0 < 6000 })
        let restored = timeline.entries(from: start + 26.75, mode: .normal).prefix(2)
        #expect(restored.map(timeline.milliseconds) == [26750, 30000])
        let reduced = try clock(.running, reduced: true)
        let coarse = reduced.entries(from: start, mode: .normal).prefix(3)
        #expect(coarse.map(reduced.milliseconds) == [0, 400, 800])
    }

    @Test func discreteChangesMatchFirmwarePixels() throws {
        for phase: AgentPhase in [.unknown, .approval, .failed, .success, .stopped] {
            let timeline = try clock(phase)
            let state = frame(phase)
            let updates = Set(timeline.entries(from: start, mode: .normal).prefix(25).map(timeline.milliseconds))
            var shown = RingRenderer.rgb(state, milliseconds: 0, cap: 30)
            // At 6 seconds success and stopped have both returned to the idle pulse.
            for ms: UInt32 in 0..<6000 {
                let expected = RingRenderer.rgb(state, milliseconds: ms, cap: 30)
                if updates.contains(ms) { shown = expected }
                if shown != expected {
                    Issue.record("Missed \(phase) transition at \(ms) ms")
                    break
                }
            }
        }
    }
}
