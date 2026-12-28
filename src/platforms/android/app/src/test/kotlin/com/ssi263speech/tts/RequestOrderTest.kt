package com.ssi263speech.tts

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Which requests the service takes for fresh (RequestOrder.kt): the first, one after a stop, and one that did not
 * come at once -- a word the listener moved to, whose stop Android never told the engine of.  One the system had
 * queued, started the moment the last returned, is not.  The control, -Pssi263ImportBreak=fresh, takes none for
 * fresh, as it was: the first three cases must FAIL. */
class RequestOrderTest {
    @Test fun theFirstRequestIsFresh() {
        assertTrue(RequestOrder.fresh(hadLast = false, sinceLastMs = 0, stopSeen = false))
    }

    @Test fun aRequestAfterAStopIsFresh() {
        assertTrue("a stop while rendering, the next request at once",
                   RequestOrder.fresh(hadLast = true, sinceLastMs = 1, stopSeen = true))
    }

    @Test fun aWordMovedToIsFreshWhateverThePace() {
        // an icon's name is rendered in a moment: the listener moves on while it is still heard, or once it was
        for (ms in longArrayOf(RequestOrder.QUEUED_WITHIN_MS, 120, 250, 400, 499, 500, 2000))
            assertTrue("a request $ms ms after the last returned", RequestOrder.fresh(true, ms, false))
    }

    @Test fun aRequestQueuedBehindTheLastIsNot() {
        for (ms in longArrayOf(0, 1, 5, RequestOrder.QUEUED_WITHIN_MS - 1))
            assertFalse("a request $ms ms after the last returned", RequestOrder.fresh(true, ms, false))
    }
}
