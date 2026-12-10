// roxxe-video: turns frames into an MP4 with Apple's own video writer (hardware H.264), all on this Mac.
// Usage: roxxe-video OUT.mp4 WIDTH HEIGHT FPS [AUDIO_FILE]
// Reads raw BGRA frames (WIDTH*HEIGHT*4 bytes each) from stdin until it ends. With AUDIO_FILE (e.g. a voice-over
// made by `say`), the sound is added to the video afterwards. Prints "ok <frames>" when done.
import AVFoundation
import CoreVideo
import Foundation

func fail(_ msg: String) -> Never { FileHandle.standardError.write((msg + "\n").data(using: .utf8)!); exit(1) }

let args = CommandLine.arguments
guard args.count >= 5, let w = Int(args[2]), let h = Int(args[3]), let fps = Int32(args[4]) else {
    fail("usage: roxxe-video OUT.mp4 WIDTH HEIGHT FPS [AUDIO]")
}
let out = URL(fileURLWithPath: args[1])
let audio = args.count >= 6 ? URL(fileURLWithPath: args[5]) : nil
let silent = audio == nil ? out : out.deletingLastPathComponent().appendingPathComponent(".video-\(getpid()).mp4")
try? FileManager.default.removeItem(at: silent)

guard let writer = try? AVAssetWriter(outputURL: silent, fileType: .mp4) else { fail("can't write \(silent.path)") }
let settings: [String: Any] = [AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: w, AVVideoHeightKey: h,
                               AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: w * h * 6,
                                                                 AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel]]
let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
input.expectsMediaDataInRealTime = false
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
    kCVPixelBufferWidthKey as String: w, kCVPixelBufferHeightKey as String: h])
writer.add(input)
guard writer.startWriting() else { fail("can't start: \(writer.error?.localizedDescription ?? "")") }
writer.startSession(atSourceTime: .zero)

let frameBytes = w * h * 4
let stdin = FileHandle.standardInput
var n: Int64 = 0
while true {
    var data = Data()
    while data.count < frameBytes {
        let chunk = stdin.readData(ofLength: frameBytes - data.count)
        if chunk.isEmpty { break }
        data.append(chunk)
    }
    if data.count < frameBytes { break }
    while !input.isReadyForMoreMediaData { usleep(2000) }
    guard let pool = adaptor.pixelBufferPool else { fail("no buffer pool") }
    var pb: CVPixelBuffer?
    CVPixelBufferPoolCreatePixelBuffer(nil, pool, &pb)
    guard let buf = pb else { fail("no buffer") }
    CVPixelBufferLockBaseAddress(buf, [])
    let dst = CVPixelBufferGetBaseAddress(buf)!
    let rowDst = CVPixelBufferGetBytesPerRow(buf)
    data.withUnsafeBytes { (src: UnsafeRawBufferPointer) in
        for y in 0..<h { memcpy(dst + y * rowDst, src.baseAddress! + y * w * 4, w * 4) }
    }
    CVPixelBufferUnlockBaseAddress(buf, [])
    if !adaptor.append(buf, withPresentationTime: CMTime(value: n, timescale: fps)) {
        fail("couldn't add frame \(n): \(writer.error?.localizedDescription ?? "")")
    }
    n += 1
}
input.markAsFinished()
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
if writer.status != .completed { fail("couldn't finish: \(writer.error?.localizedDescription ?? "")") }

if let audio = audio {  // add the voice-over: video + sound into one file
    let comp = AVMutableComposition()
    let v = AVURLAsset(url: silent), a = AVURLAsset(url: audio)
    let length = v.duration
    if let vt = v.tracks(withMediaType: .video).first,
       let ct = comp.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid) {
        try? ct.insertTimeRange(CMTimeRange(start: .zero, duration: length), of: vt, at: .zero)
    }
    if let at = a.tracks(withMediaType: .audio).first,
       let ct = comp.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid) {
        let dur = CMTimeMinimum(a.duration, length)
        try? ct.insertTimeRange(CMTimeRange(start: .zero, duration: dur), of: at, at: .zero)
    }
    try? FileManager.default.removeItem(at: out)
    guard let ex = AVAssetExportSession(asset: comp, presetName: AVAssetExportPresetPassthrough) else { fail("no export") }
    ex.outputURL = out
    ex.outputFileType = .mp4
    let s2 = DispatchSemaphore(value: 0)
    ex.exportAsynchronously { s2.signal() }
    s2.wait()
    try? FileManager.default.removeItem(at: silent)
    if ex.status != .completed { fail("couldn't add the sound: \(ex.error?.localizedDescription ?? "")") }
}
print("ok \(n)")
