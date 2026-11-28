package ir.sculkmc.syncplayer

import android.os.SystemClock
import androidx.compose.runtime.*
import java.util.ArrayDeque

class UiActionGate(private val blocked:()->Unit={},private val clock:()->Long={SystemClock.elapsedRealtime()}) {
    private data class Entry(val requests:ArrayDeque<Long> =ArrayDeque(),var notice:Long= -10000)
    private val entries=mutableMapOf<String,Entry>()
    private val gated=setOf("request:join","request:directory","request:media","request:permissions","request:admission")
    fun allow(key:String,bypass:Boolean=false):Boolean {
        if(bypass||key !in gated)return true
        val now=clock()
        val entry=entries.getOrPut(key){Entry()}
        while(entry.requests.isNotEmpty()&&now-entry.requests.first>=10000)entry.requests.removeFirst()
        if(entry.requests.size>=16){
            if(now-entry.notice>=8000){entry.notice=now;blocked()}
            return false
        }
        entry.requests.addLast(now)
        return true
    }
}

val LocalUiActionGate=staticCompositionLocalOf<UiActionGate?> {null}

@Composable fun guardedClick(key:String,bypass:Boolean=false,action:()->Unit):()->Unit {
    val gate=LocalUiActionGate.current;val latest=rememberUpdatedState(action)
    return remember(gate,key,bypass){{if(gate?.allow(key,bypass)!=false)latest.value()}}
}

@Composable fun guardedToggle(key:String,action:(Boolean)->Unit):(Boolean)->Unit {
    val gate=LocalUiActionGate.current;val latest=rememberUpdatedState(action)
    return remember(gate,key){{value->if(gate?.allow(key)!=false)latest.value(value)}}
}
