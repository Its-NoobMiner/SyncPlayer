package ir.sculkmc.syncplayer

import android.app.Activity
import android.os.SystemClock
import androidx.activity.compose.LocalActivity
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.*
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.*
import androidx.compose.ui.input.pointer.*
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.*
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.*
import androidx.lifecycle.*
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.media3.common.C
import kotlinx.coroutines.*
import kotlin.math.*

private fun playerClock(value:Double):String {
    val t=value.coerceAtLeast(0.0).toLong()
    return if(t>=3600)"%d:%02d:%02d".format(t/3600,t/60%60,t%60) else "%d:%02d".format(t/60,t%60)
}

private data class SurfaceActions(val tap:()->Unit,val double:(Float,Float)->Unit,val hold:(Offset)->Unit,
    val start:(String)->Unit,val drag:(String,Float,Float)->Unit,val zoom:(Float)->Unit,val end:()->Unit)
private class GestureMemory {var pinchBase=1f}

/** One recognizer owns the sequence, so a drag/pinch can never become a tap. */
@Composable private fun GestureSurface(full:Boolean,actions:SurfaceActions) {
    val latest by rememberUpdatedState(actions)
    val scope=rememberCoroutineScope()
    Box(Modifier.fillMaxSize().testTag("playerSurface").pointerInput(full) {
        var tapJob:Job?=null;var lastTap=0L;var lastPosition=Offset.Zero;var tapApplied=false
        try {
            awaitEachGesture {
                val down=awaitFirstDown();val begin=down.position
                val started=SystemClock.uptimeMillis();var moved=false;var pinched=false;var held=false;var zone="";var dy=0f;var scale=1f
                var event:PointerEvent
                do {
                    val remaining=viewConfiguration.longPressTimeoutMillis-(SystemClock.uptimeMillis()-started)
                    val next=if(!moved&&!pinched&&!held)withTimeoutOrNull(remaining.coerceAtLeast(1)) {awaitPointerEvent()} else awaitPointerEvent()
                    if(next==null){
                        tapJob?.cancel();lastTap=0;held=true;latest.hold(begin)
                        event=awaitPointerEvent()
                    }else event=next
                    if(held){event.changes.forEach {it.consume()};continue}
                    if(event.changes.count {it.pressed}>1) {
                        if(full&&!pinched)latest.start("zoom")
                        moved=true;pinched=true;tapJob?.cancel();lastTap=0
                        scale*=event.calculateZoom()
                        if(full)latest.zoom(scale)
                        event.changes.forEach {it.consume()}
                    } else if(!pinched) {
                        val change=event.changes.firstOrNull {it.id==down.id}
                        if(change!=null) {
                            val delta=change.position-begin
                            if(delta.getDistance()>viewConfiguration.touchSlop) {
                                if(!moved){tapJob?.cancel();lastTap=0}
                                moved=true
                                if(full&&zone.isEmpty()&&abs(delta.y)>abs(delta.x)*1.2f) {
                                    zone=VideoGeometry.dragZone(begin.x,size.width.toFloat())
                                    if(zone.isNotEmpty())latest.start(zone)
                                }
                            }
                            if(zone.isNotEmpty()) {dy=delta.y;latest.drag(zone,dy,size.height.toFloat());change.consume()}
                        }
                    }
                }while(event.changes.any {it.pressed})
                latest.end()
                if(!moved&&!pinched&&!held) {
                    val now=SystemClock.uptimeMillis()
                    if(event.changes.any {it.uptimeMillis-down.uptimeMillis>=viewConfiguration.longPressTimeoutMillis}) {tapJob?.cancel();lastTap=0;latest.hold(begin)}
                    else if(lastTap>0&&now-lastTap<=viewConfiguration.doubleTapTimeoutMillis&&(begin-lastPosition).getDistance()<48.dp.toPx()) {
                        tapJob?.cancel();lastTap=0
                        if(tapApplied)latest.tap()
                        tapApplied=false
                        latest.double(begin.x,size.width.toFloat())
                    } else {
                        lastTap=now;lastPosition=begin;tapJob?.cancel();tapApplied=false
                        tapJob=scope.launch {
                            delay(minOf(110L,viewConfiguration.doubleTapTimeoutMillis))
                            latest.tap();tapApplied=true
                        }
                    }
                }
            }
        } finally {tapJob?.cancel()}
    })
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable fun MobilePlayer(model:PlayerModel,full:Boolean,onFull:(Boolean)->Unit,onCaptions:()->Unit,onSubtitle:()->Unit,
    onMediaMenu:(Offset)->Unit,headerActions:@Composable ()->Unit,modifier:Modifier=Modifier,
    captionDraft:CaptionStyle?=null,onCaptionDrag:(Float,Float)->Unit={_,_->},onCaptionEditDone:(Boolean)->Unit={}) {
    val state by model.state.collectAsState()
    val activity=LocalActivity.current?:return
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    var windowSession by remember {mutableStateOf<PlayerWindowSession?>(null)}
    var controls by remember {mutableStateOf(true)};var menu by remember {mutableStateOf(false)}
    var interactionTick by remember {mutableIntStateOf(0)}
    var interacting by remember {mutableStateOf(false)}
    var obstruction by remember {mutableFloatStateOf(120f)}
    var zoom by rememberSaveable(state.fileName){mutableFloatStateOf(1f)}
    var filled by rememberSaveable(state.fileName){mutableStateOf(false)}
    var hud by remember {mutableStateOf("")};var hudValue by remember {mutableFloatStateOf(0f)}
    var hudVisible by remember {mutableStateOf(false)}
    var hudTick by remember {mutableIntStateOf(0)}
    var dragStart by remember {mutableFloatStateOf(0f)}
    val gestureMemory=remember {GestureMemory()}
    DisposableEffect(full,lifecycle) {
        val session=if(full)PlayerWindowSession(activity).also {it.enter()} else null
        windowSession=session
        val observer=LifecycleEventObserver {_,event->when(event){Lifecycle.Event.ON_STOP->session?.pauseBrightness();Lifecycle.Event.ON_START->session?.resumeBrightness();else->Unit}}
        lifecycle.addObserver(observer)
        onDispose {lifecycle.removeObserver(observer);session?.close();windowSession=null}
    }
    LaunchedEffect(full){if(!full){zoom=1f;filled=false;hudVisible=false};controls=true}
    LaunchedEffect(controls,state.playing,menu,interacting,full,interactionTick) {
        if(full&&controls&&state.playing&&!menu&&!interacting){delay(3000);controls=false}
    }
    LaunchedEffect(hudTick,interacting){if(hudVisible&&!interacting){delay(850);hudVisible=false}}
    fun feedback(kind:String,value:Float){hud=kind;hudValue=value;hudVisible=true;hudTick++}
    BoxWithConstraints(modifier.testTag("mobilePlayer").pointerInput(Unit) {
        // Observe interaction before children consume it, without stealing input.
        awaitEachGesture {
            awaitFirstDown(requireUnconsumed=false,pass=PointerEventPass.Initial)
            interactionTick++
            do {val event=awaitPointerEvent(PointerEventPass.Initial)}while(event.changes.any {it.pressed})
        }
    }) {
        val aspect=state.videoAspect
        val videoHeight=if(full)maxHeight else minOf(maxWidth/aspect,maxHeight*.45f,(maxHeight-104.dp).coerceAtLeast(1.dp)).coerceAtLeast(1.dp)
        val density=LocalDensity.current
        val widthPx=with(density){maxWidth.toPx()};val heightPx=with(density){videoHeight.toPx()}
        val effectiveZoom=if(filled)VideoGeometry.fillZoom(widthPx,heightPx,aspect) else zoom
        Column(Modifier.fillMaxWidth()) {
            Box(Modifier.fillMaxWidth().height(videoHeight).clip(RoundedCornerShape(0.dp)).background(Color.Black).testTag("videoViewport"),contentAlignment=Alignment.Center) {
                if(state.loaded)NativeVideo(model,if(full&&controls&&captionDraft==null)obstruction else 0f,effectiveZoom,aspect,captionDraft,onCaptionDrag)
                else Text(Strings.translate(state.fileName).ifEmpty {tr("choose_a_local_file_or_video_link_fr_3101b0")},Modifier.padding(horizontal=12.dp),fontSize=12.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
                if(captionDraft==null)GestureSurface(full,SurfaceActions(
                    tap={controls=!controls},
                    double={x,width->
                        if(state.canControl&&state.loaded) {
                            val action=when {x<width/3->"back";x>width*2/3->"forward";else->"transport"}
                            when(action) {
                                "back"->{if(model.control("seek",(state.position-10).coerceAtLeast(0.0)))feedback("back",10f)}
                                "forward"->{if(model.control("seek",(state.position+10).coerceAtMost(state.duration)))feedback("forward",10f)}
                                else->model.togglePlay()
                            }
                        }
                    },hold=onMediaMenu,
                    start={kind->
                        interacting=true
                        if(kind=="zoom")gestureMemory.pinchBase=effectiveZoom
                        else dragStart=if(kind=="volume")if(state.movieMuted)0f else state.volume else windowSession?.brightness?:.5f
                    },
                    drag={kind,dy,height->
                        val value=VideoGeometry.adjust(dragStart,dy,height)
                        if(kind=="volume")model.setVolume(value) else windowSession?.setBrightness(value)
                        feedback(kind,value)
                    },zoom={factor->if(factor.isFinite()&&factor>0){zoom=VideoGeometry.pinchZoom(gestureMemory.pinchBase,factor);filled=false;interacting=true;feedback("zoom",zoom)}},
                    end={interacting=false}
                ))
                PlayerFeedback(hud,hudValue,hudTick,hudVisible)
                if(full&&captionDraft!=null) {
                    Box(Modifier.align(Alignment.TopCenter).windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top+WindowInsetsSides.Horizontal))) {
                        CaptionPositionControls(onCaptionEditDone)
                    }
                } else if(full) {
                    androidx.compose.animation.AnimatedVisibility(controls,Modifier.align(Alignment.TopCenter).testTag("fullscreenTopBar"),enter=fadeIn(tween(160)),exit=fadeOut(tween(160))) {
                        Row(Modifier.fillMaxWidth().background(Brush.verticalGradient(listOf(Color(0xA6000000),Color.Transparent))).windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top+WindowInsetsSides.Horizontal)).padding(horizontal=8.dp,vertical=4.dp),verticalAlignment=Alignment.CenterVertically) {
                            Row(verticalAlignment=Alignment.CenterVertically){headerActions()}
                            Spacer(Modifier.weight(1f))
                            IconButton(onClick=guardedClick("player-orientation"){windowSession?.rotate()}){Icon(Icons.Default.ScreenRotation,tr("player_rotate"))}
                            IconButton(onClick=guardedClick("player-fit"){if(effectiveZoom>1.01f){zoom=1f;filled=false}else filled=true;feedback("zoom",if(effectiveZoom>1.01f)1f else VideoGeometry.fillZoom(widthPx,heightPx,aspect))}){Icon(if(effectiveZoom>1.01f)Icons.Default.FitScreen else Icons.Default.AspectRatio,tr(if(effectiveZoom>1.01f)"player_fit" else "player_fill"))}
                        }
                    }
                    androidx.compose.animation.AnimatedVisibility(controls,Modifier.align(Alignment.BottomCenter).testTag("fullscreenBottomBar"),enter=fadeIn(tween(160)),exit=fadeOut(tween(160))) {
                        Box(Modifier.fillMaxWidth().onSizeChanged {obstruction=it.height/density.density}.background(Brush.verticalGradient(listOf(Color.Transparent,Color(0xE6101520)))).windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom+WindowInsetsSides.Horizontal)).padding(bottom=16.dp,top=12.dp)) {
                            // Disposal closes popups too. A close notification must
                            // never show the dock that has just finished fading out.
                            MobilePlaybackControls(model,{onFull(false)},onCaptions,onSubtitle,{open->menu=open;if(open)controls=true},{interacting=it},true)
                        }
                    }
                }
            }
            if(!full)Box(Modifier.fillMaxWidth().height(104.dp).background(Color(0xFF101722))) {
                if(captionDraft!=null)CaptionPositionControls(onCaptionEditDone)
                else MobilePlaybackControls(model,{onFull(true)},onCaptions,onSubtitle,{menu=it},{interacting=it})
            }
        }
    }
}

