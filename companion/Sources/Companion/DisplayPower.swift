import Combine
import Foundation
import IOKit.ps
import notify

enum RingDisplayMode: Equatable, Sendable {
    case standard, saver, background

    var title: String {
        switch self {
        case .standard: return "标准"
        case .saver: return "省电"
        case .background: return "后台"
        }
    }
}

/// Mac preview policy only. Power changes never alter a device packet.
@MainActor
final class DisplayPower: ObservableObject {
    @Published private(set) var visible = false
    private var windowID: UUID?
    @Published private var saving = false
    private var observers = Set<AnyCancellable>()
    private let read: @MainActor () -> (source: String?, lowPower: Bool)

    convenience init() {
        self.init(read: Self.systemPower, observe: true)
    }

    init(read: @escaping @MainActor () -> (source: String?, lowPower: Bool), observe: Bool = false) {
        self.read = read
        if observe { observePower() }
        refresh()
    }

    var mode: RingDisplayMode { mode(visible: visible) }

    // The previous SwiftUI probe can be dismantled after its replacement
    // has attached. Queued callbacks may only change their own window.
    func attachWindow() -> UUID {
        let id = UUID()
        windowID = id
        return id
    }

    func setVisible(_ shown: Bool, window id: UUID) {
        if windowID == id && visible != shown { visible = shown }
    }

    func detachWindow(_ id: UUID) {
        guard windowID == id else { return }
        windowID = nil
        if visible { visible = false }
    }

    func mode(visible: Bool) -> RingDisplayMode {
        guard visible else { return .background }
        return saving ? .saver : .standard
    }

    func refresh() {
        let sample = read()
        let next = sample.lowPower || sample.source == kIOPMBatteryPowerKey
        if saving != next { saving = next }
    }

    private static func systemPower() -> (source: String?, lowPower: Bool) {
        let lowPower = ProcessInfo.processInfo.isLowPowerModeEnabled
        guard let info = IOPSCopyPowerSourcesInfo()?.takeRetainedValue(),
              let type = IOPSGetProvidingPowerSourceType(info)?.takeUnretainedValue() else {
            return (nil, lowPower)
        }
        return (type as String, lowPower)
    }

    private func observePower() {
        // IOKit posts this key only when switching sources, not on every
        // change to charge level or estimated battery life.
        let changed: @Sendable () -> Void = { [weak self] in
            Task { @MainActor [weak self] in self?.refresh() }
        }
        var token = Int32(NOTIFY_TOKEN_INVALID)
        if notify_register_dispatch(kIOPSNotifyPowerSource, &token, .main, { @Sendable _ in changed() }) == NOTIFY_STATUS_OK {
            AnyCancellable { [token] in notify_cancel(token) }.store(in: &observers)
        }
        // Foundation can post the low power notification on a global queue.
        NotificationCenter.default.publisher(for: .NSProcessInfoPowerStateDidChange)
            .sink { @Sendable _ in changed() }
            .store(in: &observers)
    }
}
