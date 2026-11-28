package ir.sculkmc.syncplayer

import java.nio.ByteBuffer
import java.security.MessageDigest
import kotlin.math.max

object ContentId {
    const val BLOCK=128*1024
    fun ranges(size:Long):List<Pair<Long,Int>> {
        require(size>0)
        return if(size<=BLOCK*8)listOf(0L to size.toInt()) else (0..7).map { it*(size-BLOCK)/7 to BLOCK }
    }
    fun digest(size:Long,read:(Long,Int)->ByteArray):String {
        val result=MessageDigest.getInstance("SHA-256")
        result.update("SPContent/1\u0000".toByteArray());result.update(ByteBuffer.allocate(8).putLong(size).array())
        ranges(size).forEach { (offset,length)->
            val bytes=read(offset,length);require(bytes.size==length)
            result.update(ByteBuffer.allocate(16).putLong(offset).putLong(length.toLong()).array());result.update(bytes)
        }
        return result.digest().joinToString(""){"%02x".format(it.toInt() and 255)}
    }
}

class RoomClock {
    private val samples=ArrayDeque<Pair<Double,Double>>()
    val ready get()=samples.size>=8
    val rtt get()=samples.minOfOrNull { it.first } ?: .1
    val offset:Double get() {
        val best=samples.sortedBy { it.first }.take(8).map { it.second }.sorted()
        return if(best.isEmpty())0.0 else best[best.size/2]
    }
    fun add(t0:Double,t3:Double,t1:Double,t2:Double) {
        if(!listOf(t0,t1,t2,t3).all { it.isFinite() })return
        val delay=(t3-t0)-(t2-t1);if(delay<0||delay>30)return
        samples.addLast(max(0.0,delay) to ((t1-t0)+(t2-t3))/2)
        if(samples.size>32)samples.removeFirst()
    }
}

data class RoomTimeline(val at:Double,val position:Double,val playing:Boolean,val revision:Long) {
    fun positionAt(now:Double,duration:Double)=(position+if(playing)max(0.0,now-at) else 0.0).coerceIn(0.0,duration)
}
