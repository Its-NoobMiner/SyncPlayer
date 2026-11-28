package ir.sculkmc.syncplayer
import org.junit.Test
import org.junit.Assert.*
class UiActionGateTest {
    @Test fun repeatedJoinRequestsRecoverAsTheWindowClears() {
        var now=0L
        var notices=0
        val gate=UiActionGate({notices++},{now})
        repeat(16){assertTrue(gate.allow("request:join"))}
        repeat(4){assertFalse(gate.allow("request:join"))}
        assertEquals(1,notices)
        assertTrue(gate.allow("request:directory"))
        assertTrue(gate.allow("request:join",true))
        now=9999
        assertFalse(gate.allow("request:join"))
        now=10000
        assertTrue(gate.allow("request:join"))
    }
    @Test fun playbackAndChatIgnoreClientClickLimits() {
        val gate=UiActionGate(clock={0})
        repeat(40){
            assertTrue(gate.allow("request:seek"))
            assertTrue(gate.allow("request:transport"))
            assertTrue(gate.allow("request:chat"))
        }
    }
    @Test fun localControlsStayImmediateAndNeverNotify() {
        var notices=0;val gate=UiActionGate({notices++},{0})
        repeat(30){for(key in listOf("language","player:fullscreen","player-fit","player-orientation","player:volume","subtitle-original"))assertTrue(gate.allow(key))}
        assertEquals(0,notices)
    }
}
