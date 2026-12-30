import Foundation
import AgentProviders

/// Explicit local diagnostics, deliberately separate from tests and app startup.
/// No ML prompt, recording, enrollment, account identifier, quota value or label.
@main
enum Probe {
    static func main() async {
        guard CommandLine.arguments.dropFirst().elementsEqual(["--read-only"]) else {
            print("Opt in to local CLI and subscription checks with RingProbe --read-only.")
            return
        }
        let source = AgentBridge(observeOnly: true)
        let sessions = await source.sessions()
        for line in await source.diagnostics() { print(line) }
        for provider in Provider.allCases {
            let rows = sessions.filter { $0.provider == provider }
            let known = rows.filter { $0.phase != .unknown }.count
            var result = "no eligible session"
            if provider == .claude {
                result = "status only"
            } else if let row = rows.first(where: { $0.quota != nil }) ??
                rows.first(where: { $0.binding != nil }) ?? rows.first {
                do {
                    if let q = try await source.refreshQuota(for: row) {
                        result = "first=\(q.short != nil), weekly=\(q.weekly != nil)"
                    } else { result = "unavailable" }
                } catch let error as BridgeError {
                    result = error.errorDescription ?? "unavailable"
                } catch { result = "unavailable" }
            }
            print("\(provider.rawValue) • sessions=\(rows.count), known=\(known), quota=\(result)")
        }
        await source.shutdown()
    }
}
