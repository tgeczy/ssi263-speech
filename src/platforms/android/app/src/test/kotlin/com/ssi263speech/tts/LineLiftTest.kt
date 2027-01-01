package com.ssi263speech.tts

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Which requests "Lift line starts" lifts (LineLift.kt), on timings measured on a phone (BackTalk on a Nothing Phone,
 * Android 17, 2026-12-31; each a request's time against the end of the last one's sound, and its length).
 * The controls: -Pssi263ImportBreak=lift-one, one request just after the end is enough for a read, so a single move
 * that falls there is missed (aMoveThatFallsWhereAReadsPiecesDo must FAIL); lift-queued, the system's queue not
 * known (aRequestTheSystemQueuedIsNotLifted must FAIL). */
class LineLiftTest {
    /** Requests in turn, each (ms from the end of the last one's sound, its own length in ms), the first one after a
     *  text that was cut off: which are lifted.  Each is rendered in 100 ms, or its length when that is less. */
    private fun run(mode: Int, pieces: List<Pair<Long, Long>>): List<Boolean> {
        val rule = LineLift()
        var now = 100_000L
        var last: LineLift.Last? = LineLift.Last(now - 900, 2000, false, now - 5)
        var stop = true                                    // ... a stop told while it was rendered
        return pieces.map { (gap, length) ->
            val l = last!!
            if (!stop) now = l.firstAudio + l.lengthMs + gap
            val lifted = rule.lifts(mode, now, l, stop)
            stop = false
            last = LineLift.Last(now + 60, length, true, now + 60 + minOf(length, 100))
            lifted
        }
    }

    // "Read from focused item" on two pages: the piece moved to, then each piece's gap and length
    private val shortPage = listOf(0L to 977L, 162L to 676L, 142L to 256L, 120L to 737L, 136L to 1106L, 135L to 1070L,
                                   149L to 377L, 143L to 1071L, 134L to 260L, 139L to 1367L, 151L to 740L)
    private val longPage = listOf(0L to 3581L, 156L to 410L, 138L to 4972L, 136L to 260L, 125L to 1338L, 106L to 3232L,
                                  136L to 768L, 128L to 7974L, 119L to 255L, 113L to 676L, 146L to 1780L,
                                  153L to 1090L, 135L to 729L)

    @Test fun aReadIsLiftedForItsFirstTwoPiecesAndNoMore() {
        for (page in listOf(shortPage, longPage)) {
            val lifted = run(LineLift.PREDICTIVE, page)
            // the piece moved to, and the first that follows it; then the read is known
            assertEquals(listOf(true, true) + List(page.size - 2) { false }, lifted)
        }
    }

    @Test fun aMoveIsLifted() {
        // after a text cut off (the helper's start); long after the last one ended; and while the last one, all
        // rendered, still had sound to play (640 ms of its 3.1 s) -- a stop Android never tells the engine of
        assertEquals(listOf(true, true, true, true),
                     run(LineLift.PREDICTIVE, listOf(0L to 700L, 1980L to 700L, 2351L to 3100L, -640L to 700L)))
    }

    @Test fun aMoveThatFallsWhereAReadsPiecesDo() {
        // one request just after the end says nothing: moves come there too, and the next one, elsewhere, is a move
        val lifted = run(LineLift.PREDICTIVE, listOf(0L to 700L, 130L to 700L, 900L to 700L, 140L to 700L, 450L to 700L))
        assertEquals("a single move just after the end was taken for reading on", List(5) { true }, lifted)
    }

    @Test fun aRequestTheSystemQueuedIsNotLifted() {
        // queued behind the last by the system: started the moment it returned, with its sound still to be heard
        val rule = LineLift()
        val last = LineLift.Last(firstAudio = 1000, lengthMs = 1567, whole = true, returned = 1263)
        assertTrue(rule.lifts(LineLift.PREDICTIVE, 0, null, false))
        assertFalse("a request the system had queued was lifted", rule.lifts(LineLift.PREDICTIVE, 1264, last, false))
        // ... but one that comes at once after a stop was told is a move, and so is one 31 ms after (measured)
        assertTrue(LineLift().lifts(LineLift.PREDICTIVE, 1264, last, true))
        assertTrue(LineLift().lifts(LineLift.PREDICTIVE, 1294, last, false))
    }

    @Test fun alwaysLiftsEveryRequestAndOffNone() {
        assertEquals(List(shortPage.size) { true }, run(LineLift.ALWAYS, shortPage))
        assertEquals(List(shortPage.size) { false }, run(LineLift.OFF, shortPage))
    }

    @Test fun theOldSwitchIsReadAsPredictive() {
        assertEquals(LineLift.PREDICTIVE, SsiSettings.lineLift(true))      // 0.9.6's switch, on
        assertEquals(LineLift.OFF, SsiSettings.lineLift(false))
        assertEquals(LineLift.OFF, SsiSettings.lineLift(null))             // never set
        assertEquals(LineLift.ALWAYS, SsiSettings.lineLift(2))
        assertEquals(LineLift.PREDICTIVE, SsiSettings.lineLift(1))
        assertEquals(LineLift.OFF, SsiSettings.lineLift(0))
        assertEquals(LineLift.ALWAYS, SsiSettings.lineLift(7))             // out of range: the nearest
    }
}
