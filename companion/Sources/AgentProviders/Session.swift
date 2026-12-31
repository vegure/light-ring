import Foundation

public enum Provider: String, CaseIterable, Sendable, Equatable, Codable {
    case codex, claude
}

public enum AgentPhase: UInt8, Sendable, Equatable, Codable {
    case unknown = 0, idle, running, waitingUser, approval, waitingService, success, failed, stopped
}

/// Where the phase was actually observed. Indexed threads are only a directory.
public enum PhaseSource: String, Sendable, Equatable {
    case example, index, shared, hook, claudeCLI, mod
}

public struct QuotaWindow: Sendable, Equatable {
    public enum Boundary: Sendable { case underOne, overNinetyNine }
    public private(set) var boundary: Boundary?
    public var remaining: Int
    public var resetsAt: Date?
    public var minutes: Int?

    public init(remaining: Int, resetsAt: Date? = nil, minutes: Int? = nil) {
        self.remaining = remaining
        self.resetsAt = resetsAt
        self.minutes = minutes
    }

    // The wire protocol uses integers. Reserve 0 and 100 for exact endpoints,
    // and keep a qualifier on the Mac for the two sub-percent intervals.
    init(used: Double, resetsAt: Date?, minutes: Int?) {
        self.init(remaining: Int((100 - used).rounded()), resetsAt: resetsAt, minutes: minutes)
        if used > 99 && used < 100 {
            remaining = 1
            boundary = .underOne
        } else if used > 0 && used < 1 {
            remaining = 99
            boundary = .overNinetyNine
        }
    }
}

public struct Quota: Sendable, Equatable {
    public var short: QuotaWindow?
    public var weekly: QuotaWindow?
    public var observedAt: Date

    public init(short: QuotaWindow? = nil, weekly: QuotaWindow? = nil, observedAt: Date = Date()) {
        self.short = short
        self.weekly = weekly
        self.observedAt = observedAt
    }
}

public struct AgentSession: Sendable, Equatable {
    public var source: PhaseSource = .example
    public var id: String
    public var provider: Provider
    public var label: String
    public var phase: AgentPhase
    public var updatedAt: Date
    public var quota: Quota?
    public var canSend: Bool
    /// Local connection/mod generation. Invalidate speech drafts when it changes.
    public var binding: UUID?
    /// A local reset or broken lease invalidates confirmations even if the
    /// provider's shared connection and thread identity did not change.
    public internal(set) var feedGeneration: UUID?

    public init(id: String, provider: Provider, label: String, phase: AgentPhase,
                updatedAt: Date = Date(), quota: Quota? = nil, canSend: Bool = false, binding: UUID? = nil) {
        self.id = id
        self.provider = provider
        self.label = label
        self.phase = phase
        self.updatedAt = updatedAt
        self.quota = quota
        self.canSend = canSend
        self.binding = binding
    }
}

/// Never surface provider stderr, authentication state details, or model text to the UI.
public enum BridgeError: Error, LocalizedError, Sendable, Equatable {
    case unavailable, invalidSnapshot, expired, rejected, timeout, unknownDelivery, disconnected

    public var errorDescription: String? {
        switch self {
        case .unavailable: return "本机未提供此接口，请检查安装和连接状态。"
        case .invalidSnapshot: return "会话状态不可用，请刷新后重试。"
        case .expired: return "目标会话已变化，已取消本次操作。"
        case .rejected: return "仅支持已确认的普通文本。请在电脑上处理权限和命令。"
        case .timeout: return "本机 Agent 未在时限内响应。"
        case .unknownDelivery: return "未能确认投递结果，请先在原会话核对，不要重复发送。"
        case .disconnected: return "本机连接已关闭。"
        }
    }
}
