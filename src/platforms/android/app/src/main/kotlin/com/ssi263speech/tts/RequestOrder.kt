// Was a request queued behind the last one, or did the listener move on?  (No Android in it, so the JVM tests run it.)
//
// Android does not say.  A stop reaches an engine only while it is still rendering, and a short text -- an icon's name
// -- is rendered whole before it is heard: the screen reader's flush then only empties the framework's audio.  But a
// request the system had queued is started the moment the last one returns (0 to 1 ms on a Nothing Phone,
// test_device_lift.py), and one a screen reader sends for a move, or once the last was heard, comes later.  So: at
// once and no stop since, queued; else fresh.  A fresh request's first line is lifted when the Braille Lite's "Lift
// line starts" is on (ssa_engine.h ssa_fresh); with it off nothing changes.
package com.ssi263speech.tts

object RequestOrder {
    // The JVM tests' must-fail control: -Pssi263ImportBreak=fresh takes no request for a fresh one, as it was
    private val CONTROL = System.getProperty("ssi263.import.break") ?: ""

    /** A request the system queued behind another is started within this of the other's return. */
    const val QUEUED_WITHIN_MS = 60L

    /** Not queued behind the last request: the first one, one after a stop, or one that did not come at once. */
    fun fresh(hadLast: Boolean, sinceLastMs: Long, stopSeen: Boolean): Boolean =
        CONTROL != "fresh" && (!hadLast || stopSeen || sinceLastMs >= QUEUED_WITHIN_MS)
}
