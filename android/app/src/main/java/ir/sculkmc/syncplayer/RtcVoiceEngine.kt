package ir.sculkmc.syncplayer

import android.content.Context
import io.livekit.android.LiveKit
import io.livekit.android.LiveKitOverrides
import io.livekit.android.AudioOptions
import io.livekit.android.RoomOptions
import io.livekit.android.ConnectOptions
import io.livekit.android.events.RoomEvent
import io.livekit.android.events.collect
import io.livekit.android.room.Room
import io.livekit.android.room.participant.AudioTrackPublishDefaults
import io.livekit.android.room.track.LocalAudioTrackOptions
import io.livekit.android.room.track.RemoteAudioTrack
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONObject
import livekit.org.webrtc.AudioTrackSink

/** Native WebRTC, with capture explicitly disabled until the microphone button. */
class RtcVoiceEngine(private val context:Context,private val status:(Boolean,String)->Unit,private val microphone:(Boolean)->Unit={}) {
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.Main.immediate)
    private var room:Room?=null
    private val remote=mutableMapOf<String,RemoteAudioTrack>()
    private val gains=mutableMapOf<String,Int>()
    @Volatile var muted=true;private set
    @Volatile var deafened=false;private set
    @Volatile var ready=false;private set
    @Volatile var receivedFrames=0L;private set
    private var generation=0
    private var sessionJob:Job?=null
    private var captureJob:Job?=null
    private val captureLock=Mutex()
    fun start(config:JSONObject) {
        stop();val current=generation
        val endpoints=try {VoiceEndpointPolicy.ice(config) to VoiceEndpointPolicy.http(config)}catch(_:Exception){status(false,"Voice server configuration unavailable");return}
        val rtc=endpoints.first
        val session=CoroutineScope(scope.coroutineContext+SupervisorJob(scope.coroutineContext[Job]).also {sessionJob=it})
        val connection=LiveKit.create(context,options=RoomOptions(
            audioTrackCaptureDefaults=LocalAudioTrackOptions(noiseSuppression=true,echoCancellation=true,autoGainControl=true),
            audioTrackPublishDefaults=AudioTrackPublishDefaults(audioBitrate=32000,dtx=true,red=true)),
            overrides=LiveKitOverrides(okHttpClient=endpoints.second,audioOptions=AudioOptions(audioOutputType=io.livekit.android.AudioType.MediaAudioType(),disableCommunicationModeWorkaround=true,disableAudioPrewarming=true)))
        room=connection
        session.launch {
            connection.events.collect {event->
                if(generation!=current)return@collect
                when(event) {
                    is RoomEvent.Connected,is RoomEvent.Reconnected->{ready=true;status(true,"")}
                    is RoomEvent.Reconnecting->{ready=false;status(false,"Reconnecting voice")}
                    is RoomEvent.Disconnected->{ready=false;status(false,"Voice disconnected")}
                    is RoomEvent.TrackSubscribed->{
                        val audio=event.track as? RemoteAudioTrack ?: return@collect
                        val identity=event.participant.identity?.value?:return@collect
                        remote[identity]=audio;applyVolume(identity)
                        // Count delivery only: no audio bytes are retained or recorded.
                        audio.addSink(AudioTrackSink { _,_,_,_,_,_->receivedFrames++ })
                    }
                    is RoomEvent.TrackUnsubscribed->remote.remove(event.participant.identity?.value)
                    else->Unit
                }
            }
        }
        session.launch {try {connection.connect(config.getString("url"),config.getString("token"),ConnectOptions(autoSubscribe=true,audio=false,video=false,rtcConfig=rtc));if(generation==current){ready=true;status(true,"")}}
            catch(_:Exception){if(generation==current){ready=false;status(false,"Voice connection failed")}}}
    }
    fun unmute():Boolean {
        if(!ready)return false
        muted=false
        val current=generation
        captureJob=scope.launch {
            captureLock.withLock {
                if(current!=generation||muted)return@withLock
                try {if(room?.localParticipant?.setMicrophoneEnabled(true)!=true)error("Microphone unavailable");if(current==generation)microphone(!muted)}
                catch(_:Exception){if(current==generation){muted=true;microphone(false);status(ready,"Microphone unavailable")}}
            }
        }
        return true
    }
    fun mute(){muted=true;val current=generation;scope.launch {captureLock.withLock {if(current==generation){runCatching {room?.localParticipant?.setMicrophoneEnabled(false)};microphone(false)}}}}
    fun setDeafened(value:Boolean){deafened=value;remote.keys.toList().forEach {applyVolume(it)}}
    fun setGain(member:String,value:Int){gains[member]=value.coerceIn(0,100);applyVolume(member)}
    private fun applyVolume(member:String){remote[member]?.setVolume(if(deafened)0.0 else (gains[member]?:100)/100.0)}
    fun audioDevices():List<String> = room?.audioSwitchHandler?.availableAudioDevices?.map {it.name}?:emptyList()
    fun selectDevice(name:String?){val handler=room?.audioSwitchHandler?:return;handler.selectDevice(if(name==null)null else handler.availableAudioDevices.firstOrNull {it.name==name})}
    fun stop(){generation++;captureJob?.cancel();captureJob=null;sessionJob?.cancel();sessionJob=null;ready=false;muted=true;remote.clear();room?.disconnect();room?.release();room=null;microphone(false);status(false,"")}
    fun close(){stop();scope.cancel()}
}
