import AVFAudio
import Foundation
import RingCore
import Speech

/// Optional in-memory command check. Never request permission, open an input
/// device, play audio, log transcriptions or execute the recognized intent.
@MainActor
enum SpeechCheck {
    static func run() async -> Int32 {
        guard SFSpeechRecognizer.authorizationStatus() == .authorized else {
            print("Speech check unavailable · speech permission required")
            return 2
        }
        var passed = true
        for language in SpeechLanguage.allCases {
            let locale = language.rawValue
            let voices = AVSpeechSynthesisVoice.speechVoices().filter {
                $0.language == locale && $0.identifier.hasPrefix("com.apple.") &&
                    !$0.voiceTraits.contains(.isPersonalVoice)
            }
            guard let voice = voices.first(where: { $0.quality == .default }) ?? voices.first,
                  let recognizer = SFSpeechRecognizer(locale: Locale(identifier: locale)),
                  recognizer.isAvailable, recognizer.supportsOnDeviceRecognition else {
                print("\(locale) unavailable · local voice or on-device recognizer missing")
                passed = false
                continue
            }
            let cases: [(String, Intent)] = language == .english
                ? [("Status", .status), ("Next session", .next), ("Check quota", .quota)]
                : [("当前状态", .status), ("下一个会话", .next), ("查询额度", .quota)]
            for (phrase, expected) in cases {
                let result = await check(phrase, expected, language, voice, recognizer)
                print("\(locale) · \(phrase) · \(result)")
                if result != "PASS" { passed = false }
            }
        }
        return passed ? 0 : 2
    }

    // Only the top result can pass. Classify synthetic fixture failures without
    // logging either the transcription or model alternatives.
    nonisolated static func outcome(best: String, alternatives: [String], language: SpeechLanguage,
                                    expected: Intent) -> String {
        if Intent(language.spokenText(best)) == expected { return "PASS" }
        let category: String
        let compact = best.filter { !$0.isWhitespace }
        if ["绘画", "回话", "会画", "绘话", "会化"].contains(where: compact.contains) {
            category = "homophone"
        } else if best.rangeOfCharacter(from: .decimalDigits) != nil {
            category = "number"
        } else {
            category = "other"
        }
        let matched = alternatives.contains { Intent(language.spokenText($0)) == expected }
        return "FAIL · intent mismatch · \(category) · matching alternative=\(matched)"
    }

    private static func check(_ phrase: String, _ expected: Intent, _ language: SpeechLanguage,
                              _ voice: AVSpeechSynthesisVoice, _ recognizer: SFSpeechRecognizer) async -> String {
        guard SFSpeechRecognizer.authorizationStatus() == .authorized,
              recognizer.isAvailable, recognizer.supportsOnDeviceRecognition else { return "unavailable" }
        let request = language.localRequest()
        let line = AVSpeechUtterance(string: phrase)
        line.voice = voice
        let synth = AVSpeechSynthesizer()
        let (results, output) = AsyncStream<String>.makeStream()
        let task = recognizer.recognitionTask(with: request) { response, error in
            if let response, response.isFinal {
                output.yield(outcome(best: response.bestTranscription.formattedString,
                                     alternatives: response.transcriptions.map(\.formattedString),
                                     language: language, expected: expected))
            } else if error != nil { output.yield("FAIL · recognition") }
        }
        let timeout = Task {
            do { try await Task.sleep(for: .seconds(10)) } catch { return }
            output.yield("FAIL · timeout")
        }
        defer {
            output.finish()
            timeout.cancel()
            synth.stopSpeaking(at: .immediate)
            task.cancel()
        }
        synth.write(line) { audio in
            guard let pcm = audio as? AVAudioPCMBuffer else { output.yield("FAIL · synthesis"); return }
            // Apple system voices end the stream with a zero- or one-frame buffer.
            if pcm.frameLength <= 1 { request.endAudio() } else { request.append(pcm) }
        }
        for await result in results { return result }
        return "FAIL · cancelled"
    }
}
