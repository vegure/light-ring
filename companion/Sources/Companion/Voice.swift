import AVFoundation
import Speech
import Foundation

@MainActor
protocol SpeechIO: AnyObject {
    func authorize(for language: SpeechLanguage) async -> String?
    func speak(_ text: String, language: SpeechLanguage)
    func begin(language: SpeechLanguage, meter: @escaping (Int) -> Void,
               result: @escaping (MacVoice.Outcome) -> Void)
    func end()
    func cancel()
}

enum SpeechLanguage: String, CaseIterable {
    case english = "en-US"
    case chinese = "zh-CN"
    var label: String { self == .english ? "English" : "普通话" }
    // Fixed commands only. Never send account or project data to the recognizer.
    var commandPhrases: [String] {
        switch self {
        case .english: return ["Status", "Agent status", "Next session", "Switch session", "Check quota", "Quota"]
        case .chinese: return ["当前状态", "查看状态", "下一个会话", "切换会话", "查询额度", "会员额度"]
        }
    }

    func localRequest() -> SFSpeechAudioBufferRecognitionRequest {
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = false
        request.contextualStrings = commandPhrases
        request.taskHint = .dictation
        return request
    }

    // The recognizer may render 一 as a digit and insert spaces between words.
    // Only canonicalize a whole, unambiguous spoken command. Keep drafts verbatim.
    func spokenText(_ raw: String) -> String {
        guard self == .chinese, raw.utf8.count <= 1024 else { return raw }
        var phrase = raw.filter { $0 != " " && $0 != "　" && $0 != "\u{00a0}" }
        if let last = phrase.last, "。.!！".contains(last) { phrase.removeLast() }
        switch phrase.replacingOccurrences(of: "１", with: "一").replacingOccurrences(of: "1", with: "一") {
        case "下一个会话", "下个会话", "下一个对话", "下个对话", "切换会话": return "下一个会话"
        default: return raw
        }
    }
}

@MainActor
final class MacVoice: SpeechIO {
    enum Outcome {
        case recognized(String)
        case problem(String)
    }

    private var speaker: AVSpeechSynthesizer?
    private let makeSpeaker: @MainActor () -> AVSpeechSynthesizer
    private var engine: AVAudioEngine?
    private var task: SFSpeechRecognitionTask?
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var deadline: Task<Void, Never>?
    private var capture: UUID?
    private var finalResult: String?
    private var completion: ((Outcome) -> Void)?
    private var released = false
    private var tapInstalled = false

    init(makeSpeaker: @escaping @MainActor () -> AVSpeechSynthesizer = { AVSpeechSynthesizer() }) {
        self.makeSpeaker = makeSpeaker
    }

    func authorize(for language: SpeechLanguage) async -> String? {
        // CLI tests and snapshots must not trigger permission dialogs.
        guard Bundle.main.object(forInfoDictionaryKey: "NSMicrophoneUsageDescription") != nil,
              Bundle.main.object(forInfoDictionaryKey: "NSSpeechRecognitionUsageDescription") != nil
        else { return "请从已打包的 Light Ring.app 启用语音。" }
        guard await AVCaptureDevice.requestAccess(for: .audio) else {
            return "请在系统设置的隐私与安全性中允许麦克风。"
        }
        let auth: SFSpeechRecognizerAuthorizationStatus = await withCheckedContinuation { cont in
            SFSpeechRecognizer.requestAuthorization { cont.resume(returning: $0) }
        }
        guard auth == .authorized else { return "请在系统设置中允许语音识别。" }
        guard SFSpeechRecognizer(locale: Locale(identifier: language.rawValue))?.supportsOnDeviceRecognition == true
        else { return "此语言的本机识别不可用。请检查系统听写语言包，或使用文本输入。" }
        return nil
    }

    func speak(_ text: String, language: SpeechLanguage) {
        guard capture == nil else { return }
        if speaker == nil { speaker = makeSpeaker() }
        speaker?.stopSpeaking(at: .immediate)
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(language: language.rawValue)
        speaker?.speak(utterance)
    }

    func begin(language: SpeechLanguage, meter: @escaping (Int) -> Void,
               result: @escaping (Outcome) -> Void) {
        guard capture == nil else { result(.problem("已有语音正在处理。")); return }
        speaker?.stopSpeaking(at: .immediate)
        guard AVCaptureDevice.authorizationStatus(for: .audio) == .authorized,
              SFSpeechRecognizer.authorizationStatus() == .authorized,
              let recognizer = SFSpeechRecognizer(locale: Locale(identifier: language.rawValue)),
              recognizer.isAvailable, recognizer.supportsOnDeviceRecognition else {
            result(.problem("本机听写不可用，请检查权限和系统语言包。"))
            return
        }
        let engine = AVAudioEngine()
        let input = engine.inputNode
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else {
            result(.problem("未检测到可用的电脑麦克风。"))
            return
        }
        let id = UUID()
        let req = language.localRequest()
        self.engine = engine
        request = req
        completion = result
        capture = id
        released = false
        task = recognizer.recognitionTask(with: req) { [weak self] response, error in
            let text = response?.isFinal == true ? response?.bestTranscription.formattedString : nil
            let failed = error != nil
            Task { @MainActor [weak self] in
                guard let self, self.capture == id else { return }
                if let raw = text, !raw.isEmpty {
                    let text = language.spokenText(raw)
                    self.finalResult = text
                    if self.released { self.complete(.recognized(text)) }
                    else { self.stopAudio() }  // still require an explicit release
                } else if failed {
                    self.complete(.problem("未识别出指令。请检查输入设备与语言，看到青色灯后再说话。"))
                }
            }
        }
        input.installTap(onBus: 0, bufferSize: 2048, format: format) { [weak self] buffer, _ in
            req.append(buffer)
            guard let x = buffer.floatChannelData?[0], buffer.frameLength > 0 else { return }
            let n = Int(buffer.frameLength)
            var sum: Float = 0
            for i in 0..<n { sum += x[i] * x[i] }
            let amplitude = sqrt(sum / Float(n))
            let value = amplitude.isFinite ? Int(min(100, amplitude * 520)) : 0
            Task { @MainActor [weak self] in
                if self?.capture == id, self?.released == false { meter(value) }
            }
        }
        tapInstalled = true
        do {
            engine.prepare()
            try engine.start()
        } catch {
            complete(.problem("麦克风启动失败，请检查声音输入设备。"))
            return
        }
        // Bluetooth input may still be switching profiles when the engine starts.
        // Only a real input buffer can mark the ring ready for speech.
        expire(after: 8, id: id, message: "按住超过 8 秒，录音已取消。")
    }

    func end() {
        guard !released, let id = capture else { return }
        released = true
        stopAudio()
        if let finalResult { complete(.recognized(finalResult)); return }
        request?.endAudio()
        expire(after: 6, id: id, message: "本机听写超时，录音已丢弃。")
    }

    private func expire(after seconds: Int, id: UUID, message: String) {
        deadline?.cancel()
        deadline = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(seconds)) } catch { return }
            if self?.capture == id { self?.complete(.problem(message)) }
        }
    }

    private func stopAudio() {
        engine?.stop()
        if tapInstalled {
            engine?.inputNode.removeTap(onBus: 0)
            tapInstalled = false
        }
    }

    private func complete(_ result: Outcome) {
        let callback = completion
        cancel()
        callback?(result)
    }

    func cancel() {
        capture = nil
        deadline?.cancel()
        completion = nil
        stopAudio()
        task?.cancel()
        task = nil
        request = nil
        engine = nil
        finalResult = nil
        speaker?.stopSpeaking(at: .immediate)
    }
}
