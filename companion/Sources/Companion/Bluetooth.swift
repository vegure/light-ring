import CoreBluetooth
import Foundation
import RingCore

/// Central runs on the main queue. A peripheral must be selected by the user;
/// reconnection never substitutes a different advertiser with the same name.
@MainActor
final class RingBluetooth: NSObject, ObservableObject {
    struct Device: Identifiable {
        let id: UUID
        let signal: Int
        var label: String { "Light Ring  ·  \(id.uuidString.suffix(6))  ·  \(signal) dBm" }
    }
    @Published private(set) var devices: [Device] = []
    @Published private(set) var status = "未连接"
    @Published private(set) var connected = false
    @Published private(set) var active = false
    var linkChanged: ((Bool) -> Void)?
    var packet: ((Data) -> Void)?

    private var central: CBCentralManager?
    private var connectedActivity: NSObjectProtocol?
    private var discovered: [UUID: CBPeripheral] = [:]
    private var desired: UUID?
    private var peer: CBPeripheral?
    private let serviceID = CBUUID(string: RingGATT.service)
    private let stateID = CBUUID(string: RingGATT.state)
    private let keysID = CBUUID(string: RingGATT.keys)
    private var write: CBCharacteristic?
    private var events: CBCharacteristic?
    private var outbox = Outbox()
    private var timeout: Task<Void, Never>?
    private var failures = 0
    private var now: TimeInterval { ProcessInfo.processInfo.systemUptime }

    func scan() {
        guard Bundle.main.object(forInfoDictionaryKey: "NSBluetoothAlwaysUsageDescription") != nil else {
            status = "请从打包的 .app 启动蓝牙"
            return
        }
        disconnect()
        active = true
        status = "等待蓝牙就绪"
        if let central { centralManagerDidUpdateState(central) }
        else { central = CBCentralManager(delegate: self, queue: .main) }
    }

    private func look() {
        guard active, central?.state == .poweredOn else { return }
        central?.stopScan()
        status = desired == nil ? "正在扫描附近的光环" : "正在寻找原设备"
        central?.scanForPeripherals(withServices: [serviceID])
        schedule(seconds: 18) { [weak self] in
            guard let self, self.active, self.peer == nil else { return }
            self.central?.stopScan()
            if self.desired != nil { self.retry() }
            else { self.status = self.devices.isEmpty ? "未发现设备，请检查配对窗口" : "请选择一台设备" }
        }
    }

    func select(_ id: UUID) {
        guard active, let found = discovered[id], desired == nil, peer == nil else { return }
        desired = id
        connect(found)
    }

    private func connect(_ peripheral: CBPeripheral) {
        guard active, central?.state == .poweredOn, peripheral.identifier == desired else { return }
        central?.stopScan()
        peer = peripheral
        peripheral.delegate = self
        status = "正在连接  ·  \(peripheral.identifier.uuidString.suffix(6))"
        central?.connect(peripheral)
        schedule(seconds: 25) { [weak self] in self?.failed() }
    }

    func disconnect() {
        active = false
        desired = nil
        failures = 0
        devices = []
        discovered = [:]
        if central?.state == .poweredOn { central?.stopScan() }
        unbind()
        status = "未连接"
    }

    private func unbind() {
        timeout?.cancel()
        timeout = nil
        if let old = peer {
            peer = nil
            old.delegate = nil
            if central?.state == .poweredOn, old.state != .disconnected {
                central?.cancelPeripheralConnection(old)
            }
        }
        events = nil
        write = nil
        outbox = Outbox()
        if let activity = connectedActivity {
            ProcessInfo.processInfo.endActivity(activity)
            connectedActivity = nil
        }
        if connected { connected = false; linkChanged?(false) }
    }

    private func failed() {
        unbind()
        if active, desired != nil { retry() }
    }

    private func retry() {
        failures += 1
        status = "断开，等待原设备重连"
        let delay = [2, 4, 8, 16, 30][min(4, failures - 1)]
        schedule(seconds: delay) { [weak self] in self?.look() }
    }

    private func schedule(seconds: Int, then block: @escaping @MainActor () -> Void) {
        timeout?.cancel()
        timeout = Task {
            do { try await Task.sleep(for: .seconds(seconds)) } catch { return }
            if !Task.isCancelled { block() }
        }
    }

    func offer(_ frame: RingSnapshot) {
        guard connected else { return }
        if outbox.expired(at: now) { failed(); return }
        if let bytes = outbox.offer(frame, at: now) { send(bytes) }
    }

    private func send(_ bytes: Data) {
        guard let peer, peer.state == .connected, let write,
              peer.maximumWriteValueLength(for: .withResponse) >= bytes.count else { failed(); return }
        peer.writeValue(bytes, for: write, type: .withResponse)
    }
}

// CoreBluetooth delivers these callbacks on the manager's .main queue.
extension RingBluetooth: @preconcurrency CBCentralManagerDelegate, @preconcurrency CBPeripheralDelegate {
    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        guard active else { return }
        if central.state == .poweredOn { if peer == nil { look() }; return }
        unbind()
        switch central.state {
        case .unauthorized: status = "请在系统设置中允许蓝牙"
        case .unsupported: status = "此 Mac 不支持蓝牙低功耗"
        case .poweredOff: status = "请打开系统蓝牙"
        default: status = "等待蓝牙就绪"
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        guard active, peer == nil else { return }
        if let desired {
            if peripheral.identifier == desired { connect(peripheral) }
            return
        }
        guard discovered[peripheral.identifier] == nil, devices.count < 32 else { return }
        discovered[peripheral.identifier] = peripheral
        devices.append(Device(id: peripheral.identifier, signal: RSSI.intValue))
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        guard peer === peripheral, desired == peripheral.identifier else { central.cancelPeripheralConnection(peripheral); return }
        status = "请确认设备配对"
        peripheral.discoverServices([serviceID])
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        if peripheral === peer { failed() }
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        if peripheral === peer { failed() }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        guard peer === peripheral else { return }
        guard error == nil, let service = peripheral.services?.first(where: { $0.uuid == serviceID }) else {
            failed(); return
        }
        peripheral.discoverCharacteristics([stateID, keysID], for: service)
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        guard peer === peripheral else { return }
        guard error == nil,
              let writer = service.characteristics?.first(where: { $0.uuid == stateID && $0.properties.contains(.write) }),
              let notifier = service.characteristics?.first(where: { $0.uuid == keysID && $0.properties.contains(.notify) })
        else { failed(); return }
        write = writer
        events = notifier
        peripheral.setNotifyValue(true, for: notifier)
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error: Error?) {
        guard peer === peripheral, events === c else { return }
        guard error == nil, c.isNotifying else { failed(); return }
        timeout?.cancel()
        failures = 0
        status = "已连接  ·  \(peripheral.identifier.uuidString.suffix(6))"
        if !connected {
            // App Nap can throttle a menu-bar app beyond the 6 s freshness
            // limit. Protect only this connection, never prevent Mac sleep.
            connectedActivity = ProcessInfo.processInfo.beginActivity(
                options: .userInitiatedAllowingIdleSystemSleep,
                reason: "Keep the paired Light Ring status current while the Mac is awake"
            )
            connected = true
            linkChanged?(true)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) {
        guard peer === peripheral, write === c else { return }
        guard error == nil, !outbox.expired(at: now) else { failed(); return }
        if let latest = outbox.acknowledge(at: now) { send(latest) }
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) {
        guard connected, peer === peripheral, events === c, c.isNotifying else { return }
        guard error == nil, let data = c.value else { failed(); return }
        if data.count == 20 { packet?(data) }
    }
}
