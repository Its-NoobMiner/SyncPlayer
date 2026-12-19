package ir.sculkmc.syncplayer

import android.app.Application
import android.content.Intent
import android.net.Uri
import android.os.SystemClock
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.*
import androidx.media3.common.text.Cue
import androidx.media3.common.text.CueGroup
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.datasource.HttpDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import io.github.anilbeesetti.nextlib.media3ext.ffdecoder.NextRenderersFactory
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import okhttp3.*
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.TimeUnit
import kotlin.math.abs

fun monotonic()=SystemClock.elapsedRealtimeNanos()/1e9
data class Member(val id:String,val name:String,val ready:Boolean,val owner:Boolean,val canControl:Boolean,val canSpeak:Boolean,val voiceActive:Boolean,val client:String="unknown",val temporaryManager:Boolean=false)
data class Chat(val id:String,val name:String,val text:String,val reply:JSONObject?=null)
data class RoomSummary(val code:String,val creator:String,val count:Int,val capacity:Int,val full:Boolean,val reserved:Boolean,val founder:Boolean=false,val public:Boolean=false)
data class JoinRequest(val id:String,val name:String)
data class UiNotice(val id:Long,val message:String,val code:String="",val kind:String="info")
data class UiState(
    val directoryMore:Boolean=false,val directoryPage:Int=0,val language:String="en",val capacity:Int=8,val ownerReserved:Boolean=false,val publicRooms:List<RoomSummary> =emptyList(),val recent:RoomSummary?=null,val joinRequests:List<JoinRequest> =emptyList(),val joining:Boolean=false,val reply:Chat?=null,val chatSending:Boolean=false,val chatAck:String="",
    val connected:Boolean=false,val connecting:Boolean=false,val pendingRoom:String="",val room:String="",val id:String="",val owner:Boolean=false,val canControl:Boolean=false,val canSpeak:Boolean=false,
    val members:List<Member> =emptyList(),val chat:List<Chat> =emptyList(),val error:String="",val errorCode:String="",val status:String="Ready",
    val videoAspect:Float=16f/9,val mode:String="local",val fileName:String="",val loaded:Boolean=false,val playing:Boolean=false,val playable:Boolean=false,
    val autoResume:Boolean=false,val playbackHeld:Boolean=false,val movieMuted:Boolean=false,val position:Double=0.0,val duration:Double=0.0,val drift:Double=0.0,val rtt:Double=0.0,val hybrid:Boolean=false,val roomLink:String="",val roomHasMovie:Boolean=false,
    val deafened:Boolean=false,val micMuted:Boolean=true,val voiceReady:Boolean=false,val noise:Boolean=true,val volume:Float=.8f,
    val pendingSeek:Double?=null,
    val youtubeId:String="",val audioTracks:List<TrackChoice> =emptyList(),val subtitles:List<TrackChoice> =emptyList())
data class TrackChoice(val group:Int,val index:Int,val label:String,val selected:Boolean)

