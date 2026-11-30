package ir.sculkmc.syncplayer

import org.json.JSONObject
import kotlin.math.abs

class YoutubeCoordinator {
    private val pending=mutableMapOf<String,Pair<JSONObject,Double>>()
    private var serial=0
    private var at=0.0
    private var position=0.0
    private var playback=-1
    private var intentRevision=-1L
    private var intentUntil=0.0
    private var correctionAt=0.0
    private var driftSince:Double?=null
    private var previous:RoomTimeline?=null
    private var alignment=false
    fun reset(){pending.clear();at=0.0;position=0.0;playback=-1;previous=null;alignment=false;intentUntil=0.0;driftSince=null}
    fun realign(){previous=null;intentUntil=0.0;driftSince=null}
    fun command(value:JSONObject,now:Double):JSONObject? {
        val kind=value.getString("type")
        if(kind in listOf("load","play","pause","seek")) {
            val old=pending[kind]
            if(old!=null&&now<old.second&&value.keys().asSequence().all {old.first.opt(it)==value.opt(it)})return null
            if(kind=="load")pending.clear()
            if(kind=="play"||kind=="pause")pending.remove(if(kind=="play")"pause" else "play")
            value.put("cmdId",++serial);pending[kind]=value to now+3
        }
        return value
    }
    fun sample(value:JSONObject,now:Double):Boolean {
        val sampled=value.optDouble("sampleAt",now);val pos=value.optDouble("position",0.0)
        if(!sampled.isFinite()||!pos.isFinite()||sampled<now-3||sampled>now+.2||sampled<at)return false
        at=sampled;position=pos.coerceAtLeast(0.0);playback=value.optInt("state",-1)
        val acks=value.optJSONArray("acks")
        pending.keys.toList().forEach {kind->
            val (request,until)=pending[kind]!!
            if(now>=until||(acks!=null&&(0 until acks.length()).any {acks.optInt(it)==request.getInt("cmdId")}))pending.remove(kind)
        }
        return true
    }
    fun actual(now:Double)=position+if(playback==1)(now-at).coerceIn(0.0,1.0) else 0.0
    fun provisional(revision:Long,now:Double){intentRevision=revision;intentUntil=now+2.5}
    fun decisions(target:RoomTimeline,serverNow:Double,duration:Double,playable:Boolean,now:Double):List<JSONObject> {
        if(target.revision<=intentRevision&&now<intentUntil)return emptyList()
        val position=target.positionAt(serverNow,duration);val error=position-actual(now)
        val old=previous
        if(old==null||old.revision!=target.revision){alignment=old==null||(old.playing==target.playing&&abs(target.position-old.positionAt(target.at,duration))>.005)||(old.playing!=target.playing&&abs(error)>.5);previous=target}
        val stable=playback !in listOf(-1,3,5)&&pending.values.none {now<it.second}&&now-at<=.5
        val canSeek=stable||(playback in listOf(2,5)&&"load" !in pending&&"seek" !in pending)
        val result=mutableListOf<JSONObject>()
        if(alignment&&canSeek){if(abs(error)>.1){result+=JSONObject().put("type","seek").put("position",position);correctionAt=now};alignment=false}
        else if(stable&&target.playing&&playable) {
            if(abs(error)<.25)driftSince=null
            else if(abs(error)>.4){if(driftSince==null)driftSince=now;if(now-driftSince!!>=1&&now-correctionAt>=2){result+=JSONObject().put("type","seek").put("position",position);correctionAt=now;driftSince=null}}
        }
        val playing=target.playing&&playable
        if(playing&&playback !in listOf(1,3))result+=JSONObject().put("type","play")
        else if(!playing&&playback in listOf(1,3))result+=JSONObject().put("type","pause")
        return result
    }
}
