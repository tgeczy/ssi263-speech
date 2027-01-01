// LineLift.swift -- which requests the Braille Lite's "Lift line starts" lifts: was this text moved to, or is it reading
// on?  (No Audio Unit in it, so the host-side test runs it: ExtensionTests.swift.)
//
// The unit lifts the start of a line moved to, never one read on to.  The system does not say which a request is: it
// carries its SSML and its voice alone, and on the Mac cancelSpeechRequest comes before every request, a queued one's
// too.  What can be told, measured with a trace of every call (2026-12-31, VoiceOver on macOS 26.7 and an iPhone 17 Pro):
// - a text cut off: its next request comes while it still has sound to play.  iOS, which takes the sound as it is
//   played, 0.33 s ahead, cancels then, with sound not handed over yet; on the Mac, which takes it all at once, only
//   the clock says so (400 ms and more before its end).
// - read all: each piece 10 to 126 ms after the last one's sound has ended.
// - a move once the last text was heard: at any time after its end -- and 2 of a person's 10 came 21 and 25 ms after
//   it, where read all's pieces come.  Taking every such request as reading on left those moves flat now and then.
// So a request is reading on only when it and the one before it both came just as the last had ended: read all's first
// two pieces are lifted and the rest are not, and a move is missed only when two in a row fall on that moment.
//
// MIT.

struct LineLift {
    /// The setting (SsiShared.Key.lineLift): off; predictive, the above; always, every request.
    enum Mode: Int { case off = 0, predictive, always }

    /// The last request as the listener had it.
    struct Last {
        var start: Double               // when its first sound was asked for (s)
        var length: Double              // its sound and its pauses (s)
        var whole: Bool                 // all of it was handed over, and no cancel came before that
    }

    /// Just as the last text has ended: seconds from its end, the measured -0.05 ... 0.126 with room on both sides.
    static let justAfter = -0.1...0.18

    /// How many requests in a row came just as the last had ended.
    private var close = 0

    /// Whether the request that comes now is lifted; `last` is nil for the first one.
    mutating func lifts(_ mode: Mode, now: Double, last: Last?, closeToReadOn: Int = 2) -> Bool {
        if let l = last, l.whole, LineLift.justAfter.contains(now - (l.start + l.length)) {
            close += 1
        } else {
            close = 0
        }
        switch mode {
        case .off: return false
        case .always: return true
        case .predictive: return close < closeToReadOn
        }
    }
}
