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

    init?(frame: RingSnapshot, began: Date, cap: UInt32, reduced: Bool) {
        // Microphone and quota overlays change only with the incoming frame.
        guard cap > 0, frame.packet[3] & 3 == 0,
              let phase = AgentPhase(rawValue: frame.packet[2]) else { return nil }
        self.began = began
        self.phase = phase
        self.reduced = reduced
    }

    func milliseconds(at date: Date) -> UInt32 {
        let elapsed = max(0, date.timeIntervalSince(began)) * 1000
        return UInt32(truncatingIfNeeded: Int(elapsed.rounded()))
    }

    private func interval(at time: UInt32) -> TimeInterval {
        func edge(_ period: UInt32, _ times: UInt32...) -> TimeInterval {
            let t = time % period
            let next = times.first { $0 > t } ?? period
            return Double(next - t) / 1000
        }
        switch phase {
        case .running, .waitingUser, .waitingService: return 1.0 / 24
        case .unknown: return edge(4000, 350)
        case .approval: return edge(1500, 170, 300, 470)
        case .failed where time < 1500: return edge(500, 260)
        case .failed: return edge(4000, 500)
        case .success where time < 1500: return edge(500)
        case .stopped where time < 1200: return edge(1200)
        case .idle, .success, .stopped:
            let change = edge(6000, 1200)
            return time % 6000 < 1200 ? min(change, 1.0 / 24) : change
        }
    }

    func entries(from startDate: Date, mode: Mode) -> AnySequence<Date> {
        let minimum = reduced || mode == .lowFrequency ? 0.4 : 0
        return AnySequence(sequence(first: startDate) { date in
            date.addingTimeInterval(max(minimum, interval(at: milliseconds(at: date))))
        })
    }
}

/// Track the specific dashboard window, independent of app focus or the menu
/// bar. AppKit also reports occlusion for hidden and miniaturized windows.
struct RingVisibility: NSViewRepresentable {
    final class Exposure: ObservableObject {
        @Published var visible = false
    }

    @Binding var visible: Bool

    func makeNSView(context: Context) -> Probe { Probe() }

    func updateNSView(_ view: Probe, context: Context) {
        view.visible = $visible
    }

    final class Probe: NSView {
        var visible: Binding<Bool> = .constant(false)

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            let notifications = NotificationCenter.default
            let event = NSWindow.didChangeOcclusionStateNotification
            notifications.removeObserver(self, name: event, object: nil)
            if let window {
                notifications.addObserver(self, selector: #selector(sync(_:)), name: event, object: window)
            }
            sync(nil)
        }

        @objc private func sync(_ notification: Notification?) {
            // Updating the binding while SwiftUI attaches the view is unsafe.
            DispatchQueue.main.async { [weak self] in
                guard let self else { return }
                let shown = window?.occlusionState.contains(.visible) == true
                if visible.wrappedValue != shown { visible.wrappedValue = shown }
            }
        }
    }
}
