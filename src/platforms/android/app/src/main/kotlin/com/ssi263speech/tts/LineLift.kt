// Which requests the Braille Lite's "Lift line starts" lifts: was this text moved to, or is it reading on?  (No
// Android in it, so the JVM tests run it: LineLiftTest.kt.)  The rule is Apple's (extension/LineLift.swift), with this
// system's own numbers.
//
// The unit lifts the start of a line moved to, never one read on to.  Android does not say which a request is: a stop
// reaches an engine only while it is still rendering, and a short text -- an icon's name -- is rendered whole before it
// is heard.  What can be told, measured with a trace of every request (2026-12-31, BackTalk on a Nothing Phone,
// Android 17; the gaps are against the end of the last text's sound, taken as its first audio handed over plus its
// length):
// - a request the system itself had queued behind another starts the moment the last one's rendering returns (0 to 1
//   ms), whatever is still to be heard.
// - a text cut off: its next request comes while it still has sound to play (hundreds of ms before its end), and not
//   at the last one's return.
// - a continuous read ("Read from focused item"): each piece 96 to 168 ms after the last one's sound has ended, 45
//   pieces in four reads of two web pages and the system's Settings, whatever their length (0.26 to 8 s).
// - a move once the last text was heard: at any time after its end, so now and then where a read's pieces come.
// So a request is reading on when the system had queued it, or when it and the one before it both came just as the
// last had ended: a read's first two pieces are lifted and the rest are not, and a move is missed only when two in a
// row fall on that moment.  Counting the time since the last request returned instead (0.9.6's first rule) told
// nothing: a read's pieces came 364 to 826 ms after it, as moves do.
package com.ssi263speech.tts

class LineLift {
    /** The last request as the listener had it (times in ms, one clock). */
    data class Last(val firstAudio: Long,   // when its first sound was handed to the system
                    val lengthMs: Long,     // its sound and its pauses
                    val whole: Boolean,     // all of it was handed over: no stop came first
                    val returned: Long)     // when its rendering returned

    // how many requests in a row came just as the last had ended
    private var close = 0

    /** Whether the request that comes at `now` is lifted; `last` is null for the first one, `stopSince`: the system
     *  told the engine of a stop since the last request began. */
    fun lifts(mode: Int, now: Long, last: Last?, stopSince: Boolean): Boolean {
        val queued = CONTROL != "lift-queued" && last != null && !stopSince && now - last.returned < QUEUED_WITHIN_MS
        close = when {
            queued -> READ_ON
            last != null && last.whole && !stopSince &&
                now - (last.firstAudio + last.lengthMs) in JUST_AFTER_MS -> close + 1
            else -> 0
        }
        return when (mode) {
            ALWAYS -> true
            PREDICTIVE -> close < if (CONTROL == "lift-one") 1 else READ_ON
            else -> false
        }
    }

    companion object {
        /** The setting (SsiSettings.LINE_LIFT): off; predictive, the above; always, every request.  As Apple's. */
        const val OFF = 0
        const val PREDICTIVE = 1
        const val ALWAYS = 2

        /** Requests in a row just after the end that make a read. */
        const val READ_ON = 2

        /** A request the system queued behind another is started within this of the other's return (measured: 0, 0,
         *  1 and 1 ms; a move came 31 ms after one). */
        const val QUEUED_WITHIN_MS = 10L

        /** Just as the last text has ended: ms from its end, the measured 96 to 168 with room on both sides (another
         *  phone's sound may reach its speaker sooner or later than this one's). */
        val JUST_AFTER_MS = 50L..230L

        // The JVM tests' must-fail controls (-Pssi263ImportBreak=...): lift-one, one request just after the end is
        // enough for a read, so a single move that falls there is missed; lift-queued, the system's queue not known
        private val CONTROL = System.getProperty("ssi263.import.break") ?: ""
    }
}
