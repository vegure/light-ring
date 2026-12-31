import AVFoundation
import Testing
@testable import Companion

// No AVSpeechSynthesizer.speak call reaches the system queue.
private final class SilentSpeaker: AVSpeechSynthesizer {
    var phrases: [String] = []
    var stops = 0
    override func speak(_ utterance: AVSpeechUtterance) {
        phrases.append(utterance.speechString)
    }
    override func stopSpeaking(at boundary: AVSpeechBoundary) -> Bool {
        stops += 1
        return true
    }
}

@MainActor private final class WindowRequest {
    var count = 0
}

@Suite("Voice and window lifetime") @MainActor
struct VoiceLifetimeTests {
    @Test func idleAndCancellationNeverCreateSpeechOutput() {
        var creations = 0
        let voice = MacVoice { creations += 1; return SilentSpeaker() }
        let model = Console(automate: false, speech: voice)
        model.next()
        model.startSpeech(.screen) // Voice is disabled; never request microphone access.
        model.cancelSpeech()
        model.suspend()
        model.stop()
        voice.end()
        voice.cancel()
        #expect(creations == 0)
    }

    @Test func firstPlaybackCreatesOneReusableSpeaker() {
        var instances: [SilentSpeaker] = []
        let voice = MacVoice {
            let speaker = SilentSpeaker()
            instances.append(speaker)
            return speaker
        }
        #expect(instances.isEmpty)
        voice.speak("one", language: .english)
        #expect(instances.count == 1)
        let before = instances.first?.stops ?? 0
        voice.cancel()
        #expect(instances.first?.stops == before + 1)
        voice.speak("two", language: .english)
        #expect(instances.count == 1)
        #expect(instances.first?.phrases == ["one", "two"])
    }

    @Test func returnToDashboardIsAvailableUntilStop() {
        let model = Console(automate: false)
        weak var retained: WindowRequest?
        do {
            let request = WindowRequest()
            retained = request
            model.openWindow = { [request] in request.count += 1 }
        }
        model.cancelSpeech()
        model.openWindow?()
        #expect(retained?.count == 1)
        model.stop()
        #expect(model.openWindow == nil)
        #expect(retained == nil)
    }
}
