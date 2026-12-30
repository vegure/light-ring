import Foundation
import Testing
@testable import AgentProviders

@Suite("Agent provider fields")
struct SnapshotTests {
    @Test func deliveryRequiresAnIdentifiedRootWhichAcceptsDirectInput() {
        let id = UUID().uuidString.lowercased()
        let root: Object = ["id": id, "sessionId": id, "canAcceptDirectInput": true, "status": ["type": "idle"]]
        func ready(_ row: Object) -> Bool { Snapshot.codex(row, now: Date(), shared: true)?.canSend == true }
        #expect(ready(root))
        for field in ["forkedFromId", "parentThreadId", "attachedToThreadId", "sessionId"] {
            var copy = root
            copy[field] = UUID().uuidString.lowercased()
            #expect(!ready(copy))
        }
        for value: Any in [false, NSNull(), 1, "true"] as [Any] {
            var copy = root
            copy["canAcceptDirectInput"] = value
            #expect(!ready(copy))
        }
    }

    private let now = Date(timeIntervalSince1970: 1_000)

    @Test func flagsAndWaitingReasonsTakePriority() {
        #expect(Snapshot.codexPhase(["type":"idle"]) == .idle)
        #expect(Snapshot.codexPhase(["type":"active"]) == .running)
        #expect(Snapshot.codexPhase(["type":"active","activeFlags":["waitingOnUserInput"]]) == .waitingUser)
        #expect(Snapshot.codexPhase(["type":"active","activeFlags":["waitingOnUserInput", "waitingOnApproval"]]) == .approval)
        #expect(Snapshot.codexPhase(["type":"active","activeFlags":["notRecognized"]]) == .unknown)
        #expect(Snapshot.codexPhase(["type":"notLoaded"]) == .unknown)
        #expect(Snapshot.codexPhase(["type":"systemError"]) == .failed)
        #expect(Snapshot.claudePhase(["status":"waiting", "waitingFor":"input needed"]) == .waitingUser)
        #expect(Snapshot.claudePhase(["state":"blocked","status":"waiting","waitingFor":"sandbox request"]) == .approval)
        #expect(Snapshot.claudePhase(["state":"working","status":"idle"]) == .running)
        #expect(Snapshot.claudePhase(["state":"failed"]) == .failed)
        #expect(Snapshot.claudePhase(["state":"stopped"]) == .stopped)
        #expect(Snapshot.claudePhase(["state":"done"]) == .idle)
        #expect(Snapshot.claudePhase([:]) == .unknown)
    }

    @Test func neverUsesNamesOrPathsAsTheTarget() {
        #expect(Snapshot.claude(["cwd":"/test", "name":"private"], now: now) == nil)
        let session = Snapshot.claude(["name":"private", "startedAt": 4_000, "pid": 20, "cwd":"/secret/safe"],
                                       now: now)
        #expect(session?.id == "proc-20-4000")
        #expect(session?.label == "safe")
        #expect(session?.canSend == false)
        #expect(Snapshot.uuid("../../foo") == nil)
        #expect(Snapshot.claude(["id":"../unsafe"], now: now) == nil)
    }

    @Test func codexUsesOnlyGlobalActualWindows() {
        let other = ["primary":["usedPercent":99]]
        let standard = ["primary":["usedPercent": 50, "windowDurationMins": 10080, "resetsAt": 2100],
                        "secondary":["usedPercent":25, "windowDurationMins":15]]
        let q = Snapshot.quota(["rateLimitsByLimitId":["codex":standard, "other":other], "rateLimits":other],
                               provider:.codex, observed:now, now:now)
        #expect(q?.short == QuotaWindow(remaining:75, minutes:15))
        #expect(q?.weekly == QuotaWindow(remaining:50, resetsAt:Date(timeIntervalSince1970:2100), minutes:10080))
        #expect(Snapshot.quota(["rateLimitsByLimitId":["other":other],"rateLimits":other],
                               provider:.codex, observed:now, now:now) == nil)
        #expect(Snapshot.quota(["rateLimits":["limitId":"other","primary":["usedPercent":50]]],
                               provider:.codex, observed:now, now:now) == nil)
        #expect(Snapshot.quota(["rateLimits":["secondary":["usedPercent":10]]],
                               provider:.codex, observed:now, now:now) == nil)
    }

    @Test func absentExpiredAndInvalidAreDifferentFromZero() {
        let q = Snapshot.quota(["rate_limits":["five_hour":["used_percentage":100],
                                                 "seven_day":["used_percentage":10,"resets_at":1000]]],
                               provider:.claude, observed:now, now:now)
        #expect(q?.short == QuotaWindow(remaining:0,minutes:300))
        #expect(q?.weekly == nil)
        #expect(Snapshot.quota(["rate_limits":["spend_limit":["used_percentage":5]]],
                               provider:.claude, observed:now, now:now) == nil)
        let fixture = ["rate_limits":["seven_day":["used_percentage":24.6]]]
        #expect(Snapshot.quota(fixture, provider:.claude, observed:now, now:now)?.weekly?.remaining == 75)
        #expect(Snapshot.quota(fixture, provider:.claude, observed:now.addingTimeInterval(-601), now:now) == nil)
        for n:Any in [true, -1, 101, Double.nan, Double.infinity, "40", NSNull()] {
            #expect(Snapshot.quota(["rate_limits":["five_hour":["used_percentage":n]]],
                                   provider:.claude, observed:now, now:now) == nil)
        }
        #expect(Snapshot.quota(["rate_limits":["five_hour":["used_percentage":0,"resets_at":1_900_000_000_000]]],
                               provider:.claude, observed:now, now:now) == nil)
    }

    @Test func subPercentRemaindersDoNotReportExhaustionOrFullAllowance() {
        let cases: [(Double, Int, QuotaWindow.Boundary?)] = [
            (0, 100, nil), (0.2, 99, .overNinetyNine), (1, 99, nil),
            (99, 1, nil), (99.8, 1, .underOne), (100, 0, nil)
        ]
        for (used, encoded, detail) in cases {
            let a = Snapshot.quota(["rate_limits":["five_hour":["used_percentage":used]]],
                                   provider:.claude, observed:now, now:now)
            let b = Snapshot.quota(["rateLimits":["primary":["usedPercent":used]]],
                                   provider:.codex, observed:now, now:now)
            for q in [a, b] {
                #expect(q?.short?.remaining == encoded)
                #expect(q?.short?.boundary == detail)
            }
        }
    }

    @Test func singleLineVoiceOnly() throws {
        #expect(try Snapshot.prompt(" Run tests.  ") == "Run tests.")
        for line in [" ", "!command", " /clear", "a\nb", "\u{0000}", String(repeating:"a", count:1025)] {
            #expect(throws: BridgeError.rejected) { try Snapshot.prompt(line) }
        }
    }
}
