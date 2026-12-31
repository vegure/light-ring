import Combine
import IOKit.ps
import Testing
@testable import Companion

@MainActor private final class PowerFixture {
    var source = kIOPMACPowerKey
    var lowPower = false
    var samples = 0

    func read() -> (source: String?, lowPower: Bool) {
        samples += 1
        return (source, lowPower)
    }
}

@Suite("Mac preview power policy") @MainActor
struct DisplayPowerTests {
    @Test func initialSampleAndHiddenPriority() {
        let samples: [(String?, Bool, RingDisplayMode)] = [
            (kIOPMACPowerKey, false, .standard),
            (kIOPMACPowerKey, true, .saver),
            (kIOPMBatteryPowerKey, false, .saver),
            (kIOPMBatteryPowerKey, true, .saver),
            (nil, false, .standard),
            (nil, true, .saver),
            ("unrecognised", false, .standard)
        ]
        for (source, lowPower, expected) in samples {
            let power = DisplayPower(read: { (source, lowPower) })
            #expect(power.mode(visible: true) == expected)
            #expect(power.mode(visible: false) == .background)
            #expect(power.mode == .background)
            let id = power.attachWindow()
            power.setVisible(true, window: id)
            #expect(power.mode == expected)
            power.setVisible(false, window: id)
            #expect(power.mode == .background)
        }
    }

    @Test func replacingAWindowIgnoresLateNotificationsFromThePreviousProbe() {
        let power = DisplayPower(read: { (kIOPMACPowerKey, false) })
        let first = power.attachWindow()
        power.setVisible(true, window: first)
        let next = power.attachWindow()
        power.setVisible(true, window: next)
        power.setVisible(false, window: first)
        power.detachWindow(first)
        #expect(power.mode == .standard)
        power.detachWindow(next)
        power.setVisible(true, window: next)
        #expect(power.mode == .background)
    }

    @Test func openRequestsCheckOnlyTheCurrentWindowWithoutAssumingVisibility() {
        let power = DisplayPower(read: { (kIOPMACPowerKey, false) })
        var previous = 0, current = 0
        let old = power.attachWindow { previous += 1 }
        let id = power.attachWindow { current += 1 }
        power.detachWindow(old)
        power.setVisible(false, window: id, closing: true)
        power.requestWindowCheck()
        #expect(previous == 0 && current == 1 && power.closed)
        power.detachWindow(id)
        power.requestWindowCheck()
        #expect(previous == 0 && current == 1)
    }

    @Test func onlyCloseUnloadsAndReorderingRestoresBeforeAnimation() {
        let power = DisplayPower(read: { (kIOPMACPowerKey, false) })
        let id = power.attachWindow()
        power.setVisible(true, window: id)
        power.setVisible(false, window: id)
        #expect(!power.closed && power.mode == .background)
        power.setVisible(false, window: id, closing: true)
        power.setVisible(false, window: id)
        #expect(power.closed && power.mode == .background)
        power.setVisible(false, window: id, ordered: true)
        #expect(!power.closed && power.mode == .background)
        power.setVisible(true, window: id)
        #expect(power.mode == .standard)
    }

    @Test func delayedCloseCannotHideAReopenedOrReplacementWindow() {
        let power = DisplayPower(read: { (kIOPMBatteryPowerKey, false) })
        let id = power.attachWindow()
        power.setVisible(true, window: id, ordered: true, closing: true)
        #expect(!power.closed && power.mode == .saver)
        power.setVisible(false, window: id, ordered: true, closing: true)
        #expect(!power.closed && power.mode == .background)
        let replacement = power.attachWindow()
        power.setVisible(true, window: replacement)
        power.setVisible(false, window: id, closing: true)
        #expect(!power.ownsWindow(id) && !power.closed && power.mode == .saver)
    }

    @Test func publishesOnlyOnEffectiveChangesAndResumesUsingCurrentPower() {
        let fixture = PowerFixture()
        let power = DisplayPower(read: fixture.read)
        var changes = 0
        let token = power.objectWillChange.sink { changes += 1 }
        defer { token.cancel() }
        #expect(power.mode(visible: true) == .standard)
        #expect(power.mode(visible: false) == .background)
        #expect(fixture.samples == 1)
        power.refresh()
        #expect(changes == 0)
        fixture.source = kIOPMBatteryPowerKey
        power.refresh()
        #expect(power.mode(visible: false) == .background)
        #expect(power.mode(visible: true) == .saver)
        fixture.lowPower = true
        power.refresh()
        fixture.source = kIOPMACPowerKey
        power.refresh()
        #expect(power.mode(visible: true) == .saver)
        #expect(changes == 1)
        fixture.lowPower = false
        power.refresh()
        #expect(power.mode(visible: true) == .standard)
        #expect(changes == 2)
    }

    @Test func systemObserversDoNotRetainTheController() {
        weak var held: DisplayPower?
        do {
            let power = DisplayPower()
            held = power
            #expect(power.mode(visible: false) == .background)
        }
        #expect(held == nil)
    }
}
