import AgentProviders
import Foundation

public struct SessionKey: Hashable, Sendable {
    public let provider: Provider
    public let id: String

    public init(_ session: AgentSession) {
        provider = session.provider
        id = session.id
    }

    // Disambiguates similarly named projects without showing the complete identifier.
    public var suffix: String { String(id.suffix(6)) }
}

public extension AgentSession {
    var key: SessionKey { SessionKey(self) }
}

public extension PhaseSource {
    var label: String {
        switch self {
        case .example: return "示例"
        case .index: return "仅有索引"
        case .shared: return "共享服务"
        case .hook: return "Hooks"
        case .claudeCLI: return "Claude CLI"
        case .mod: return "Claude Mod"
        }
    }
}

public extension Provider {
    var title: String { self == .codex ? "Codex" : "Claude Code" }
}

public extension AgentPhase {
    var title: String {
        switch self {
        case .unknown: return "状态未知"
        case .idle: return "空闲"
        case .running: return "正在执行"
        case .waitingUser: return "等待回答"
        case .approval: return "请在电脑授权"
        case .waitingService: return "等待服务响应"
        case .success: return "已完成"
        case .failed: return "执行失败"
        case .stopped: return "已中断"
        }
    }
}

// Keep the most recent observation and its original timestamp. A poll of a
// cached status line must never renew the age or imply a 100% reset.
public extension Quota {
    func valid(at now: Date) -> Quota? {
        let age = now.timeIntervalSince(observedAt)
        guard (-10 ... 900).contains(age) else { return nil }
        func validate(_ window: QuotaWindow?) -> QuotaWindow? {
            guard let w = window, (0...100).contains(w.remaining),
                  (w.resetsAt.map { $0 > now } ?? true),
                  (w.minutes.map { $0 > 0 } ?? true) else { return nil }
            return w
        }
        let first = validate(short), second = validate(weekly)
        guard first != nil || second != nil else { return nil }
        return Quota(short: first, weekly: second, observedAt: observedAt)
    }
}

public extension QuotaWindow {
    var percent: String {
        switch boundary {
        case .underOne: return "<1%"
        case .overNinetyNine: return ">99%"
        case nil: return "\(remaining)%"
        }
    }
    var english: String {
        switch boundary {
        case .underOne: return "less than one percent"
        case .overNinetyNine: return "more than ninety-nine percent"
        case nil: return "\(remaining) percent"
        }
    }
    var chinese: String {
        switch boundary {
        case .underOne: return "不足百分之一"
        case .overNinetyNine: return "超过百分之九十九"
        case nil: return "百分之\(remaining)"
        }
    }

    var label: String {
        guard let minutes, minutes > 0 else { return "时段" }
        if minutes % 1440 == 0 { return "\(minutes / 1440) 天" }
        if minutes % 60 == 0 { return "\(minutes / 60) 小时" }
        return "\(minutes) 分钟"
    }
}

public struct SessionShelf {
    public private(set) var sessions: [AgentSession] = []
    public private(set) var selection: SessionKey?
    public private(set) var token: UInt32 = 1
    public private(set) var revision: UUID = UUID()
    public var selected: AgentSession? {
        sessions.first { $0.key == selection }
    }
    public init() { rotate() }

    // A reconnect, a different source or a changed selection cancels in-flight
    // interactions even if the user goes A -> B -> A before ASR completes.
    public mutating func rotate() {
        revision = UUID()
        let prior = token
        repeat { token = UInt32.random(in: 1...UInt32.max) } while token == prior
    }

    public mutating func clear() {
        sessions = []
        selection = nil
        rotate()
    }

    public mutating func replace(_ records: [AgentSession]) {
        let previous = selected
        let buckets = Dictionary(grouping: records, by: \.key)
        let unique = records.filter { !$0.id.isEmpty && buckets[$0.key]?.count == 1 }
        let old = sessions.enumerated().reduce(into: [SessionKey: Int]()) { $0[$1.element.key] = $1.offset }
        sessions = unique.sorted {
            let left = old[$0.key] ?? Int.max, right = old[$1.key] ?? Int.max
            if left != right { return left < right }
            if ($0.phase == .unknown) != ($1.phase == .unknown) { return $0.phase != .unknown }
            return ($0.provider == .codex ? 0 : 1, $0.id) < ($1.provider == .codex ? 0 : 1, $1.id)
        }
        // Never redirect a user command to the first available session.
        if let previous, selected == nil || previous.feedGeneration != selected?.feedGeneration ||
            previous.binding != selected?.binding || previous.label != selected?.label {
            selection = nil
            rotate()
        }
    }

    public mutating func select(_ key: SessionKey) {
        guard key != selection, sessions.contains(where: { $0.key == key }) else { return }
        selection = key
        rotate()
    }

    public mutating func next() {
        guard !sessions.isEmpty else { return }
        let i = sessions.firstIndex { $0.key == selection } ?? -1
        select(sessions[(i + 1) % sessions.count].key)
    }

    public mutating func updateQuota(_ quota: Quota?, for key: SessionKey) {
        guard let index = sessions.firstIndex(where: { $0.key == key }) else { return }
        sessions[index].quota = quota
    }
}

public struct WorkProgress: Equatable, Sendable {
    public let done: UInt16
    public let total: UInt16

    public init?(_ done: Int, of total: Int) {
        guard let d = UInt16(exactly: done), let t = UInt16(exactly: total),
              d <= t, t > 0 else { return nil }
        (self.done, self.total) = (d, t)
    }
}
