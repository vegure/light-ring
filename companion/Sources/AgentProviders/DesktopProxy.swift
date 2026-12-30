import Foundation

/// Match the GUI's local network path even when the companion was launched
/// from a terminal without those variables. Never forward an arbitrary URL,
/// embedded credentials, a PAC script, or any of the parent's other variables.
enum DesktopProxy {
    static func loopback(_ raw: String) -> String? {
        let value = raw.trimmingCharacters(in: .newlines)
        guard value.utf8.count <= 96,
              value.range(of: #"^https?://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}/?$"#,
                          options: .regularExpression) != nil,
              !value.unicodeScalars.contains(where: CharacterSet.controlCharacters.contains),
              let port = URLComponents(string: value)?.port, (1...65535).contains(port)
        else { return nil }
        return value
    }

    static func settings(env: [String: String], fallback: (String) -> String?) -> [String: String] {
        var selected = [String: String]()
        for key in ["HTTPS_PROXY", "HTTP_PROXY"] {
            if let value = env[key] ?? env[key.lowercased()] ?? fallback(key),
               let endpoint = loopback(value) { selected[key] = endpoint }
        }
        if !selected.isEmpty { selected["NO_PROXY"] = "localhost,127.0.0.1,::1" }
        return selected
    }

    static func current(_ deadline: Deadline) -> [String: String] {
        let until = deadline.limited(to: 0.5)
        return settings(env: ProcessInfo.processInfo.environment) { key in
            guard let data = try? ClientProcess.run(URL(fileURLWithPath: "/bin/launchctl"),
                                                    ["getenv", key], until: until), data.count <= 98 else { return nil }
            return String(data: data, encoding: .utf8)
        }
    }
}
