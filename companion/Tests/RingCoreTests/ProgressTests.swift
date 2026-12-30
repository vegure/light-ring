import AgentProviders
import Foundation
import RingCore
import Testing

@Test func oneRunMeterRejectsStalePartialOrConflictingResults() throws {
    let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: root) }
    let now = Date()
    let link = try ProgressLink(root: root, now: now)
    let url = root.appendingPathComponent("Library/Application Support/LightRing/Progress")
        .appendingPathComponent(link.id.uuidString.lowercased()).appendingPathComponent("frame.json")
    func receive(_ offset: Double, _ count: Int, _ ok: Int, _ finished: Bool = false, _ passed: Bool = false,
                 replacement: UUID? = nil) throws -> Bool {
        let payload: [String: Any] = [
            "job": (replacement ?? link.id).uuidString, "completed": count, "total": 12, "passed": ok,
            "final": finished, "successful": passed, "observed": now.timeIntervalSince1970 + offset
        ]
        try JSONSerialization.data(withJSONObject: payload).write(to: url)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: url.path)
        return link.poll(at: now.addingTimeInterval(offset))
    }
    #expect(try receive(0, 1, 1, replacement: UUID()) == false)
    #expect(try receive(1, 8, 8) == true)
    #expect(try receive(2, 6, 6) == false)
    #expect(try receive(3, 12, 11, true, true) == false)
    #expect(try receive(4, 12, 12) == false)
    #expect(try receive(5, 12, 11, true, false) == true)
    #expect(link.reading?.phase == .failed)
    #expect(try receive(6, 12, 12, true, true) == false)
    #expect(link.expired(at: now.addingTimeInterval(11)))
}
