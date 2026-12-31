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
    }

    @Test func neverUsesNamesOrPathsAsTheTarget() {
        #expect(Snapshot.codex(["cwd":"/test", "name":"private"], now: now, shared: true) == nil)
        let id = UUID().uuidString.lowercased()
        let session = Snapshot.codex(["id": id, "name":"private", "cwd":"/secret/safe"],
                                     now: now, shared: false)
        #expect(session?.id == id)
        #expect(session?.label == "safe")
        #expect(session?.canSend == false)
        #expect(Snapshot.uuid("../../foo") == nil)
        #expect(Snapshot.codex(["id":"../unsafe"], now: now, shared: true) == nil)
    }

    @Test func codexUsesOnlyGlobalActualWindows() {
        let other = ["primary":["usedPercent":99]]
        let standard = ["primary":["usedPercent": 50, "windowDurationMins": 10080, "resetsAt": 2100],
                        "secondary":["usedPercent":25, "windowDurationMins":15]]
        let q = Snapshot.quota(["rateLimitsByLimitId":["codex":standard, "other":other], "rateLimits":other],
                               observed:now, now:now)
        #expect(q?.short == QuotaWindow(remaining:75, minutes:15))
        #expect(q?.weekly == QuotaWindow(remaining:50, resetsAt:Date(timeIntervalSince1970:2100), minutes:10080))
        #expect(Snapshot.quota(["rateLimitsByLimitId":["other":other],"rateLimits":other],
                               observed:now, now:now) == nil)
        #expect(Snapshot.quota(["rateLimits":["limitId":"other","primary":["usedPercent":50]]],
                               observed:now, now:now) == nil)
        #expect(Snapshot.quota(["rateLimits":["secondary":["usedPercent":10]]],
                               observed:now, now:now) == nil)
    }

    @Test func absentExpiredAndInvalidAreDifferentFromZero() {
        let q = Snapshot.quota(["rateLimits":[
            "primary":["usedPercent":100, "windowDurationMins":300],
            "secondary":["usedPercent":10, "windowDurationMins":10080, "resetsAt":1000]
        ]], observed:now, now:now)
        #expect(q?.short == QuotaWindow(remaining:0, minutes:300))
        #expect(q?.weekly == nil)
        let fixture: Object = ["rateLimits":["secondary":["usedPercent":24.6, "windowDurationMins":10080]]]
        #expect(Snapshot.quota(fixture, observed:now - 89, now:now)?.weekly?.remaining == 75)
        #expect(Snapshot.quota(fixture, observed:now - 90, now:now) == nil)
        #expect(Snapshot.quota(fixture, observed:now + 3, now:now) == nil)
        for n: Any in [true, -1, 101, Double.nan, Double.infinity, "40", NSNull()] {
            #expect(Snapshot.quota(["rateLimits":["primary":["usedPercent":n]]], observed:now, now:now) == nil)
        }
        #expect(Snapshot.quota(["rateLimits":["primary":["usedPercent":0, "resetsAt":1_900_000_000_000]]],
                               observed:now, now:now) == nil)
    }

    @Test func subPercentRemaindersDoNotReportExhaustionOrFullAllowance() {
        let cases: [(Double, Int, QuotaWindow.Boundary?)] = [
            (0, 100, nil), (0.2, 99, .overNinetyNine), (1, 99, nil),
            (99, 1, nil), (99.8, 1, .underOne), (100, 0, nil)
        ]
        for (used, encoded, detail) in cases {
            let q = Snapshot.quota(["rateLimits":["primary":["usedPercent":used]]], observed:now, now:now)
            #expect(q?.short?.remaining == encoded)
            #expect(q?.short?.boundary == detail)
        }
    }

    @Test func singleLineVoiceOnly() throws {
        #expect(try Snapshot.prompt(" Run tests.  ") == "Run tests.")
        for line in [" ", "!command", " /clear", "a\nb", "\u{0000}", String(repeating:"a", count:1025)] {
            #expect(throws: BridgeError.rejected) { try Snapshot.prompt(line) }
        }
    }
}
