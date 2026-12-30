// Optional macOS diagnostic. No microphone, playback, speech request or audio files.
// xcrun swift -module-cache-path companion/.build/voice-cache companion/Scripts/VoiceCheck.swift
import AVFAudio
import Foundation
import Speech

private final class Samples: @unchecked Sendable {
    private let lock = NSLock()
    private var frames = 0
    private var nonzero = 0
    private var ended = false

    func receive(_ audio: AVAudioBuffer) {
        guard let pcm = audio as? AVAudioPCMBuffer else { return }
        lock.withLock {
            // Apple voices send a final sentinel with zero or one frame.
            let n = Int(pcm.frameLength)
            guard n > 1 else { ended = true; return }
            frames += n
            for i in stride(from: 0, to: n * pcm.stride, by: pcm.stride) {
                if let x = pcm.floatChannelData?[0][i] {
                    if x.isFinite && abs(x) > 0.0001 { nonzero += 1 }
                } else if let x = pcm.int16ChannelData?[0][i] {
                    if x != 0 { nonzero += 1 }
                } else if let x = pcm.int32ChannelData?[0][i], x != 0 {
                    nonzero += 1
                }
            }
        }
    }

    var result: (ended: Bool, frames: Int, nonzero: Int) {
        lock.withLock { (ended, frames, nonzero) }
    }
}

private func test(_ language: String, _ sentence: String) -> Bool {
    let recognizer = SFSpeechRecognizer(locale: Locale(identifier: language))
    let supported = recognizer?.supportsOnDeviceRecognition == true
    print("\(language) ASR on-device capability=\(supported ? "reported" : "unavailable")")
    let installed = AVSpeechSynthesisVoice.speechVoices().filter {
        $0.language == language && $0.identifier.hasPrefix("com.apple.") && !$0.voiceTraits.contains(.isPersonalVoice)
    }
    guard let local = installed.first(where: { $0.quality == .default }) ?? installed.first else {
        print("\(language) TTS unavailable, no local system voice")
        return false
    }
    let line = AVSpeechUtterance(string: sentence)
    line.voice = local
    let synth = AVSpeechSynthesizer()
    let samples = Samples()
    synth.write(line) { samples.receive($0) }
    let deadline = ProcessInfo.processInfo.systemUptime + 8
    while !samples.result.ended && ProcessInfo.processInfo.systemUptime < deadline {
        RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.02))
    }
    let data = samples.result
    if !data.ended { synth.stopSpeaking(at: .immediate) }
    let ok = data.ended && data.nonzero > 100
    let status = !data.ended ? "timeout" : (ok ? "pass" : "no signal")
    print("\(language) TTS \(status) · frames=\(data.frames) · signal frames=\(data.nonzero)")
    return supported && ok
}

DispatchQueue.global().asyncAfter(deadline: .now() + 25) {
    print("VoiceCheck timed out")
    exit(124)
}
let english = test("en-US", "All twelve tests passed.")
let chinese = test("zh-CN", "十二项测试全部通过。")
print("Speech recognition and speaker playback remain untested.")
exit(english && chinese ? 0 : 2)
