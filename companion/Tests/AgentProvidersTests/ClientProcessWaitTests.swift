import Darwin
import Foundation
import Testing
@testable import AgentProviders

@Suite("Interruptible CLI waits", .serialized)
struct ClientProcessWaitTests {
    @Test func spentBudgetPreventsClientLaunch() {
        let missing = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let cancelled = Deadline(3)
        cancelled.cancel()
        #expect(throws: BridgeError.disconnected) {
            _ = try CodexRPC(executable: missing, shared: false, deadline: cancelled)
        }
        #expect(throws: BridgeError.timeout) {
            _ = try CodexRPC(executable: missing, shared: false, deadline: Deadline(0))
        }
    }

    @Test func unusableDescriptorDoesNotLookReady() {
        let deadline = Deadline(1)
        #expect(throws: BridgeError.disconnected) { try deadline.wait(-1, POLLIN) }
        #expect(throws: BridgeError.disconnected) { try deadline.wait(Int32.max, POLLOUT) }
    }

    @Test func shorterProbeDoesNotPoisonParent() throws {
        let pipe = Pipe()
        let fd = pipe.fileHandleForReading.fileDescriptor
        let outer = Deadline(3)
        let probe = outer.limited(to: 0.05)
        #expect(throws: BridgeError.timeout) { try probe.wait(fd, POLLIN) }
        probe.cancel()
        #expect(throws: BridgeError.disconnected) { try probe.wait(fd, POLLIN) }
        try pipe.fileHandleForWriting.write(contentsOf: Data([42]))
        try outer.wait(fd, POLLIN)
        #expect(try pipe.fileHandleForReading.read(upToCount: 1) == Data([42]))
        let cancelled = outer.limited(to: 5)
        outer.cancel()
        #expect(throws: BridgeError.disconnected) { try cancelled.wait(fd, POLLIN) }
    }

    @Test func fullPipeWaitsForWriteSpaceWithinBudget() throws {
        let pipe = Pipe()
        defer { withExtendedLifetime(pipe) {} }
        let fd = pipe.fileHandleForWriting.fileDescriptor
        let flags = fcntl(fd, F_GETFL)
        try #require(flags >= 0 && fcntl(fd, F_SETFL, flags | O_NONBLOCK) != -1)
        let bytes = [UInt8](repeating: 0, count: 16_384)
        while Darwin.write(fd, bytes, bytes.count) > 0 {}
        let err = errno
        try #require(err == EAGAIN)
        let deadline = Deadline(3)
        #expect(throws: BridgeError.timeout) { try deadline.limited(to: 0.05).wait(fd, POLLOUT) }
        _ = try pipe.fileHandleForReading.read(upToCount: bytes.count)
        try deadline.wait(fd, POLLOUT)
    }

    @Test(arguments: [false, true], [false, true])
    func interruptBlockedOperation(close: Bool, afterEOF: Bool) async throws {
        let lane = SerialCLI(.codex)
        let started = AsyncStream<Void>.makeStream()
        let worker = Task {
            try await lane.perform({ deadline -> Void in
                let probe = deadline.limited(to: 4)
                let pipe = Pipe()
                defer { withExtendedLifetime(pipe) {} }
                started.continuation.yield(())
                started.continuation.finish()
                if afterEOF {
                    _ = try ClientProcess.run(URL(fileURLWithPath: "/bin/sh"),
                        ["-c", "exec 1>&-; exec /bin/sleep 5"], until: probe)
                } else {
                    try probe.wait(pipe.fileHandleForReading.fileDescriptor, POLLIN)
                }
            }, seconds: 6)
        }
        for await _ in started.stream { break }
        try await Task.sleep(for: .milliseconds(120))
        let start = ProcessInfo.processInfo.systemUptime
        if close { await lane.close() } else { worker.cancel() }
        await #expect(throws: BridgeError.disconnected) { try await worker.value }
        #expect(ProcessInfo.processInfo.systemUptime - start < 1)
        if !close {
            try await lane.perform { deadline in try deadline.check() }
            await lane.close()
        }
    }

    @Test func delayedOutputAndExitRespectTheSameBudget() throws {
        let shell = URL(fileURLWithPath: "/bin/sh")
        let start = ProcessInfo.processInfo.systemUptime
        let data = try ClientProcess.run(shell, ["-c",
            "/bin/sleep 0.370; printf ready; exec 1>&-; exec /bin/sleep 0.135"], until: Deadline(3))
        #expect(data == Data("ready".utf8))
        #expect(ProcessInfo.processInfo.systemUptime - start >= 0.47)
        // Both waits separately fit. Restarting the budget at EOF would accept the result.
        #expect(throws: BridgeError.timeout) {
            try ClientProcess.run(shell, ["-c",
                "/bin/sleep 0.35; printf ready; exec 1>&-; exec /bin/sleep 0.35"], until: Deadline(0.55))
        }
        #expect(throws: BridgeError.timeout) {
            try ClientProcess.run(shell, ["-c", "exec 1>&-; exec /bin/sleep 5"], until: Deadline(0.2))
        }
        #expect(throws: BridgeError.unavailable) {
            try ClientProcess.run(shell, ["-c", "exec 1>&-; exit 7"], until: Deadline(2))
        }
    }
}
