import AVFoundation
import Speech
import WebKit

/// Gives the website's voice widget the iPhone's own speech recognition and voices.
/// It offers the same `window.AndroidVoice` methods as the Android app, so the widget works unchanged.
final class VoiceBridge: NSObject, WKScriptMessageHandler, AVSpeechSynthesizerDelegate {
    weak var webView: WKWebView?

    private var frame: WKFrameInfo?
    private let synth = AVSpeechSynthesizer()
    private let engine = AVAudioEngine()
    private var recognizer: SFSpeechRecognizer?
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var silenceTimer: Timer?
    private var heard = ""

    override init() {
        super.init()
        synth.delegate = self
    }

    /// Script added to every frame: `window.AndroidVoice` backed by messages to this class.
    func shimScript() -> String {
        let langs = Array(Set(AVSpeechSynthesisVoice.speechVoices().map { $0.language })).sorted()
        let data = (try? JSONSerialization.data(withJSONObject: langs)) ?? Data("[]".utf8)
        let voices = String(data: data, encoding: .utf8) ?? "[]"
        // Languages this iPhone can listen in, e.g. ["en-IN","hi-IN"]; the website uses Bhashini for the rest
        let sttCodes = SFSpeechRecognizer.supportedLocales().map { $0.identifier.replacingOccurrences(of: "_", with: "-") }.sorted()
        let sttData = (try? JSONSerialization.data(withJSONObject: sttCodes)) ?? Data("[]".utf8)
        let stt = String(data: sttData, encoding: .utf8) ?? "[]"
        return """
        (function(){
          if (window.AndroidVoice || !window.webkit || !window.webkit.messageHandlers || !window.webkit.messageHandlers.voice) return;
          var st = {state:"idle", text:"", partial:"", message:""}, speaking = false, voices = \(voices), stt = \(stt);
          function post(m){ try { window.webkit.messageHandlers.voice.postMessage(m); } catch (e) {} }
          window.__iosVoiceUpdate = function(o){
            for (var k in o) { if (k === "speaking") speaking = o[k]; else st[k] = o[k]; }
          };
          window.AndroidVoice = {
            listen: function(lang){ st = {state:"listening", text:"", partial:"", message:""}; post({cmd:"listen", lang:lang}); },
            stopListening: function(){ post({cmd:"stopListening"}); },
            poll: function(){ var r = JSON.stringify(st); if (st.state === "done" || st.state === "error") st.state = "idle"; return r; },
            speak: function(words, lang){ speaking = true; post({cmd:"speak", text:String(words || ""), lang:String(lang || "en-IN")}); },
            isSpeaking: function(){ return speaking; },
            stopSpeaking: function(){ speaking = false; post({cmd:"stopSpeaking"}); },
            voices: function(){ return JSON.stringify(voices); },
            sttLangs: function(){ return JSON.stringify(stt); }
          };
        })();
        """
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        frame = message.frameInfo
        guard let body = message.body as? [String: Any], let cmd = body["cmd"] as? String else { return }
        switch cmd {
        case "listen": listen(lang: body["lang"] as? String ?? "en-IN")
        case "stopListening": finishListening()
        case "speak": speak(body["text"] as? String ?? "", lang: body["lang"] as? String ?? "en-IN")
        case "stopSpeaking": synth.stopSpeaking(at: .immediate)
        default: break
        }
    }

    private func push(_ update: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: update),
              let json = String(data: data, encoding: .utf8) else { return }
        let js = "window.__iosVoiceUpdate && window.__iosVoiceUpdate(\(json));"
        DispatchQueue.main.async {
            guard let web = self.webView else { return }
            web.evaluateJavaScript(js, in: self.frame, in: .page, completionHandler: nil)
        }
    }

    private func fail(_ message: String) {
        push(["state": "error", "message": message, "partial": ""])
    }

    // MARK: listening

    private func listen(lang: String) {
        synth.stopSpeaking(at: .immediate)
        SFSpeechRecognizer.requestAuthorization { status in
            DispatchQueue.main.async {
                guard status == .authorized else {
                    self.fail("Please allow Speech Recognition for Govt Schemes AI in Settings.")
                    return
                }
                AVAudioSession.sharedInstance().requestRecordPermission { ok in
                    DispatchQueue.main.async {
                        if ok { self.startRecognition(lang) } else { self.fail("Please allow the microphone for Govt Schemes AI in Settings.") }
                    }
                }
            }
        }
    }

    private func startRecognition(_ lang: String) {
        stopRecognition()
        guard let rec = SFSpeechRecognizer(locale: Locale(identifier: lang)), rec.isAvailable else {
            fail("This iPhone can't listen in this language yet. Please type your message instead.")
            return
        }
        recognizer = rec
        let session = AVAudioSession.sharedInstance()
        do {
            try session.setCategory(.playAndRecord, mode: .measurement, options: [.defaultToSpeaker, .duckOthers])
            try session.setActive(true, options: .notifyOthersOnDeactivation)
        } catch {
            fail("The microphone is busy. Please try again.")
            return
        }
        let req = SFSpeechAudioBufferRecognitionRequest()
        req.shouldReportPartialResults = true
        request = req
        let input = engine.inputNode
        input.removeTap(onBus: 0)
        input.installTap(onBus: 0, bufferSize: 1024, format: input.outputFormat(forBus: 0)) { buffer, _ in
            req.append(buffer)
        }
        engine.prepare()
        do {
            try engine.start()
        } catch {
            request = nil
            fail("The microphone is busy. Please try again.")
            return
        }
        heard = ""
        push(["state": "listening", "text": "", "partial": "", "message": ""])
        waitForSilence(seconds: 7)
        task = rec.recognitionTask(with: req) { [weak self] result, error in
            DispatchQueue.main.async {
                guard let self = self, self.request === req else { return }
                if let result = result {
                    self.heard = result.bestTranscription.formattedString
                    self.push(["partial": self.heard])
                    self.waitForSilence(seconds: 1.6)      // stop after a short pause
                    if result.isFinal { self.finishListening() }
                } else if error != nil {
                    self.finishListening()
                }
            }
        }
    }

    private func waitForSilence(seconds: TimeInterval) {
        silenceTimer?.invalidate()
        silenceTimer = Timer.scheduledTimer(withTimeInterval: seconds, repeats: false) { [weak self] _ in
            self?.finishListening()
        }
    }

    private func finishListening() {
        guard request != nil else { return }
        let text = heard
        stopRecognition()
        push(["state": "done", "text": text, "partial": ""])
    }

    private func stopRecognition() {
        silenceTimer?.invalidate()
        silenceTimer = nil
        if engine.isRunning { engine.stop() }
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        request = nil
        task?.cancel()
        task = nil
    }

    // MARK: speaking

    private func speak(_ text: String, lang: String) {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
        try? session.setActive(true)
        synth.stopSpeaking(at: .immediate)
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(language: lang)
            ?? AVSpeechSynthesisVoice(language: String(lang.prefix(2)))
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate * 0.95
        synth.speak(utterance)
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didStart utterance: AVSpeechUtterance) {
        push(["speaking": true])
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        push(["speaking": false])
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        push(["speaking": false])
    }
}
