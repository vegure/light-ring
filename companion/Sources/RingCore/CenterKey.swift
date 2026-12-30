import Foundation

/// Virtual front-facing center key. Times are monotonic seconds.
/// The offline-game and pairing gestures remain hardware-only.
public struct CenterKey {
    public enum Effect: Equatable { case next, quota, begin, end, cancel }
    private var firstUp: TimeInterval?
    private var downTime: TimeInterval?
    private var double = false
    private var recording = false
    public init() {}

    public mutating func down(_ t: TimeInterval) {
        guard downTime == nil else { return }
        downTime = t
        double = firstUp.map { (0...0.300).contains(t-$0) } ?? false
        firstUp = nil
    }

    public mutating func tick(_ t: TimeInterval) -> Effect? {
        if let start = downTime {
            if t - start >= 8 {
                self = CenterKey()
                return .cancel
            }
            if !double, !recording, t - start >= 0.500 {
                recording = true
                return .begin
            }
        } else if let firstUp, t - firstUp >= 0.300 {
            self.firstUp = nil
            return .next
        }
        return nil
    }

    public mutating func up(_ t: TimeInterval) -> Effect? {
        guard let start = downTime else { return nil }
        downTime = nil
        if recording {
            recording = false
            return t - start < 8 ? .end : .cancel
        }
        guard t >= start, t - start < 0.5 else { return .cancel }
        if double { double = false; return .quota }
        firstUp = t
        return nil
    }
}
