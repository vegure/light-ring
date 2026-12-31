import Foundation
import Testing
@testable import AgentProviders

@Suite("Long-lived CLI input buffer")
struct ClientProcessBufferTests {
    @Test func maximumFrameLeavesFollowingFieldsForTheNextRead() throws {
        let limit = 1 << 20
        // A ten-byte frame header offsets the payload from the 16 KiB read
        // boundary. The last ten body bytes and the next frame arrive together.
        let header = Data([0x81, 127, 0, 0, 0, 0, 0, 0x10, 0, 0])
        let body = Data(repeating: 0x41, count: limit)
        let following = Data([0x81, 4, 0x4E, 0x45, 0x58, 0x54])
        let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try (header + body + following).write(to: file, options: .withoutOverwriting)
        defer { try? FileManager.default.removeItem(at: file) }
        let child = try ClientProcess(URL(fileURLWithPath: "/bin/cat"), [file.path])
        defer { child.close() }
        let deadline = Deadline(5)
        #expect(try child.next(count: 2, until: deadline) == Data(header.prefix(2)))
        #expect(try child.next(count: 8, until: deadline) == Data(header.dropFirst(2)))
        let field = try child.next(count: limit, until: deadline)
        #expect(field == body)
        #expect(try child.next(count: 2, until: deadline) == Data(following.prefix(2)))
        #expect(try child.next(count: 4, until: deadline) == Data(following.dropFirst(2)))
    }

    @Test func oversizedDeclarationDoesNotConsumeTheNextByte() throws {
        let child = try ClientProcess(URL(fileURLWithPath: "/usr/bin/head"), ["-c", "1", "/dev/zero"])
        defer { child.close() }
        let deadline = Deadline(5)
        #expect(throws: BridgeError.invalidSnapshot) {
            _ = try child.next(count: (1 << 20) + 1, until: deadline, wait: false)
        }
        #expect(try child.next(count: 1, until: deadline) == Data([0]))
    }

    @Test func oneShotAcceptsExactLimitAndRejectsOneMoreByte() throws {
        let limit = 1 << 20
        let head = URL(fileURLWithPath: "/usr/bin/head")
        let exact = try ClientProcess.run(head, ["-c", String(limit), "/dev/zero"], until: Deadline(5))
        #expect(exact == Data(count: limit))
        #expect(throws: BridgeError.invalidSnapshot) {
            _ = try ClientProcess.run(head, ["-c", String(limit + 1), "/dev/zero"], until: Deadline(5))
        }
    }

    @Test func drainedFramesReleaseTheConsumedPrefix() {
        let fields = [2, 7, 2, 4, 2, 2, 560].enumerated().map {
            Data(repeating: UInt8($0.offset), count: $0.element)
        }
        var frame = Data()
        for field in fields { frame.append(field) }
        var buffer = Data()
        for _ in 0..<2_300 {
            buffer.append(frame)
            for field in fields {
                guard ClientProcess.takePrefix(field.count, from: &buffer) == field else {
                    Issue.record("A field crossed its boundary")
                    return
                }
            }
            guard buffer.isEmpty && buffer.startIndex == 0 else {
                Issue.record("A drained buffer retained its consumed prefix")
                return
            }
        }
    }

    @Test func neverEmptyStreamKeepsTheNextPartialFrameBounded() {
        let frame = Data((0..<579).map { UInt8(truncatingIfNeeded: $0) })
        let head = Data(frame.prefix(7)), rest = Data(frame.dropFirst(7))
        var buffer = head
        var peak = 0
        for _ in 0..<2_300 {
            buffer.append(rest)
            buffer.append(head)
            let field = ClientProcess.takePrefix(frame.count, from: &buffer)
            guard field == frame && buffer == head else {
                Issue.record("Compaction changed the payload or the next frame")
                return
            }
            peak = max(peak, buffer.startIndex)
        }
        #expect(peak < 16_384)
    }

    @Test func largeTailMovesOnlyWhenReclaimedBytesCoverTheCopy() {
        let chunk = 16_384
        var buffer = Data(repeating: 0x43, count: 4 * chunk)
        buffer[chunk * 2] = 0xA5
        buffer[chunk * 4 - 1] = 0x7E
        let first = ClientProcess.takePrefix(chunk, from: &buffer)
        #expect(buffer.startIndex == chunk && buffer.count == 3 * chunk)
        let empty = ClientProcess.takePrefix(0, from: &buffer)
        #expect(empty.isEmpty && buffer.startIndex == chunk)
        let second = ClientProcess.takePrefix(chunk, from: &buffer)
        #expect(first == second && first == Data(repeating: 0x43, count: chunk))
        #expect(buffer.startIndex == 0 && buffer.count == 2 * chunk)
        #expect(buffer.first == 0xA5 && buffer.last == 0x7E)
    }
}
