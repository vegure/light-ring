import Darwin
import Foundation
import AgentProviders

/// Optional one-run input for a trusted local test runner. The app does not
/// execute Python, grant permissions or take a command from the reporter.
public struct TaskReading: Codable, Equatable {
    public let job: UUID
    public let total: Int
    public let completed: Int
    public let passed: Int
    public let final: Bool
    public let successful: Bool
    public let observed: Double
    public var phase: AgentPhase { final ? (successful ? .success : .failed) : .running }
    public var meter: WorkProgress? { WorkProgress(passed, of: total) }
}

public final class ProgressLink {
    public let id = UUID()
    public private(set) var reading: TaskReading?
    private let start: Date
    private let directory: URL
    private var url: URL { directory.appendingPathComponent("frame.json") }

    public init(root: URL = FileManager.default.homeDirectoryForCurrentUser, now: Date = Date()) throws {
        start = now
        directory = root.appendingPathComponent("Library/Application Support/LightRing/Progress")
            .appendingPathComponent(id.uuidString.lowercased())
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
    }

    public var command: String {
        "python3 -B companion/Scripts/project-checks.py --job \(id.uuidString.lowercased())"
    }

    public var completed: Bool { reading?.final == true }
    public func expired(at now: Date) -> Bool {
        let elapsed = now.timeIntervalSince(start)
        if !(0...300).contains(elapsed) { return true }
        if let reading { return now.timeIntervalSince1970 - reading.observed > (reading.final ? 5 : 45) }
        return false
    }

    @discardableResult
    public func poll(at now: Date = Date()) -> Bool {
        guard !completed, !expired(at: now) else { return false }
        let fd = open(url.path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW)
        guard fd >= 0 else { return false }
        defer { Darwin.close(fd) }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_uid == getuid(), info.st_mode & S_IFMT == S_IFREG,
              info.st_mode & 0o077 == 0, info.st_size > 0, info.st_size <= 512 else { return false }
        var data = [UInt8](repeating: 0, count: Int(info.st_size))
        guard Darwin.read(fd, &data, data.count) == info.st_size,
              let frame = try? JSONDecoder().decode(TaskReading.self, from: Data(data)),
              frame.job == id, frame.total == 12, (0...frame.total).contains(frame.completed),
              (0...frame.completed).contains(frame.passed),
              !frame.successful || (frame.final && frame.passed == frame.total),
              frame.final || frame.passed < frame.total,
              frame.observed >= start.timeIntervalSince1970 - 0.5,
              (-1...8).contains(now.timeIntervalSince1970 - frame.observed) else { return false }
        if let last = reading {
            guard frame.observed > last.observed, frame.completed >= last.completed, frame.passed >= last.passed,
                  frame.completed - last.completed >= frame.passed - last.passed else { return false }
        }
        reading = frame
        return true
    }

    deinit {
        // Only remove our single expected path. Never recursively remove contents.
        _ = unlink(url.path)
        _ = rmdir(directory.path)
    }
}
