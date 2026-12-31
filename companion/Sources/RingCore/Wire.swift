import Foundation
import AgentProviders
import RingEngine

// Both characteristics fit the default ATT payload (20 bytes).
public enum RingGATT {
    public static let service = "70F0A100-75B1-4DF8-9F75-3011647EAD01"
    public static let state   = "70F0A101-75B1-4DF8-9F75-3011647EAD01"
    public static let keys    = "70F0A102-75B1-4DF8-9F75-3011647EAD01"
}

private extension Array where Element == UInt8 {
    mutating func put(_ value: UInt16, _ i: Int) {
        self[i] = UInt8(truncatingIfNeeded: value)
        self[i+1] = UInt8(value >> 8)
    }
    func word(_ i: Int) -> UInt16 { UInt16(self[i]) | (UInt16(self[i+1]) << 8) }
}

public struct RingSnapshot: Equatable, Sendable {
    public let packet: [UInt8]

    public init(session: AgentSession?, token: UInt32, sequence: UInt16 = 0,
                progress: WorkProgress? = nil, quota: Bool = false, microphone: Int? = nil,
                armed: Bool = false, demo: Bool = false, now: Date = Date()) {
        precondition(token != 0)
        var data = [UInt8](repeating: 0, count: 20)
        data[0] = 1
        data[1] = session.map { $0.provider == .codex ? 1 : 2 } ?? 0
        data[2] = session?.phase.rawValue ?? 0
        let blocked = session?.phase == .approval
        if quota && session != nil && !blocked { data[3] |= 1 }
        if let level = microphone, !blocked, session != nil {
            data[3] |= 2
            data[16] = UInt8(max(0, min(100, level)))
        }
        if armed && !blocked && session != nil { data[3] |= 4 }
        if demo { data[3] |= 8 }
        data.put(UInt16(truncatingIfNeeded: token), 4)
        data.put(UInt16(token >> 16), 6)
        data.put(sequence, 8)
        if let progress, session != nil {
            data.put(progress.done, 10)
            data.put(progress.total, 12)
        }
        let limits = session?.quota?.valid(at: now)
        data[14] = limits?.short.map { UInt8($0.remaining) } ?? 255
        data[15] = limits?.weekly.map { UInt8($0.remaining) } ?? 255
        packet = data
    }

    public func numbered(_ sequence: UInt16) -> Data {
        var result = packet
        result.put(sequence, 8)
        return Data(result)
    }
}

public struct RingEvent: Equatable {
    public enum Action: UInt8 { case next = 1, quota, begin, end, cancel }
    public let action: Action
    public let battery: Int?
    public let gesture: UInt16
    public let sequence: UInt16
}

public struct EventFilter {
    private var last: UInt16?
    private var press: (id: UInt16, token: UInt32)?
    public init() {}

    public mutating func accept(_ bytes: Data, token: UInt32, armed: Bool) -> RingEvent? {
        let b = Array(bytes)
        guard b.count == 20, b[0] == 1, let action = RingEvent.Action(rawValue: b[1]),
              b[2] <= 100 || b[2] == 255, b[3] == 0, b[12...].allSatisfy({ $0 == 0 }),
              token != 0, (UInt32(b.word(4)) | (UInt32(b.word(6)) << 16)) == token else { return nil }
        let seq = b.word(8), gesture = b.word(10)
        if let last, !(1...32767).contains(seq &- last) { return nil }
        last = seq
        if !armed || press?.token != token { press = nil }
        switch action {
        case .begin:
            guard armed && press == nil else { return nil }
            press = (gesture, token)
        case .end, .cancel:
            guard press?.id == gesture else { return nil }
            press = nil
        case .next, .quota:
            guard press == nil else { return nil }
        }
        return RingEvent(action: action, battery: b[2] == 255 ? nil : Int(b[2]),
                         gesture: gesture, sequence: seq)
    }

    public mutating func cancelPress() { press = nil }
}

// Only the newest state matters while waiting for a GATT write response.
public struct Outbox {
    private var nextSequence: UInt16 = 0
    private var sentAt: TimeInterval?
    private var pending: RingSnapshot?
    public init() {}
    public var busy: Bool { sentAt != nil }

    public mutating func offer(_ frame: RingSnapshot, at now: TimeInterval) -> Data? {
        if busy { pending = frame; return nil }
        sentAt = now
        nextSequence &+= 1
        return frame.numbered(nextSequence)
    }
    public mutating func acknowledge(at now: TimeInterval) -> Data? {
        guard busy else { return nil }
        sentAt = nil
        guard let latest = pending else { return nil }
        pending = nil
        return offer(latest, at: now)
    }
    public func expired(at now: TimeInterval) -> Bool {
        guard let sentAt else { return false }
        return now - sentAt >= 4 || now < sentAt
    }
}

public enum RingRenderer {
    public static let positions: [(x: Double, y: Double)] = (0..<76).map { index in
        // D127/D128 straddle the USB opening. Their placement is offset
        // from the firmware's idealized angular interpolation.
        if index == 26 { return (-2.0, -33.9411) }
        if index == 27 { return (2.0, -33.9411) }
        var x: Float = 0, y: Float = 0
        lr_led_xy(Int32(index), &x, &y)
        return (Double(x), Double(y))
    }
    public static func rgb(_ frame: RingSnapshot?, milliseconds: UInt32, cap: UInt32) -> [UInt8] {
        var output = [UInt8](repeating: 0, count: 228)
        let valid: Bool
        if let frame {
            valid = lr_agent_preview(frame.packet, frame.packet.count, milliseconds, cap, &output, 228)
        } else {
            valid = lr_agent_preview(nil, 0, milliseconds, cap, &output, 228)
        }
        return valid ? output : [UInt8](repeating: 0, count: 228)
    }
}