@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
class PlayerModel(application:Application):AndroidViewModel(application) {
    val state=MutableStateFlow(UiState())
    val notices=MutableStateFlow<List<UiNotice>>(emptyList())
    private var noticeSequence=0L
    val actionGate=UiActionGate({showNotice(tr("action_cooldown"))})
    fun showNotice(message:String,code:String="",kind:String="info") {
        if(notices.value.firstOrNull()?.let {it.message==message&&it.code==code&&it.kind==kind}==true)return
        val notice=UiNotice(++noticeSequence,message,code,kind)
        notices.update {listOf(notice)+it.take(2)}
        viewModelScope.launch {delay(6000);dismissNotice(notice.id)}
    }
    fun dismissNotice(id:Long){notices.update {list->list.filterNot {it.id==id}}}
    private val http=OkHttpClient.Builder().readTimeout(0,TimeUnit.MILLISECONDS).build()
    private var socket:WebSocket?=null
    private var serverHost=""
    private var epoch=0
    private var clock=RoomClock()
    private var timeline=listOf<RoomTimeline>()
    private var seekDeadline=0.0
    private var seekRevision=-1L
    private var seekAcknowledged=false
    private var stream:JSONObject?=null
    private var roomYoutubeId=""
    private var selection=""
    private var prepare=-1
    private var manualPause=false
    private var source:Uri?=null
    private var identity:SourceIdentity?=null
    private var verification:Job?=null
    private var generation=0
    private var pendingMovie=false
    private var published=false
    private var sourceReady=false
    private var mediaFailed=false
    private var lastTarget:RoomTimeline?=null
    private var aligned=false
    private var prepareAt=0.0
    private var lastReady:Boolean?=null
    private var lastStatus=0.0
    private var foreground=true
    private var leaving=false
    private var serviceMicrophone:Boolean?=null
    private var retryDelay=1000L
    private var retries=0
    private var lastSave=0.0
    private var resumeTarget=0L
    val resumeOffer=MutableStateFlow(0L)
    private fun savePosition() {
        val key=identity?.fingerprint?:return
        val position=player.currentPosition
        if(position<10000||player.duration<30000||resumeOffer.value>0||resumeTarget>0)return
        val edit=prefs.edit()
        if(position>=player.duration-15000)edit.remove("resume."+key) else edit.putLong("resume."+key,position)
        edit.apply()
    }
    fun chooseResume(accept:Boolean) {
        if(accept)resumeTarget=resumeOffer.value else identity?.let {prefs.edit().remove("resume."+it.fingerprint).apply()}
        resumeOffer.value=0
    }
    private var pingJob:Job?=null
    private var joinJob:Job?=null
    private var lastYoutubeLoad=0.0
    private val prefs=application.getSharedPreferences("syncplayer",0)
    private val tickets=RoomTickets(application)
    private var directoryServer=""
    private var lastServer=""
    private var pendingChat:Pair<String,String>?=null
    val cues=MutableStateFlow<List<Cue>>(emptyList())
    val captionVersion=MutableStateFlow(0)
    val captionStyle=MutableStateFlow(CaptionStyle().let { defaults->
        defaults.copy(
            font=prefs.getString("caption.font",defaults.font)?:defaults.font,
            size=prefs.getFloat("caption.size",defaults.size),
            color=prefs.getInt("caption.color",defaults.color),
            outline=prefs.getFloat("caption.outline",defaults.outline),
            shadow=prefs.getFloat("caption.shadow",defaults.shadow),
            x=prefs.getFloat("caption.x",defaults.x),
            y=prefs.getFloat("caption.y",defaults.y),
            original=prefs.getBoolean("caption.original",defaults.original)
        )
    })
    private var externalCaptionKey=""
    private val legacyPattern=Regex("""[\u0600-\u06ff][؟!]\s+[A-Za-z]+\s+[\u0600-\u06ff]""")
    private val loadControl=MemoryLoadControl()
    val voice=RtcVoiceEngine(application,{ready,message->
        state.update {it.copy(voiceReady=ready,error=message.ifEmpty {it.error})}
        if(ready&&state.value.connected)startVoiceService(!state.value.micMuted)
        if(!ready&&!state.value.loaded&&message!="Reconnecting voice")stopMediaService()
    },{active->
        state.update {it.copy(micMuted=!active)}
        send(json("voice").put("active",active))
        if(active||state.value.voiceReady||state.value.loaded)startVoiceService(active)
        else stopMediaService()
    })
    val youtubeCommands=MutableSharedFlow<String>(extraBufferCapacity=32)
    private val youtube=YoutubeCoordinator()
    val player=ExoPlayer.Builder(application)
        .setRenderersFactory(NextRenderersFactory(application).setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON))
        .setLoadControl(loadControl)
        .setMediaSourceFactory(DefaultMediaSourceFactory(DefaultDataSource.Factory(application,DefaultHttpDataSource.Factory().setUserAgent("SyncPlayer/1.7").setConnectTimeoutMs(20000).setReadTimeoutMs(20000).setAllowCrossProtocolRedirects(true))))
        .build()
    init {
        Strings.init(application);state.update {it.copy(language=Strings.language)}
        player.volume=.8f
        player.addListener(object:Player.Listener {
            override fun onVideoSizeChanged(videoSize:VideoSize){if(videoSize.width>0&&videoSize.height>0)state.update {it.copy(videoAspect=videoSize.width*videoSize.pixelWidthHeightRatio/videoSize.height)}}
            override fun onCues(cueGroup:CueGroup){cues.value=cueGroup.cues}
            override fun onPlaybackStateChanged(playbackState:Int) {
                sourceReady=playbackState==Player.STATE_READY||playbackState==Player.STATE_ENDED
                if(sourceReady&&state.value.mode!="youtube") {
                    if(!state.value.loaded&&state.value.connected)startVoiceService(!state.value.micMuted)
                    state.update {it.copy(loaded=true,duration=(player.duration/1000.0).coerceAtLeast(0.0))};publish()
                }
            }
            override fun onPlayerError(error:PlaybackException) {
                sourceReady=false
                if(source?.scheme in listOf("https","http") && (error.errorCode in 2000..2002 || (error.cause as? HttpDataSource.InvalidResponseCodeException)?.responseCode?.let(::temporaryStatus)==true) && retries<3){
                    val current=generation
                    viewModelScope.launch {delay(1000L shl retries++);if(current==generation)player.prepare()}
                    return
                }
                mediaFailed=true
                state.update {it.copy(loaded=false,error="Could not play this source; check its link and format")}}
            override fun onTracksChanged(tracks:Tracks) {refreshTracks(tracks)}
        })
        viewModelScope.launch {
            while(isActive){tick();delay(20)}
        }
    }
    private fun send(message:JSONObject):Boolean {message.put("v",1);return socket?.send(message.toString())==true}
    private fun json(type:String)=JSONObject().put("type",type)
    val savedName:String get()=prefs.getString("name","")?:""
    fun saveName(value:String){prefs.edit().putString("name",value.take(40)).apply()}
    fun connect(address:String,name:String,code:String,create:Boolean,capacity:Int=8,public:Boolean=false) {
        val parsed=runCatching {java.net.URI(address)}.getOrNull()
        if(parsed?.scheme !in listOf("ws","wss")||parsed?.host.isNullOrEmpty()||parsed?.userInfo!=null){error("Invalid WS/WSS server address");return}
        if(!actionGate.allow("request:join"))return
        val resumeToken=tickets.get(address,code.trim().uppercase())
        saveName(name)
        leave()
        openSocket(address,name,code,create,capacity,public,resumeToken,false)
    }
    private fun openSocket(address:String,name:String,code:String,create:Boolean,capacity:Int,public:Boolean,resumeToken:String,restoring:Boolean) {
        val current=++epoch
        lastServer=address
        serverHost=java.net.URI(address).host
        state.update {it.copy(status="Connecting",error="",errorCode="",connecting=true,pendingRoom=code.trim().uppercase())}
        if(!restoring)joinDeadline(current,15)
        socket=http.newWebSocket(Request.Builder().url(address).build(),object:WebSocketListener(){
            override fun onOpen(webSocket:WebSocket,response:Response) {
                if(current!=epoch){webSocket.close(1000,"");return}
                val capabilities=JSONArray(listOf("permissions","chat","webrtc-voice-v1","youtube-iframe","http-stream-sync","hybrid-media-v1","pause-cache-v1","client-android","persistent-rooms-v1","chat-reply-v1"))
                webSocket.send(json("join").put("v",1).put("name",name.trim().take(40)).put("code",code.trim().uppercase()).put("create",create).put("capacity",capacity).put("public",public).put("resume",resumeToken).put("restore",restoring).put("capabilities",capabilities).toString())
            }
            override fun onMessage(webSocket:WebSocket,text:String) {
                val receivedAt=monotonic()
                if(text.toByteArray().size>8192)return
                viewModelScope.launch {if(current==epoch)runCatching {packet(JSONObject(text),receivedAt)}.onFailure {error("Invalid server message")}}
            }
            override fun onFailure(webSocket:WebSocket,t:Throwable,response:Response?) {viewModelScope.launch {if(current==epoch){lostConnection()}}}
            override fun onClosed(webSocket:WebSocket,code:Int,reason:String) {viewModelScope.launch {if(current==epoch){lostConnection()}}}
        })
    }
    private fun lostConnection() {
        val room=state.value.room
        val current=++epoch
        joinJob?.cancel();pingJob?.cancel();mute();voice.stop();player.pause()
        clock=RoomClock();timeline=emptyList();lastTarget=null;aligned=false;published=false;lastReady=null;selection=""
        state.update {it.copy(connected=false,connecting=room.isNotEmpty(),playing=false,pendingSeek=null,playable=false,joining=false,chatSending=false,status="Disconnected")}
        if(room.isEmpty()){error("Server connection failed; check your connection and address");return}
        joinJob=viewModelScope.launch {
            delay(retryDelay);retryDelay=(retryDelay*2).coerceAtMost(8000)
            if(current==epoch)openSocket(lastServer,savedName,room,false,8,false,tickets.get(lastServer,room),true)
        }
    }
    private fun joinDeadline(current:Int,seconds:Int) {
        joinJob?.cancel()
        joinJob=viewModelScope.launch {
            delay(seconds*1000L)
            if(current==epoch&&!state.value.connected) {
                val pending=state.value.joining
                leave()
                error(if(pending)"Your join request timed out" else "Server connection failed; check your connection and address")
                state.update {it.copy(errorCode=if(pending)"request_expired" else "")}
            }
        }
    }
    fun cancelJoin(){if(!state.value.connected)leave()}
    private fun packet(message:JSONObject,receivedAt:Double) {
        when(message.getString("type")) {
            "join_pending" -> {state.update {it.copy(connecting=false,joining=true,status=Strings.translate("Waiting for approval"))};joinDeadline(epoch,message.optInt("expiresIn",60).coerceIn(1,60)+5)}
            "joined" -> {
                retryDelay=1000;joinJob?.cancel()
                tickets.save(lastServer,message.getString("room"),message.getString("resume"))
                val caps=message.optJSONArray("capabilities")?:JSONArray()
                if((0 until caps.length()).none {caps.getString(it)=="hybrid-media-v1"}){error("Update the server to 1.7 or later");socket?.close(1000,"");return}
                state.update {it.copy(connected=true,connecting=false,joining=false,pendingRoom="",room=message.getString("room"),id=message.getString("id"),status="Connected")}
                pingJob?.cancel();pingJob=viewModelScope.launch {repeat(8){send(json("ping").put("t0",monotonic()));delay(120)};while(isActive){send(json("ping").put("t0",monotonic()));delay(2000)}}
            }
            "pong" -> clock.add(message.getDouble("t0"),receivedAt,message.getDouble("t1"),message.getDouble("t2"))
            "voice_config" -> if(message.optString("transport")=="livekit")voice.start(message) else error("Update the server to enable room voice")
            "voice_status" -> state.update {it.copy(voiceReady=false,error=message.optString("message","Room voice unavailable"))}
            "error" -> {if(!state.value.connected && state.value.room.isNotEmpty() && message.optString("code") in listOf("already_present","room_missing")){socket?.cancel();lostConnection();return};error(message.optString("message","Server error"));state.update {it.copy(errorCode=message.optString("code"))}}
            "chat","chat_history" -> {
                val items=if(message.getString("type")=="chat")JSONArray().put(message) else message.getJSONArray("messages")
                val added=(0 until items.length()).map {val p=items.getJSONObject(it);Chat(p.getString("id"),p.getString("name"),p.getString("text"),p.optJSONObject("reply"))}
                val ack=if(message.optString("clientId")==pendingChat?.first)pendingChat?.second else null
                if(ack!=null){pendingChat=null;state.update {it.copy(chatAck=ack,chatSending=false,reply=null)}}
                state.update {it.copy(chat=((if(message.optBoolean("append")||message.getString("type")=="chat")it.chat else emptyList())+added).distinctBy {it.id}.takeLast(100))}
            }
            "state" -> {
                val list=message.getJSONArray("members")
                val members=(0 until list.length()).map {val p=list.getJSONObject(it);Member(p.getString("id"),p.getString("name"),p.optBoolean("ready"),p.optBoolean("owner"),p.optBoolean("canControl"),p.optBoolean("canSpeak"),p.optBoolean("voiceActive"),p.optString("client","unknown"),p.optBoolean("temporaryManager"))}
                val own=members.find {it.id==state.value.id}
                timeline=message.getJSONArray("timeline").let {events->(0 until events.length()).map {val e=events.getJSONObject(it);RoomTimeline(e.getDouble("at"),e.getDouble("position"),e.getBoolean("playing"),e.getLong("revision"))}}
                val previousStream=stream
                stream=message.optJSONObject("stream");
                if(stream!=null && stream?.optString("id")==previousStream?.optString("id") && stream?.optString("url").isNullOrEmpty())stream?.put("url",previousStream?.optString("url").orEmpty())
                manualPause=message.optBoolean("manualPause")
                state.update {it.copy(autoResume=message.optBoolean("autoResume"),members=members,capacity=message.optInt("capacity",8),ownerReserved=message.optBoolean("ownerReserved"),joinRequests=message.optJSONArray("joinRequests")?.let {a->(0 until a.length()).map {i->a.getJSONObject(i).let {JoinRequest(it.getString("id"),it.getString("name"))}}}?:emptyList(),owner=message.optString("owner")==state.value.id,canControl=own?.canControl==true,canSpeak=own?.canSpeak==true,playable=message.getBoolean("playable"),hybrid=stream?.optBoolean("hybrid")==true,roomLink=stream?.optString("url").orEmpty(),roomHasMovie=stream!=null||message.optString("youtubeId").isNotEmpty())}
                if(own?.canSpeak!=true&&!voice.muted)mute()
                if(stream!=null) {
                    roomYoutubeId=""
                    if(state.value.mode=="youtube"){
                        youtubeCommand(json("pause"))
                        state.update {it.copy(mode="local",loaded=false,playing=false,youtubeId="",fileName="")}
                    }
                    val selected=stream!!.getString("id")
                    if(selection!=selected) {
                        if(selection.isNotEmpty())state.update {it.copy(pendingSeek=null)}
                        selection=selected;prepare=-1;published=false;lastTarget=null;aligned=false
                        player.pause()
                        publish()
                    }
                    val phase=message.optInt("prepare")
                    if(phase!=prepare){prepare=phase;aligned=false;lastTarget=null;prepareAt=monotonic();lastReady=null}
                }else {
                    selection="";prepare=-1;published=false
                    val video=message.optString("youtubeId")
                    if(video.isNotEmpty()&&roomYoutubeId!=video){generation++;verification?.cancel();pendingCaptionId=null;captionFile?.delete();captionFile=null;externalCaptionKey="";cues.value=emptyList();source=null;identity=null;sourceReady=false;player.stop();youtube.reset();state.update {it.copy(mode="youtube",loaded=false,youtubeId=video,fileName="YouTube",error="")};youtubeCommand(json("load").put("videoId",video))}
                    else if(video.isEmpty()&&state.value.mode=="youtube"){youtubeCommand(json("pause"));state.update {it.copy(mode="local",loaded=false,youtubeId="")}}
                    roomYoutubeId=video
                }
            }
        }
    }
    fun openFile(uri:Uri,personal:Boolean) {
        if(!personal&&!state.value.canControl){error("Playback control is required to change the movie");return}
        if(personal||actionGate.allow("request:media"))openSource(uri,personal)
    }
    private fun openSource(uri:Uri,personal:Boolean) {
        savePosition();resumeOffer.value=0;resumeTarget=0;retries=0;mediaFailed=false
        if(!personal&&!state.value.canControl){error("Playback control is required to change the movie");return}
        if(selection.isNotEmpty())send(json("status").put("ready",false).put("rtt",clock.rtt).put("streamId",selection).put("prepare",prepare))
        val current=++generation;verification?.cancel();pendingCaptionId=null;captionFile?.delete();captionFile=null;externalCaptionKey="";source=uri;identity=null;sourceReady=false;pendingMovie=!personal;published=false;aligned=false;lastTarget=null;prepareAt=monotonic()
        youtubeCommand(json("pause"));player.pause()
        state.update {it.copy(pendingSeek=null,mode=if(uri.scheme in listOf("http","https"))"http" else "local",loaded=false,playing=false,error="",fileName="Verifying movie",youtubeId="")}
        // A prior manual pause stops prefetch. A new source must first buffer
        // enough to become ready; tick cannot release that pause before READY.
        loadControl.manualPause=manualPause
        loadControl.preparing=true
        player.setMediaItem(MediaItem.Builder().setUri(uri).setMediaId(current.toString()).build());player.prepare()
        verification=viewModelScope.launch {
            val result=withContext(Dispatchers.IO){runCatching {MediaSource.identify(getApplication(),uri){isActive}}}
            if(generation!=current)return@launch
            result.onSuccess {identity=it;if(state.value.canControl&&!personal)resumeOffer.value=prefs.getLong("resume."+it.fingerprint,0);state.update {ui->ui.copy(fileName=it.name)};publish()}
                .onFailure {mediaFailed=true;error("Cannot verify source; choose a seekable file or valid direct link")}
        }
    }
    private fun publish() {
        val data=identity?:return
        if(!sourceReady||player.duration<=0||published)return
        val info=JSONObject().put("size",data.size).put("duration",player.duration/1000.0).put("fingerprint",data.fingerprint)
        if(pendingMovie){pendingMovie=false;if(!state.value.canControl)return;send(json("movie").put("identity",info).put("url",source?.takeIf {it.scheme in listOf("http","https")}?.toString().orEmpty()));return}
        if(selection.isEmpty())return
        val reference=stream?.optJSONObject("identity")
        if(reference==null&&source?.toString()!=stream?.optString("url"))return
        if(reference!=null&&reference.getDouble("duration").toLong()!=player.duration/1000){error(tr("movie_source_mismatch"));return}
        val format=player.videoFormat
        info.put("details",JSONObject().put("width",format?.width?.coerceAtLeast(0)?:0).put("height",format?.height?.coerceAtLeast(0)?:0)
            .put("fps",format?.frameRate?.coerceAtLeast(0f)?.toDouble()?:0.0).put("codec",format?.codecs?:format?.sampleMimeType?:"")
            .put("audioTracks",state.value.audioTracks.size).put("subtitleTracks",state.value.subtitles.size))
        info.put("source","http").put("streamId",selection)
        send(json("media").put("media",info));published=true;lastReady=null
    }
    fun direct(link:String,personal:Boolean) {
        if(!MediaSource.validHttp(link)){error("Invalid HTTP/HTTPS direct link");return}
        if(!personal&&!state.value.canControl)return
        if(personal)openSource(Uri.parse(link),true)
        else if(actionGate.allow("request:media"))openSource(Uri.parse(link),false)
    }
    fun openRoomLink() {
        val link=state.value.roomLink
        if(link.isNotEmpty())direct(link,true)
    }
    fun openYoutube(link:String) {
        if(!state.value.canControl)return
        val uri=Uri.parse(link)
        val id=when {Regex("[A-Za-z0-9_-]{11}").matches(link)->link;uri.host=="youtu.be"->uri.pathSegments.firstOrNull();uri.host in listOf("www.youtube.com","youtube.com","m.youtube.com")->uri.getQueryParameter("v")?:uri.pathSegments.lastOrNull();else->null}
        if(id==null||!Regex("[A-Za-z0-9_-]{11}").matches(id)){error("Invalid YouTube URL");return}
        if(!actionGate.allow("request:media"))return
        send(json("youtube").put("videoId",id))
    }
    fun control(action:String,position:Double=0.0,continuous:Boolean=false):Boolean {
        val current=state.value
        if(!current.connected||!current.canControl||!clock.ready||!actionGate.allow("request:"+if(action=="seek")"seek" else "transport",continuous))return false
        val requested=position.coerceIn(0.0,current.duration.coerceAtLeast(0.0))
        if(!send(json("control").put("id",UUID.randomUUID().toString()).put("action",action).put("position",requested)))return false
        if(action=="seek"&&current.loaded){
            seekRevision=timeline.lastOrNull()?.revision?:-1
            seekDeadline=monotonic()+15
            seekAcknowledged=false
            state.update {it.copy(pendingSeek=requested)}
        }
        return true
    }
    fun togglePlay():Boolean {
        val current=state.value
        if(!current.playbackHeld)return control(if(current.playing||current.autoResume)"pause" else "play")
        if(!foreground||!current.connected||!current.loaded)return false
        val roomPlaying=timeline.lastOrNull {it.at<=monotonic()+clock.offset}?.playing==true
        if(!roomPlaying&&current.canControl&&!control("play"))return false
        lastTarget=null
        youtube.realign()
        state.update {it.copy(playbackHeld=false)}
        return true
    }
    fun chat(text:String){
        val value=text.trim().take(500)
        if(value.isEmpty()||state.value.chatSending||!state.value.connected)return
        if(!actionGate.allow("request:chat"))return
        val identifier=if(pendingChat?.second==value)pendingChat!!.first else UUID.randomUUID().toString()
        pendingChat=identifier to value;state.update {it.copy(chatSending=true,chatAck="")}
        val packet=json("chat").put("id",identifier).put("text",value)
        state.value.reply?.let {packet.put("replyTo",it.id)};send(packet)
    }
    fun reply(message:Chat?){state.update {it.copy(reply=message)}}
    fun admit(id:String,accept:Boolean){if(actionGate.allow("request:admission"))send(json("admit").put("requestId",id).put("accept",accept))}
    fun setLanguage(value:String){Strings.set(value);state.update {it.copy(language=Strings.language)}}
    fun rejoin(){connect(prefs.getString("lastServer","")?:"",savedName,prefs.getString("lastRoom","")?:"",false)}
    fun directory(address:String,page:Int=0,userInitiated:Boolean=false) {
        directoryServer=address
        if(!MediaSource.validHttp(address.replaceFirst("wss:","https:").replaceFirst("ws:","http:")))return
        if(userInitiated&&!actionGate.allow("request:directory"))return
        fun query(packet:JSONObject){
            val query=http.newWebSocket(Request.Builder().url(address).build(),object:WebSocketListener(){
                override fun onOpen(ws:WebSocket,response:Response){ws.send(packet.put("v",1).toString())}
                override fun onMessage(ws:WebSocket,text:String){
                    if(directoryServer!=address){ws.close(1000,"");return}
                    runCatching {val result=JSONObject(text)
                        fun room(p:JSONObject)=RoomSummary(p.getString("room"),p.optString("creator"),p.optInt("count"),p.optInt("capacity",8),p.optBoolean("full"),p.optBoolean("ownerReserved"),p.optBoolean("founder"),p.optBoolean("public"))
                        when(result.optString("type")) {
                            "rooms"->{val list=result.getJSONArray("rooms");state.update {it.copy(directoryMore=result.optBoolean("more"),directoryPage=page,publicRooms=((if(page==0)emptyList() else it.publicRooms)+(0 until list.length()).map {i->room(list.getJSONObject(i))}).distinctBy {it.code})}}
                            "room_info"->state.update {it.copy(recent=if(result.optBoolean("available"))room(result) else null)}
                        }
                    };ws.close(1000,"")
                }
                override fun onFailure(ws:WebSocket,t:Throwable,response:Response?){}
            })
            viewModelScope.launch {delay(8000);query.cancel()}
        }
        query(json("rooms").put("page",page))
        val code=prefs.getString("lastRoom","")?:""
        if(code.isNotEmpty()&&prefs.getString("lastServer","")==address)query(json("room_info").put("code",code).put("resume",tickets.get(address,code)))
    }
    fun permissions(member:Member,control:Boolean=member.canControl,speak:Boolean=member.canSpeak){if(actionGate.allow("request:permissions"))send(json("permissions").put("member",member.id).put("control",control).put("speak",speak))}
    fun resync(){aligned=false;lastTarget=null;lastReady=null;prepareAt=monotonic()}
    fun toggleMovieMute(){val muted=!state.value.movieMuted;player.volume=if(muted)0f else state.value.volume;state.update {it.copy(movieMuted=muted)}}
    fun setVolume(value:Float){player.volume=value;state.update {it.copy(volume=value,movieMuted=false)};if(state.value.mode=="youtube")youtubeCommand(json("volume").put("value",(value*100).toInt()))}
    fun toggleDeafen(){voice.setDeafened(!voice.deafened);state.update {it.copy(deafened=voice.deafened)}}
    fun toggleMic() {
        if(!voice.muted){mute();return}
        if(state.value.canSpeak&&state.value.voiceReady) {
            if(!actionGate.allow("request:voice"))return
            VoiceService.stopVoice={viewModelScope.launch {mute()}}
            startVoiceService(true)
            if(!voice.unmute())stopMediaService()
        }
    }
    private fun startVoiceService(microphone:Boolean) {
        val app=getApplication<Application>()
        if(leaving||state.value.room.isEmpty()||serviceMicrophone==microphone)return
        val intent=Intent(app,VoiceService::class.java).putExtra("microphone",microphone)
        runCatching {
            if(foreground)app.startService(intent) else app.startForegroundService(intent)
            serviceMicrophone=microphone
        }.onFailure {state.update {it.copy(error="Open Sync Player to keep room voice connected")}}
    }
    fun mute(){voice.mute();send(json("voice").put("active",false));state.update {it.copy(micMuted=true)};if(state.value.voiceReady||state.value.loaded)startVoiceService(false) else stopMediaService()}
    private fun stopMediaService(){
        if(serviceMicrophone==null)return
        serviceMicrophone=null
        getApplication<Application>().stopService(Intent(getApplication(),VoiceService::class.java))
    }
    fun setForeground(value:Boolean) {
        foreground=value
        if(value)return
        val current=state.value
        player.pause()
        if(current.mode=="youtube")youtubeCommand(json("pause"))
        savePosition()
        if(!current.connected)return
        state.update {it.copy(playbackHeld=true,playing=false)}
        if(current.canControl&&current.members.singleOrNull()?.id==current.id&&
            (current.autoResume||timeline.lastOrNull()?.playing==true)) {
            send(json("control").put("id",UUID.randomUUID().toString()).put("action","pause").put("position",current.position))
        }
    }
    fun error(value:String){
        if(value.isNotEmpty()&&!state.value.connected){joinJob?.cancel();socket?.close(1000,"")}
        state.update {it.copy(error=value,errorCode="",joining=if(value.isEmpty())it.joining else false,connecting=if(value.isEmpty())it.connecting else false,pendingRoom=if(value.isEmpty())it.pendingRoom else "",chatSending=false)}
    }
    private fun refreshTracks(tracks:Tracks) {
        fun choices(type:Int)=tracks.groups.flatMapIndexed { groupIndex,group->
            if(group.type!=type)emptyList() else (0 until group.length).filter {group.isTrackSupported(it)}.map {index->
                val format=group.getTrackFormat(index)
                TrackChoice(groupIndex,index,listOfNotNull(format.label?:format.language,format.codecs?:format.sampleMimeType).joinToString(" · ").ifEmpty {"Track ${index+1}"},group.isTrackSelected(index))
            }
        }
        // An embedded default track can outrank the freshly imported sidecar.
        // Override only once so subsequent manual choices (including Off) stick.
        pendingCaptionId?.let { id ->
            for(group in tracks.groups) {
                if(group.type!=C.TRACK_TYPE_TEXT)continue
                val index=(0 until group.length).firstOrNull {
                    val format=group.getTrackFormat(it)
                    group.isTrackSupported(it)&&(format.id==id||format.label==id)
                }?:continue
                pendingCaptionId=null
                if(!group.isTrackSelected(index)) {
                    player.trackSelectionParameters=player.trackSelectionParameters.buildUpon()
                        .setOverrideForType(TrackSelectionOverride(group.mediaTrackGroup,index)).build()
                }
                break
            }
        }
        state.update {it.copy(audioTracks=choices(C.TRACK_TYPE_AUDIO),subtitles=choices(C.TRACK_TYPE_TEXT))}
    }
    fun selectTrack(choice:TrackChoice?,type:Int) {
        val builder=player.trackSelectionParameters.buildUpon().clearOverridesOfType(type).setTrackTypeDisabled(type,choice==null&&type==C.TRACK_TYPE_TEXT)
        if(choice!=null)builder.addOverride(TrackSelectionOverride(player.currentTracks.groups[choice.group].mediaTrackGroup,choice.index))
        player.trackSelectionParameters=builder.build()
    }
    private fun captionKey():String {
        val selected=state.value.subtitles.firstOrNull {it.selected}
        return if(externalCaptionKey.isNotEmpty())externalCaptionKey else (identity?.fingerprint?:"")+":"+(selected?.group?:-1)+":"+(selected?.index?:-1)
    }
    fun captionOrder(text:String="")=prefs.getString("caption.order."+captionKey(),null) ?: if(legacyPattern.containsMatchIn(text)) "legacy" else "standard"
    fun setCaptionOrder(value:String){prefs.edit().putString("caption.order."+captionKey(),value).apply();captionVersion.value++}
    fun setCaptionStyle(requested:CaptionStyle) {
        val value=if(requested.original && captionStyle.value.original && requested!=captionStyle.value)requested.copy(original=false) else requested
        captionStyle.value=value
        prefs.edit().putString("caption.font",value.font).putFloat("caption.size",value.size).putInt("caption.color",value.color).putFloat("caption.outline",value.outline).putFloat("caption.shadow",value.shadow).putFloat("caption.x",value.x).putFloat("caption.y",value.y).putBoolean("caption.original",value.original).apply()
    }
    private var pendingCaptionId:String?=null
    private var captionRequest=0
    private var captionFile:java.io.File?=null
    fun subtitle(uri:Uri) {
        val current=generation
        val request=++captionRequest
        viewModelScope.launch {
            var temp:java.io.File?=null
            try {
                val (key,mime,legacy)=withContext(Dispatchers.IO){
                    val app=getApplication<Application>()
                    val bytes=app.contentResolver.openInputStream(uri)!!.use(SubtitleText::read)
                    val digest=java.security.MessageDigest.getInstance("SHA-256").digest(bytes)
                    val text=SubtitleText.decode(bytes)
                    val sample=text.take(262144).trimStart()
                    val mime=when {
                        sample.startsWith("WEBVTT")->MimeTypes.TEXT_VTT
                        sample.contains("[Script Info]",true)->MimeTypes.TEXT_SSA
                        sample.contains("<tt ") -> MimeTypes.APPLICATION_TTML
                        else->MimeTypes.APPLICATION_SUBRIP
                    }
                    temp=java.io.File.createTempFile("caption-", ".txt", app.cacheDir)
                    temp!!.writeText(text,Charsets.UTF_8)
                    Triple(digest.joinToString(""){"%02x".format(it)},mime,legacyPattern.containsMatchIn(sample))
                }
                if(current!=generation||request!=captionRequest||player.currentMediaItem==null)return@launch
                externalCaptionKey=key
                if(!prefs.contains("caption.order."+key))setCaptionOrder(if(legacy)"legacy" else "standard")
                attachSubtitle(Uri.fromFile(temp!!),mime)
                captionFile?.delete()
                captionFile=temp
                temp=null
            } catch(e:CancellationException) {
                throw e
            } catch(_:Exception) {
                if(current==generation&&request==captionRequest)error("Could not read subtitle")
            } finally { temp?.delete() }
        }
    }
    private fun attachSubtitle(uri:Uri,mime:String) {
        val item=player.currentMediaItem?:return
        player.trackSelectionParameters=player.trackSelectionParameters.buildUpon().clearOverridesOfType(C.TRACK_TYPE_TEXT).setTrackTypeDisabled(C.TRACK_TYPE_TEXT,false).build()
        val id="external-"+captionRequest
        pendingCaptionId=id
        val config=MediaItem.SubtitleConfiguration.Builder(uri).setId(id).setLabel(id).setMimeType(mime).setSelectionFlags(C.SELECTION_FLAG_DEFAULT).build()
        val position=player.currentPosition
        loadControl.preparing=true
        aligned=false;lastTarget=null;prepareAt=monotonic();lastReady=null
        player.setMediaItem(item.buildUpon().setSubtitleConfigurations(listOf(config)).build(),position);player.prepare()
    }
    fun youtubeReady(){youtubeCommand(json("load").put("videoId",state.value.youtubeId))}
    private fun youtubeCommand(command:JSONObject){youtube.command(command,monotonic())?.let {youtubeCommands.tryEmit(it.toString())}}
    fun youtubeEvent(value:String) {
        if(value.length>16384||state.value.mode!="youtube")return
        val event=runCatching {JSONObject(value)}.getOrNull()?:return
        if(event.optString("videoId",state.value.youtubeId)!=state.value.youtubeId)return
        when(event.optString("kind")) {
            "error"->state.update {it.copy(error="YouTube did not allow this video to play",loaded=false)}
            "position"->{
                if(!youtube.sample(event,monotonic()))return
                val duration=event.optDouble("duration",0.0)
                if(duration>0&&!state.value.loaded){state.update {it.copy(loaded=true,duration=duration)};send(json("media").put("media",json("unused").removeType().put("source","youtube").put("videoId",state.value.youtubeId).put("duration",duration)))}
                val intents=event.optJSONArray("intents")?:JSONArray()
                for(i in 0 until minOf(3,intents.length()))if(foreground&&!state.value.playbackHeld&&state.value.canControl&&state.value.playable){val intent=intents.getJSONObject(i);youtube.provisional(timeline.lastOrNull()?.revision?:-1,monotonic());control(intent.getString("action"),intent.optDouble("position",0.0))}
            }
        }
    }
    private fun tick() {
        if(!state.value.connected)return
        val now=monotonic();val s=state.value;val serverNow=now+clock.offset
        val target=timeline.lastOrNull {it.at<=serverNow}
        val held=!foreground||s.playbackHeld
        var ready=false
        if(s.mode=="youtube") {
            if(!s.loaded&&s.youtubeId.isNotEmpty()&&now-lastYoutubeLoad>1){lastYoutubeLoad=now;youtubeReady()}
            if(held)youtubeCommand(json("pause"))
            else if(target!=null&&s.loaded&&clock.ready)youtube.decisions(target,serverNow,s.duration,s.playable,now).forEach {youtubeCommand(it)}
            state.update {it.copy(position=youtube.actual(now),playing=!held&&target?.playing==true&&s.playable,rtt=clock.rtt*1000,drift=if(held||target==null)0.0 else (target.positionAt(serverNow,s.duration)-youtube.actual(now))*1000)}
            ready=s.loaded&&clock.ready
        }else if(target!=null&&sourceReady&&identity!=null&&clock.ready&&published) {
            val position=target.positionAt(serverNow,s.duration)
            val previous=lastTarget
            if(!held&&(previous==null||previous.revision!=target.revision)) {
                val jump=previous==null||(previous.playing==target.playing&&abs(target.position-previous.positionAt(target.at,s.duration))>.005)
                if(jump&&abs(position-player.currentPosition/1000.0)>.1)player.seekTo((position*1000).toLong())
                lastTarget=target
            }
            if(!aligned&&now-prepareAt>.25&&player.playbackState==Player.STATE_READY&&abs(position-player.currentPosition/1000.0)<.35)aligned=true
            loadControl.manualPause=manualPause;loadControl.preparing=!aligned
            val buffer=player.bufferedPosition-player.currentPosition
            ready=aligned&&published&&(s.mode=="local"||manualPause||target.playing&&s.playable||buffer>=2900||player.bufferedPercentage==100)
            val playing=!held&&target.playing&&s.playable
            if(player.playWhenReady!=playing)player.playWhenReady=playing
            state.update {it.copy(position=player.currentPosition/1000.0,playing=playing,rtt=clock.rtt*1000,drift=(position-player.currentPosition/1000.0)*1000)}
        }
        if(s.pendingSeek!=null) {
            val actual=state.value.position
            seekAcknowledged=seekAcknowledged||timeline.any {it.revision>seekRevision&&abs(it.position-s.pendingSeek)<=.45}
            val settled=target!=null&&target.revision>seekRevision&&sourceReady&&
                abs(actual-target.positionAt(serverNow,s.duration))<=.45&&(seekAcknowledged||abs(actual-s.pendingSeek)<=.45)
            if(settled||now>=seekDeadline&&!seekAcknowledged||!s.loaded||mediaFailed)state.update {it.copy(pendingSeek=null)}
        }
        if(!held&&resumeTarget>0&&ready&&s.playable&&control("seek",resumeTarget/1000.0,true))resumeTarget=0
        if(now-lastSave>=5){lastSave=now;savePosition()}
        if(ready!=lastReady||now-lastStatus>1) {
            val status=json("status").put("ready",ready).put("rtt",clock.rtt)
            if(selection.isNotEmpty())status.put("streamId",selection).put("prepare",prepare).put("failed",mediaFailed)
            send(status);lastReady=ready;lastStatus=now
        }
    }
    fun leave() {
        leaving=true;savePosition();resumeOffer.value=0;resumeTarget=0
        epoch++;generation++;verification?.cancel();pendingCaptionId=null;captionFile?.delete();captionFile=null;pingJob?.cancel();joinJob?.cancel();socket?.cancel();socket=null;voice.stop();player.pause();VoiceService.stopVoice=null
        stopMediaService()
        timeline=emptyList();stream=null;selection="";roomYoutubeId="";source=null;identity=null;clock=RoomClock();lastReady=null;published=false;sourceReady=false
        val previous=state.value
        leaving=false
        state.value=UiState(language=Strings.language,deafened=voice.deafened,publicRooms=previous.publicRooms,recent=previous.recent,directoryMore=previous.directoryMore,directoryPage=previous.directoryPage)
    }
    override fun onCleared(){leave();voice.close();player.release();http.dispatcher.executorService.shutdown();super.onCleared()}
}
private fun JSONObject.removeType():JSONObject {remove("type");return this}
