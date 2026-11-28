package ir.sculkmc.syncplayer

import org.junit.Assert.*
import org.junit.Test

class WireTest {
    @Test fun pythonContentFingerprintGoldenVector() {
        assertEquals("ecd5ae19f71960f447fbe437dcfa3a69a5595b1e3ca0ffa1c249595cd1f1e16a",ContentId.digest(6){_,_->"sample".toByteArray()})
        assertEquals(1024*1024,ContentId.ranges(10000000).sumOf {it.second})
        assertEquals(10000000L-ContentId.BLOCK,ContentId.ranges(10000000).last().first)
    }
    @Test fun monotonicClockRejectsSlowOutlier() {
        val clock=RoomClock()
        repeat(8){clock.add(100.0,100.1,110.04,110.05)}
        assertTrue(clock.ready);assertEquals(9.995,clock.offset,.0001)
        clock.add(100.0,103.0,112.0,112.0)
        assertEquals(9.995,clock.offset,.0001)
    }
}
