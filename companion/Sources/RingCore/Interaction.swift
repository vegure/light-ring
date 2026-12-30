import Foundation
import AgentProviders

// Only exact local intents are acted on without a second click. For example,
// “Explain how to check quota” must still become a normal reviewable draft.
public enum Intent: Equatable {
    case status, quota, next, retry, tests, draft(String), unsupported

    public init(_ source: String) {
        let raw = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !raw.isEmpty, raw.utf8.count <= 1024, raw.rangeOfCharacter(from: .controlCharacters) == nil,
              !raw.hasPrefix("/"), !raw.hasPrefix("!") else { self = .unsupported; return }
        let key = raw.lowercased().components(separatedBy: .punctuationCharacters)
            .joined().split(whereSeparator: \.isWhitespace).joined(separator: " ")
        switch key {
        case "status", "what are you doing", "agent status", "当前状态", "查看状态", "现在到哪一步了":
            self = .status
        case "quota", "check quota", "show quota", "how much of my plan is left", "how much quota is left",
             "查询额度", "查看额度", "会员额度", "查询会员额度", "剩余额度", "还剩多少额度":
            self = .quota
        case "next session", "switch session", "下一个会话", "切换会话": self = .next
        case "yes try it again", "try it again", "retry", "重试", "再试一次": self = .retry
        case "run the test please", "run the test", "run the tests", "运行测试", "跑测试": self = .tests
        case "", "yes", "ok", "approve", "allow", "accept", "confirm", "同意", "允许", "是", "确认":
            self = .unsupported
        default: self = .draft(raw)
        }
    }
}

// Every real submission needs an explicit review, bound to a session selection
// and to the phase that the user saw. The ticket is single-use at the UI layer.
public struct Draft: Identifiable, Equatable {
    public let id = UUID()
    public let key: SessionKey
    public let revision: UUID
    public let text: String
    public let label: String
    public let phase: AgentPhase
    private let binding: UUID?
    private let preparedAt: Date

    public init?(_ text: String, shelf: SessionShelf, now: Date) {
        guard let s = shelf.selected, s.canSend,
              [.idle, .running, .success, .failed, .stopped].contains(s.phase),
              Intent(text) != .unsupported else { return nil }
        self.text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        key = s.key
        label = s.label
        phase = s.phase
        binding = s.binding
        revision = shelf.revision
        preparedAt = now
    }

    public func target(in shelf: SessionShelf, now: Date) -> AgentSession? {
        guard (0..<45).contains(now.timeIntervalSince(preparedAt)),
              revision == shelf.revision, let session = shelf.selected,
              key == session.key, session.label == label, session.binding == binding,
              session.phase == phase, session.canSend else { return nil }
        return session
    }
}

// Deterministic offline exercise, with no connection to a real provider.
public struct DemoRun {
    public enum Stage: Equatable { case running, retryPrompt, retrying, passed }
    public private(set) var stage: Stage = .running
    public private(set) var completed = 0
    public let key: SessionKey
    public private(set) var started: Date

    public init(for key: SessionKey, now: Date) { self.key = key; self.started = now }
    public var phase: AgentPhase {
        switch stage {
        case .retryPrompt: return .waitingUser
        case .passed: return .success
        case .running, .retrying: return .running
        }
    }
    public mutating func update(at now: Date) {
        let t = max(0, now.timeIntervalSince(started))
        switch stage {
        case .running:
            completed = max(completed, Int(min(11, t / 0.5)))
            if t >= 6 { stage = .retryPrompt; started = now }
        case .retrying:
            if t >= 2 { completed = 12; stage = .passed }
        default: break
        }
    }
    public mutating func retry(for selected: SessionKey?, at now: Date) -> Bool {
        guard selected == key, stage == .retryPrompt,
              (0..<60).contains(now.timeIntervalSince(started)) else { return false }
        started = now
        stage = .retrying
        return true
    }
}

public enum Examples {
    public static func sessions(now: Date) -> [AgentSession] {
        func sample(_ first: Int, _ next: Int) -> Quota {
            Quota(short: QuotaWindow(remaining: first, resetsAt: now.addingTimeInterval(6720), minutes: 300),
                  weekly: QuotaWindow(remaining: next, resetsAt: now.addingTimeInterval(172800), minutes: 10080),
                  observedAt: now)
        }
        return [
            AgentSession(id: "example-a1c307", provider: .codex, label: "LightRing", phase: .running,
                         updatedAt: now, quota: sample(75, 50)),
            AgentSession(id: "example-b472e6", provider: .claude, label: "Firmware", phase: .waitingUser,
                         updatedAt: now, quota: sample(67, 33)),
            AgentSession(id: "example-c8b103", provider: .codex, label: "Assembly", phase: .idle,
                         updatedAt: now, quota: sample(75, 50))
        ]
    }
}