@Composable private fun CaptionPositionControls(finish:(Boolean)->Unit) {
    Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface).padding(8.dp),
        horizontalAlignment=Alignment.CenterHorizontally) {
        Text(tr("subtitle_drag_hint"),style=MaterialTheme.typography.bodySmall)
        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            TextButton(onClick={finish(false)}){Text(tr("cancel_19766e"))}
            Button(onClick={finish(true)}){Text(tr("save_changes_dd0ae7"))}
        }
    }
}

@Composable internal fun PlayerFeedback(kind:String,value:Float,tick:Int,visible:Boolean) {
    val seek=kind=="back"||kind=="forward"
    val icon=when(kind){"brightness"->Icons.Default.Brightness6;"volume"->Icons.Default.VolumeUp;"zoom"->Icons.Default.AspectRatio;"back"->Icons.Default.Replay10;"forward"->Icons.Default.Forward10;else->null}
    if(icon==null)return
    var pulse by remember {mutableStateOf(false)}
    LaunchedEffect(tick){pulse=false;delay(16);pulse=true}
    val wave by animateFloatAsState(if(pulse)1f else 0f,tween(420),label="gesture-wave")
    Box(Modifier.fillMaxSize(),contentAlignment=if(kind=="back")AbsoluteAlignment.CenterLeft else if(kind=="forward")AbsoluteAlignment.CenterRight else Alignment.Center) {
        androidx.compose.animation.AnimatedVisibility(visible,enter=fadeIn(tween(120))+scaleIn(initialScale=.92f),exit=fadeOut(tween(220))+scaleOut(targetScale=.94f)) {
            Box(if(seek)Modifier.padding(horizontal=24.dp) else Modifier) {
                if(seek)Canvas(Modifier.matchParentSize()){drawCircle(Color(0xFFB2A1FF).copy(alpha=(1-wave)*.22f),radius=size.maxDimension*(.4f+wave*.35f))}
                // This HUD must never own touch input: the next pinch can start
                // directly over it before its fade-out finishes.
                val shape=RoundedCornerShape(22.dp)
                val size=Modifier.widthIn(min=100.dp,max=170.dp)
                Box(size.clip(shape).background(Color(0xDC182132)).border(1.dp,Color(0x557F8BAA),shape).testTag("gestureFeedback"),
                    contentAlignment=Alignment.Center) {
                    Column(Modifier.padding(18.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(8.dp)) {
                        Icon(icon,null,Modifier.size(30.dp).testTag("gestureFeedbackIcon"),tint=Color(0xFFD6CAFF))
                        if(seek)Text(tr("player_seek_seconds",value.toInt()),color=Color.White)
                        else {
                            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                                Column(horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(8.dp)) {
                                    Text(if(kind=="zoom")"%.2f×".format(value) else "${(value*100).roundToInt()}%",color=Color.White)
                                    LinearProgressIndicator(progress={if(kind=="zoom")((value-1)/2).coerceIn(0f,1f) else value},modifier=Modifier.width(110.dp).height(4.dp),color=Color(0xFFB2A1FF),trackColor=Color(0xFF354057))
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable private fun MobilePlaybackControls(model:PlayerModel,toggleFull:()->Unit,onCaptions:()->Unit,onSubtitle:()->Unit,onMenu:(Boolean)->Unit,onDrag:(Boolean)->Unit,fullScreen:Boolean=false) {
    val s by model.state.collectAsState();var seeking by remember {mutableStateOf(false)};var progress by remember {mutableFloatStateOf(0f)}
    var tracks by remember {mutableStateOf("")};var volume by remember {mutableStateOf(false)}
    LaunchedEffect(tracks,volume){onMenu(tracks.isNotEmpty()||volume)}
    DisposableEffect(Unit){onDispose {onMenu(false);onDrag(false)}}
    val allowed=s.loaded&&s.canControl
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
        BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal=8.dp).testTag("playbackControls")) {
            val compact=maxWidth<344.dp
            Column {
                Row(Modifier.height(48.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)) {
                    val timelinePosition=if(seeking)progress else (s.pendingSeek?:s.position).toFloat()
                    Text(playerClock(timelinePosition.toDouble()),style=MaterialTheme.typography.labelSmall,maxLines=1)
                    PlayerSlider(timelinePosition,{seeking=true;onDrag(true);progress=it},Modifier.weight(1f).testTag("movieTimeline"),valueRange=0f..s.duration.coerceAtLeast(1.0).toFloat(),enabled=allowed,onFinished={model.control("seek",progress.toDouble(),continuous=true);seeking=false;onDrag(false)})
                    Text(playerClock(s.duration),style=MaterialTheme.typography.labelSmall,maxLines=1)
                }
                Row(Modifier.fillMaxWidth().height(48.dp).testTag("transportRow"),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.SpaceEvenly) {
                    Box {
                        PlayerAction("subtitles",tr("subtitle_tracks_fff273"),s.loaded){tracks=if(compact)"all" else "subtitles"}
                        TrackMenu(tracks=="subtitles"||tracks=="all",{tracks=""}) {
                            if(compact)DropdownMenuItem(text={Text(tr("audio_tracks_59d03b"))},onClick=guardedClick("player-audio-menu"){tracks="audio"})
                            SubtitleTrackItems(model,{tracks=""},onCaptions,onSubtitle)
                        }
                        if(compact)AudioTracks(model,tracks=="audio"){tracks=""}
                    }
                    if(!compact)Box {
                        PlayerAction("audio",tr("audio_tracks_59d03b"),s.loaded){tracks="audio"}
                        AudioTracks(model,tracks=="audio"){tracks=""}
                    }
                    PlayerAction("back",tr("back_10_seconds_b07313"),allowed){model.control("seek",(s.position-10).coerceAtLeast(0.0))}
                    val playEnabled=s.loaded&&(s.canControl||s.playbackHeld)
                    PlayerAction(if(!s.playbackHeld&&(s.playing||s.autoResume))"pause" else "play",tr("play_pause_d42bcb"),playEnabled,true){model.togglePlay()}
                    PlayerAction("forward",tr("forward_10_seconds_26551d"),allowed){model.control("seek",(s.position+10).coerceAtMost(s.duration))}
                    Box {
                        PlayerAction("volume",tr("player_volume"),slashed=s.movieMuted||s.volume==0f){volume=!volume}
                        DropdownMenu(volume,{volume=false}) {
                            Row(Modifier.width(220.dp).padding(horizontal=8.dp),verticalAlignment=Alignment.CenterVertically) {
                                PlayerAction("volume",tr("mute_unmute_movie_m_890e99"),slashed=s.movieMuted||s.volume==0f){model.toggleMovieMute()}
                                PlayerSlider(if(s.movieMuted)0f else s.volume,model::setVolume,Modifier.weight(1f).testTag("movieVolumeSlider"),onFinished={onDrag(false)})
                            }
                        }
                    }
                    PlayerAction("fullscreen",tr("fullscreen_c461db"),immediate=fullScreen){toggleFull()}
                }
            }
        }
    }
}

@Composable private fun AudioTracks(model:PlayerModel,expanded:Boolean,dismiss:()->Unit) {
    TrackMenu(expanded,dismiss) {
        AudioTrackItems(model,dismiss)
    }
}

@Composable internal fun AudioTrackItems(model:PlayerModel,dismiss:()->Unit) {
    val s by model.state.collectAsState()
    s.audioTracks.forEachIndexed {ordinal,track->DropdownMenuItem(text={Text((if(track.selected)"✓  " else "")+tr("audio_track_5bec1e")+(ordinal+1)+" · "+track.label)},onClick=guardedClick("player-audio:${track.group}:${track.index}"){model.selectTrack(track,C.TRACK_TYPE_AUDIO);dismiss()})}
    if(s.audioTracks.isEmpty())DropdownMenuItem(text={Text(tr("system_default_b04592"))},onClick=dismiss)
}

@Composable internal fun SubtitleTrackItems(model:PlayerModel,dismiss:()->Unit,onCaptions:()->Unit,onSubtitle:()->Unit) {
    val s by model.state.collectAsState()
    DropdownMenuItem(text={Text(tr("subtitles_off_6a5216"))},onClick=guardedClick("player-sub-off"){model.selectTrack(null,C.TRACK_TYPE_TEXT);dismiss()})
    DropdownMenuItem(text={Text(tr("external_subtitle_d5b32b"))},onClick=guardedClick("player-sub-open"){dismiss();onSubtitle()})
    DropdownMenuItem(text={Text(tr("subtitle_settings_b3ad33"))},onClick=guardedClick("player-sub-settings"){dismiss();onCaptions()})
    s.subtitles.forEach {track->DropdownMenuItem(text={Text((if(track.selected)"✓  " else "")+track.label)},onClick=guardedClick("player-sub:${track.group}:${track.index}"){model.selectTrack(track,C.TRACK_TYPE_TEXT);dismiss()})}
}

@Composable private fun TrackMenu(expanded:Boolean,dismiss:()->Unit,content:@Composable ColumnScope.()->Unit) {
    CompositionLocalProvider(LocalLayoutDirection provides if(Strings.language=="fa")LayoutDirection.Rtl else LayoutDirection.Ltr) {
        DropdownMenu(expanded,dismiss,content=content)
    }
}
