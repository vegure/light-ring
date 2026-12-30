import AgentProviders
import Foundation
import RingCore
import SwiftUI
import Testing
@testable import Companion

@Suite("Virtual ring animation")
struct RingAnimationTests {
    private let start = Date(timeIntervalSinceReferenceDate: 800_000_000)

    private func frame(_ phase: AgentPhase, progress: WorkProgress? = nil,
                       quota: Bool = false, microphone: Int? = nil) -> RingSnapshot {
        let row = AgentSession(id: "test", provider: .codex, label: "Test", phase: phase)
        return RingSnapshot(session: row, token: 1, progress: progress, quota: quota, microphone: microphone)
    }

    private func timeline(_ frame: RingSnapshot, _ mode: RingDisplayMode,
                          cap: UInt32 = 30, reduced: Bool = false) -> RingTimeline? {
        RingTimeline(frame: frame, began: start, cap: cap, reduced: reduced, display: mode)
    }

    // Reconstruct discrete playback independently. Compare the three raw bytes
    // directly so a channel transposition in RingLight cannot hide itself.
    private func check(_ loop: RingLoop, fps: Int, period: Int) {
        let tracks = loop.tracks()
        let label = "\(loop.clock.phase) \(fps) Hz \(loop.cap) mA progress=\(loop.frame.packet[10])/\(loop.frame.packet[12])"
        guard loop.clock.fps == fps, loop.duration == Double(period) / 1000, tracks.count == 76 else {
            Issue.record("Invalid loop dimensions: \(label)")
            return
        }
        for track in tracks {
            guard track.first?.fraction == 0, let final = track.last, final.fraction < 1,
                  zip(track, track.dropFirst()).allSatisfy({
                      $0.0.fraction < $0.1.fraction && $0.0.light != $0.1.light
                  }) else {
                Issue.record("Non-discrete track: \(label)")
                return
            }
        }
        let count = period * fps / 1000
        var times = (0...count).map { Double($0) / Double(count) }
        // The exact end of the idle pulse is between 24 Hz samples.
        if loop.clock.phase == .idle { times.append(1.2 / 6) }
        for time in times {
            let ms = UInt32((time * Double(period)).rounded())
            let expected = RingRenderer.rgb(loop.frame, milliseconds: ms, cap: loop.cap)
            let instant = time == 1 ? 0 : time
            for (index, track) in tracks.enumerated() {
                let offset = index * 3
                guard let pixel = track.last(where: { $0.fraction <= instant + 1e-12 })?.light,
                      pixel.r == expected[offset], pixel.g == expected[offset + 1],
                      pixel.b == expected[offset + 2] else {
                    Issue.record("RGB mismatch: \(label), \(ms) ms, LED \(index)")
                    return
                }
            }
        }
    }

    @Test func compressedTracksMatchEveryFirmwareSampleIncludingTheSeam() throws {
        let periods: [(AgentPhase, Int)] = [(.running, 7000), (.waitingService, 2500),
                                            (.waitingUser, 2000), (.idle, 6000)]
        for mode in [RingDisplayMode.standard, .saver] {
            for (phase, period) in periods where mode == .standard || phase != .idle {
                for progress in [nil, WorkProgress(1, of: 12), WorkProgress(8, of: 12)] {
                    let state = frame(phase, progress: progress)
                    // All nonzero picker settings plus a deliberately tight limiter.
                    for cap: UInt32 in [2, 10, 15, 20, 30, 100] {
                        let clock = try #require(timeline(state, mode, cap: cap))
                        let loop = try #require(RingLoop(clock, frame: state, cap: cap))
                        check(loop, fps: mode == .standard ? 24 : 18, period: period)
                    }
                }
            }
        }
    }

    @Test func saverFinishesEachCueThenHoldsTheDimIdleFrame() throws {
        let idle = frame(.idle)
        #expect(timeline(idle, .saver) == nil)
        let dim = RingRenderer.rgb(idle, milliseconds: 0, cap: 30)
        let cues: [(AgentPhase, [UInt32])] = [(.success, [0, 500, 1000, 1500]), (.stopped, [0, 1200])]
        for (phase, ticks) in cues {
            let state = frame(phase)
            let clock = try #require(timeline(state, .saver))
            #expect(RingLoop(clock, frame: state, cap: 30) == nil)
            #expect(clock.entries(from: start, mode: .normal).prefix(8).map(clock.milliseconds) == ticks)
            let end = try #require(ticks.last)
            #expect(clock.previewTime(end - 1) == end - 1)
            for t in [end, end + 200, 6543] {
                #expect(RingRenderer.rgb(state, milliseconds: clock.previewTime(t), cap: 30) == dim)
            }
        }
    }

    @Test func backgroundAndOverlaysSleepButApprovalKeepsBothFlashes() throws {
        for phase in [AgentPhase.idle, .running, .waitingService, .waitingUser, .approval,
                      .unknown, .success, .stopped, .failed] {
            #expect(timeline(frame(phase), .background) == nil)
        }
        for mode in [RingDisplayMode.standard, .saver] {
            #expect(timeline(frame(.running), mode, cap: 0) == nil)
            #expect(timeline(frame(.running, quota: true), mode) == nil)
            #expect(timeline(frame(.waitingUser, microphone: 34), mode) == nil)
            let approval = frame(.approval, quota: true, microphone: 34)
            let clock = try #require(timeline(approval, mode))
            #expect(RingLoop(clock, frame: approval, cap: 30) == nil)
            let ticks = clock.entries(from: start, mode: .normal).prefix(5).map(clock.milliseconds)
            #expect(ticks == [0, 170, 300, 470, 1500])
        }
    }

    @Test func reducedMotionSkipsLoopsAndRestoringKeepsTheOriginalClock() throws {
        for mode in [RingDisplayMode.standard, .saver] {
            let state = frame(.running)
            let reduced = try #require(timeline(state, mode, reduced: true))
            #expect(RingLoop(reduced, frame: state, cap: 30) == nil)
            let resumed = start + 14.35
            let ticks = reduced.entries(from: resumed, mode: .normal).prefix(3).map(reduced.milliseconds)
            #expect(ticks == [14350, 14750, 15150])
            let clock = try #require(timeline(state, mode))
            #expect(clock.entries(from: resumed, mode: .lowFrequency).prefix(3).map(clock.milliseconds) == ticks)
            #expect(clock.milliseconds(at: start - 1) == 0)
        }
    }
}
