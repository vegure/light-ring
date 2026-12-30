import Foundation

enum Snapshot {
    static func uuid(_ any: Any?) -> String? {
        guard let raw = any as? String, let uuid = UUID(uuidString: raw) else { return nil }
        return uuid.uuidString.lowercased()
    }

    static func number(_ any: Any?) -> Double? {
        guard let value = any as? NSNumber, CFGetTypeID(value) != CFBooleanGetTypeID(),
              value.doubleValue.isFinite else { return nil }
        return value.doubleValue
    }

    static func label(_ raw: Any?, fallback: String) -> String {
        // Never use the generated session name, title, prompt or preview.
        var base = ((raw as? String ?? "") as NSString).lastPathComponent
        base = String(base.unicodeScalars.filter {
            CharacterSet.alphanumerics.contains($0) || "-_. ".unicodeScalars.contains($0)
        }.prefix(28)).trimmingCharacters(in: .whitespaces)
        return base.isEmpty ? fallback : base
    }

    static func codexPhase(_ status: Object?) -> AgentPhase {
        switch status?["type"] as? String {
        case "active":
            let flags = status?["activeFlags"] as? [String] ?? []
            if flags.contains("waitingOnApproval") { return .approval }
            if flags.contains("waitingOnUserInput") { return .waitingUser }
            return flags.isEmpty ? .running : .unknown
        case "idle": return .idle
        case "systemError": return .failed
        default: return .unknown
        }
    }

    static func claudePhase(_ row: Object) -> AgentPhase {
        let state = row["state"] as? String
        if row["status"] as? String == "waiting" {
            switch row["waitingFor"] as? String {
            case "permission prompt", "sandbox request", "worker request": return .approval
            default: return .waitingUser
            }
        }
        switch state {
        case "stopped": return .stopped
        case "failed": return .failed
        case "blocked": return .waitingUser
        case "working": return .running
        default: break
        }
        switch row["status"] as? String {
        case "busy": return .running
        case "idle": return .idle
        default: return state == "done" ? .idle : .unknown
        }
    }

    static func claude(_ row: Object, now: Date) -> AgentSession? {
        let id: String
        if let stable = uuid(row["sessionId"]) { id = stable }
        else if let short = row["id"] as? String, short.range(of: #"^[A-Za-z0-9_-]{1,64}$"#, options: .regularExpression) != nil {
            id = "job-\(short)"
        } else if let pid = row["pid"] as? Int, pid > 0, let started = row["startedAt"] as? Int, started > 0 {
            id = "proc-\(pid)-\(started)"
        } else { return nil }
        var result = AgentSession(id: id, provider: .claude, label: label(row["cwd"], fallback: "Claude"),
                                  phase: claudePhase(row), updatedAt: now)
        result.source = .claudeCLI
        return result
    }

    static func isRoot(_ row: Object, id: String) -> Bool {
        uuid(row["sessionId"]) == id && row["parentThreadId"] as? String == nil
            && row["forkedFromId"] as? String == nil && row["attachedToThreadId"] as? String == nil
    }

    static func codex(_ row: Object, now: Date, shared: Bool) -> AgentSession? {
        guard let id = uuid(row["id"]) else { return nil }
        // A new stdio instance cannot observe arbitrary existing Desktop/IDE turns.
        let phase = shared ? codexPhase(row["status"] as? Object) : .unknown
        let direct = (row["canAcceptDirectInput"] as? NSNumber).map {
            CFGetTypeID($0) == CFBooleanGetTypeID() && $0.boolValue
        } ?? false
        let root = isRoot(row, id: id)
        var result = AgentSession(id: id, provider: .codex, label: label(row["cwd"], fallback: "Codex"),
                                  phase: phase, updatedAt: now,
                                  canSend: shared && direct && root && (phase == .running || phase == .idle))
        result.source = shared && phase != .unknown ? .shared : .index
        return result
    }

    static func quota(_ json: Object, provider: Provider, observed: Date, now: Date) -> Quota? {
        guard observed <= now.addingTimeInterval(2), now.timeIntervalSince(observed) <= 600 else { return nil }
        var result = Quota(observedAt: observed)
        let claude = provider == .claude
        let limits: Object
        if claude {
            guard let snapshot = json["rate_limits"] as? Object else { return nil }
            limits = snapshot
        } else {
            if let buckets = json["rateLimitsByLimitId"] as? Object, !buckets.isEmpty {
                guard let bucket = buckets["codex"] as? Object else { return nil }
                limits = bucket
            } else {
                guard let bucket = json["rateLimits"] as? Object else { return nil }
                limits = bucket
            }
            if let id = limits["limitId"] as? String, id != "codex" { return nil }
        }
        // Never infer a weekly window from a bucket's position.
        for key in claude ? ["five_hour", "seven_day"] : ["primary", "secondary"] {
            guard let window = limits[key] as? Object, let used = number(window[claude ? "used_percentage" : "usedPercent"]),
                  (0...100).contains(used) else { continue }
            var reset: Date?
            if let raw = window[claude ? "resets_at" : "resetsAt"], !(raw is NSNull) {
                guard let s = number(raw), s > now.timeIntervalSince1970, s < 32_503_680_000 else { continue }
                reset = Date(timeIntervalSince1970: s)
            }
            var minutes: Int?
            if claude { minutes = key == "five_hour" ? 300 : 10080 }
            else if let raw = window["windowDurationMins"], !(raw is NSNull) {
                guard let d = number(raw), d.rounded() == d, (1...525600).contains(d) else { continue }
                minutes = Int(d)
            }
            let windowValue = QuotaWindow(used: used, resetsAt: reset, minutes: minutes)
            if minutes == 10080 { result.weekly = windowValue }
            else if result.short == nil && (minutes != nil || key == "primary") { result.short = windowValue }
        }
        return result.short == nil && result.weekly == nil ? nil : result
    }

    static func prompt(_ input: String) throws -> String {
        let trimmed = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, trimmed.utf8.count <= 1024, !trimmed.hasPrefix("/"), !trimmed.hasPrefix("!"),
              trimmed.rangeOfCharacter(from: .controlCharacters) == nil else { throw BridgeError.rejected }
        return trimmed
    }
}
