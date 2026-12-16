// MIDI を SoundFont の音色でオフライン描画する（macOS の AVFoundation。make_bgm.sh が $PR_EXPLAINER_VIDEO_HOME/bin/render-midi にコンパイルして使う）。
// 使い方: render-midi <in.mid> <tracks.json> <GeneralUser-GS.sf2> <out.wav> [solo=<トラック名>]
// solo を付けると、そのトラックだけを鳴らす（パートの確認用）。
import AVFoundation
import Foundation

let args = CommandLine.arguments
guard args.count >= 5 else { fatalError("usage: render in.mid tracks.json sf2 out.wav [solo=name]") }
let midiURL = URL(fileURLWithPath: args[1])
let sf2URL = URL(fileURLWithPath: args[3])
let outURL = URL(fileURLWithPath: args[4])
let solo = args.count > 5 && args[5].hasPrefix("solo=") ? String(args[5].dropFirst(5)) : nil

let meta = try JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: args[2]))) as! [String: Any]
let tracksMeta = meta["tracks"] as! [[String: Any]]
let rv = meta["reverb"] as! [String: Any]

let sr = 44100.0
let format = AVAudioFormat(standardFormatWithSampleRate: sr, channels: 2)!
let engine = AVAudioEngine()
let mixer = AVAudioMixerNode()
let reverb = AVAudioUnitReverb()
engine.attach(mixer)
engine.attach(reverb)
reverb.loadFactoryPreset(rv["preset"] as! String == "largeHall" ? .largeHall : .mediumRoom)
reverb.wetDryMix = Float(rv["wetDryMix"] as! Double)
engine.connect(mixer, to: reverb, format: format)
engine.connect(reverb, to: engine.mainMixerNode, format: format)

var samplers: [AVAudioUnitSampler] = []
for t in tracksMeta {
    let s = AVAudioUnitSampler()
    engine.attach(s)
    engine.connect(s, to: mixer, format: format)
    let drum = t["drum"] as! Bool
    try s.loadSoundBankInstrument(at: sf2URL, program: UInt8(t["program"] as! Int),
                                  bankMSB: drum ? 0x78 : 0x79, bankLSB: 0)
    var vol = Float(t["volume"] as! Double)
    if let solo = solo, solo != (t["name"] as! String) { vol = 0 }
    s.volume = vol
    if let g = t["gain_db"] as? Double { s.overallGain = Float(g) }
    samplers.append(s)
}

try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: 4096)
try engine.start()

let seq = AVAudioSequencer(audioEngine: engine)
try seq.load(from: midiURL, options: [])
// tempoTrack を除く MIDI トラックを 1 本ずつサンプラーへ
let tr = seq.tracks
FileHandle.standardError.write("sequencer tracks: \(tr.count)\n".data(using: .utf8)!)
precondition(tr.count >= samplers.count, "track count mismatch")
let off = tr.count - samplers.count  // 先頭に余分なトラックがあれば飛ばす
var length = 0.0
for (i, s) in samplers.enumerated() {
    tr[i + off].destinationAudioUnit = s
    length = max(length, tr[i + off].lengthInSeconds)
}
seq.prepareToPlay()
try seq.start()

let total = AVAudioFramePosition((length + 3.5) * sr)
let outFile = try AVAudioFile(forWriting: outURL, settings: [
    AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: sr, AVNumberOfChannelsKey: 2,
    AVLinearPCMBitDepthKey: 24, AVLinearPCMIsFloatKey: false,
])
let buf = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: 4096)!
while engine.manualRenderingSampleTime < total {
    let n = AVAudioFrameCount(min(4096, total - engine.manualRenderingSampleTime))
    let st = try engine.renderOffline(n, to: buf)
    if st == .success { try outFile.write(from: buf) } else if st == .error { fatalError("render error") }
}
print("rendered \(Double(total) / sr) s -> \(outURL.path)")
