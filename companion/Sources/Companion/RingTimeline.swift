import AppKit
import AgentProviders
import Combine
import RingCore
import SwiftUI

/// Wake at the next change in lr_agent_render. The C engine still selects the
/// actual pixels. A restored window samples the original phase clock.
struct RingTimeline: TimelineSchedule, Hashable {
    let began: Date
    let phase: AgentPhase
    let reduced: Bool
    let display: RingDisplayMode

    init?(frame: RingSnapshot, began: Date, cap: UInt32, reduced: Bool,
          display: RingDisplayMode = .standard) {
        // Microphone and quota overlays change only with the incoming frame.
        guard display != .background, cap > 0, frame.packet[3] & 3 == 0,
              let phase = AgentPhase(rawValue: frame.packet[2]) else { return nil }
        guard display != .saver || phase != .idle else { return nil }
        self.display = display
        self.began = began
        self.phase = phase
        self.reduced = reduced
    }

    func milliseconds(at date: Date) -> UInt32 {
        let elapsed = max(0, date.timeIntervalSince(began)) * 1000
        return UInt32(truncatingIfNeeded: Int(elapsed.rounded()))
    }

    var fps: Int { display == .saver ? 18 : 24 }

    /// The slower display keeps the first, dim idle frame. Preserve the full
    /// success / interrupted cue before stopping on the same dim frame.
    func previewTime(_ time: UInt32) -> UInt32 {
        if display == .saver, (phase == .success && time >= 1500) ||
            (phase == .stopped && time >= 1200) { return 6000 }
        return time
    }

    private func interval(at time: UInt32) -> TimeInterval? {
        func edge(_ period: UInt32, _ times: UInt32...) -> TimeInterval {
            let t = time % period
            let next = times.first { $0 > t } ?? period
            return Double(next - t) / 1000
        }
        switch phase {
        case .running, .waitingUser, .waitingService: return 1.0 / Double(fps)
        case .unknown: return edge(4000, 350)
        case .approval: return edge(1500, 170, 300, 470)
        case .failed where time < 1500: return edge(500, 260)
        case .failed: return edge(4000, 500)
        case .success where time < 1500: return edge(500)
        case .stopped where time < 1200: return edge(1200)
        case .idle, .success, .stopped:
            guard display != .saver else { return nil }
            let change = edge(6000, 1200)
            return time % 6000 < 1200 ? min(change, 1.0 / 24) : change
        }
    }

    func entries(from startDate: Date, mode: Mode) -> AnySequence<Date> {
        let minimum = reduced || mode == .lowFrequency ? 0.4 : 0
        return AnySequence(sequence(first: startDate) { date in
            guard let gap = interval(at: milliseconds(at: date)) else { return nil }
            return date.addingTimeInterval(max(minimum, gap))
        })
    }
}

/// Track the specific dashboard window, independent of app focus or the menu
/// bar. AppKit also reports occlusion for hidden and miniaturized windows.
struct RingVisibility: NSViewRepresentable {
    let model: Console

    func makeNSView(context: Context) -> Probe { Probe() }
    func updateNSView(_ view: Probe, context: Context) { view.watch(model) }
    static func dismantleNSView(_ view: Probe, coordinator: ()) { view.watch(nil) }

    final class Probe: NSView {
        private weak var model: Console?
        private var windowID: UUID?

        private func attach() -> UUID? {
            model?.displayPower.attachWindow { [weak self] in self?.sync(nil) }
        }

        func watch(_ model: Console?) {
            guard model !== self.model else { return }
            if let previous = self.model?.displayPower, let id = windowID {
                DispatchQueue.main.async { [weak previous] in previous?.detachWindow(id) }
            }
            self.model = model
            windowID = window == nil ? nil : attach()
            sync(nil)
        }

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            NotificationCenter.default.removeObserver(self)
            if let window {
                windowID = attach()
                for event in [NSWindow.didChangeOcclusionStateNotification, NSWindow.didMiniaturizeNotification,
                              NSWindow.didDeminiaturizeNotification, NSWindow.didBecomeKeyNotification,
                              NSWindow.didBecomeMainNotification, NSWindow.willCloseNotification] {
                    NotificationCenter.default.addObserver(self, selector: #selector(sync(_:)), name: event, object: window)
                }
            }
            sync(nil)
        }

        @objc private func sync(_ notification: Notification?) {
            guard let model, let id = windowID, model.displayPower.ownsWindow(id) else { return }
            let closing = notification?.name == NSWindow.willCloseNotification
            // AppKit can keep a closed view alive without calling onDisappear.
            if closing { model.cancelCenter() }
            DispatchQueue.main.async { [weak self] in
                guard let self, let model = self.model, windowID == id else { return }
                // A same-turn reopen can already have put this window back on screen.
                let ordered = window?.isVisible == true
                let shown = ordered && window?.isMiniaturized == false &&
                    window?.occlusionState.contains(.visible) == true
                model.displayPower.setVisible(shown, window: id, ordered: ordered, closing: closing)
            }
        }
    }
}
