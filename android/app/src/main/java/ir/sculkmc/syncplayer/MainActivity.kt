package ir.sculkmc.syncplayer

import android.Manifest
import android.app.Dialog
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.net.Uri
import android.os.Bundle
import android.view.WindowManager
import android.webkit.*
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.unit.DpOffset
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import kotlin.math.roundToInt
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.window.Popup
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.AbsoluteAlignment
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.ViewModelProvider
import androidx.media3.common.C
import androidx.media3.ui.PlayerView
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.core.tween
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.MutableTransitionState

class MainActivity:ComponentActivity() {
    private lateinit var model:PlayerModel
    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        volumeControlStream=android.media.AudioManager.STREAM_MUSIC
        // Compose owns safe-area padding in both presentations. Changing decor
        // fitting during rotation leaves OEM cutout insets on the wrong edge.
        WindowCompat.setDecorFitsSystemWindows(window,false)
        if(android.os.Build.VERSION.SDK_INT>=28)window.attributes=window.attributes.apply {
            layoutInDisplayCutoutMode=WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        model=ViewModelProvider(this)[PlayerModel::class.java]
        setContent {SyncTheme {CompositionLocalProvider(LocalUiActionGate provides model.actionGate){SyncApp(model)}}}
    }
    override fun onStart(){super.onStart();if(::model.isInitialized)model.setForeground(true)}
    override fun onConfigurationChanged(configuration:android.content.res.Configuration) {
        super.onConfigurationChanged(configuration)
        window.decorView.post {androidx.core.view.ViewCompat.requestApplyInsets(window.decorView)}
    }
    override fun onStop(){if(::model.isInitialized)model.setForeground(false);super.onStop()}
}

@Composable fun SyncTheme(content:@Composable ()->Unit) {
    val font=FontFamily(Font(R.font.vazirmatn))
    val original=Typography()
    val type=Typography(bodyLarge=original.bodyLarge.copy(fontFamily=font),bodyMedium=original.bodyMedium.copy(fontFamily=font),bodySmall=original.bodySmall.copy(fontFamily=font),
        labelLarge=original.labelLarge.copy(fontFamily=font),labelMedium=original.labelMedium.copy(fontFamily=font),labelSmall=original.labelSmall.copy(fontFamily=font),
        titleLarge=original.titleLarge.copy(fontFamily=font),titleMedium=original.titleMedium.copy(fontFamily=font),headlineSmall=original.headlineSmall.copy(fontFamily=font))
    MaterialTheme(colorScheme=darkColorScheme(primary=Color(0xFFB2A1FF),onPrimary=Color(0xFF171329),background=Color(0xFF0D1119),surface=Color(0xFF151C2A),surfaceVariant=Color(0xFF20293A),surfaceContainerLowest=Color(0xFF0D1119),surfaceContainerLow=Color(0xFF111824),surfaceContainer=Color(0xFF151C2A),surfaceContainerHigh=Color(0xFF1A2333),surfaceContainerHighest=Color(0xFF20293A),onSurface=Color(0xFFEDF0FA),outline=Color(0xFF354057)),typography=type) {
        CompositionLocalProvider(LocalLayoutDirection provides if(Strings.language=="fa")LayoutDirection.Rtl else LayoutDirection.Ltr){content()}
    }
}
private fun clock(value:Double):String {val n=value.coerceAtLeast(0.0).toLong();return "%02d:%02d:%02d".format(n/3600,n%3600/60,n%60)}
private fun fa(value:Any)=if(Strings.language=="fa")value.toString().map {if(it in '0'..'9')"۰۱۲۳۴۵۶۷۸۹"[it-'0'] else it}.joinToString("") else value.toString()

@OptIn(ExperimentalMaterial3Api::class)
@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
@Composable fun SyncApp(model:PlayerModel) {
    val state by model.state.collectAsState()
    val context=LocalContext.current
    val drawer=rememberDrawerState(DrawerValue.Closed)
    val scope=rememberCoroutineScope()
    var roomPanel by remember {mutableStateOf(false)}
    var roomTab by remember {mutableIntStateOf(0)}
    var captions by remember {mutableStateOf(false)}
    var captionDraft by remember(state.room) {mutableStateOf<CaptionStyle?>(null)}
    LaunchedEffect(state.loaded,state.playing,state.autoResume,state.mode){
        if(!state.loaded||state.playing||state.autoResume||state.mode=="youtube")captionDraft=null
    }
    var full by rememberSaveable {mutableStateOf(false)}
    var mediaMenu by remember {mutableStateOf(false)}
    var menuPoint by remember {mutableStateOf(androidx.compose.ui.geometry.Offset.Zero)}
    var trackType by remember {mutableStateOf<Int?>(null)}
    fun openMediaMenu(point:androidx.compose.ui.geometry.Offset) {
        menuPoint=point
        trackType=null
        mediaMenu=true
    }
    LaunchedEffect(state.room){if(state.room.isEmpty()){full=false;mediaMenu=false}}
    LaunchedEffect(state.error){if(state.error.isNotEmpty()){delay(7000);model.error("")}}
    var settings by remember {mutableStateOf(false)}
    var member by remember {mutableStateOf<Member?>(null)}
    var linkKind by remember {mutableStateOf<String?>(null)}
    var link by remember {mutableStateOf("")}
    var sourceChoice by remember(state.room) {mutableStateOf<((Boolean)->Unit)?>(null)}
    fun chooseSource(open:(Boolean)->Unit) {
        val current=model.state.value
        when {
            !current.connected -> return
            !current.canControl -> open(true)
            current.roomHasMovie -> sourceChoice=open
            else -> open(false)
        }
    }
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->
        if(uri!=null){runCatching {context.contentResolver.takePersistableUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION)};chooseSource {personal->model.openFile(uri,personal)}}
    }
    val subtitle=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->if(uri!=null)model.subtitle(uri)}
    val openSubtitle={subtitle.launch(arrayOf("application/x-subrip","text/*","application/octet-stream"))}
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){granted->if(granted)model.toggleMic() else model.error(tr("microphone_permission_denied_1abcdb"))}
    val voiceActions:@Composable ()->Unit={
        if(state.connected) {
            PlayerAction("microphone",tr("toggle_microphone_542e86"),enabled=!state.micMuted||(state.canSpeak&&state.voiceReady),slashed=state.micMuted){if(!state.micMuted||context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED)model.toggleMic() else permission.launch(Manifest.permission.RECORD_AUDIO)}
            PlayerAction("headphones",tr(if(state.deafened)"undeafen_voice" else "deafen_voice"),slashed=state.deafened){model.toggleDeafen()}
        }
        IconButton(onClick=guardedClick("language"){model.setLanguage(if(Strings.language=="fa")"en" else "fa")}){Icon(Icons.Default.Language,tr("switch_language"))}
    }
    BackHandler(state.connected){when {drawer.isOpen->scope.launch {drawer.close()};roomPanel->roomPanel=false;settings->settings=false;captions->captions=false;captionDraft!=null->captionDraft=null;full->full=false;else->model.leave()}}
    ModalNavigationDrawer(drawerState=drawer,gesturesEnabled=!full,drawerContent={
        ModalDrawerSheet(Modifier.fillMaxHeight()) {
            Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                Text("Sync Player",Modifier.padding(24.dp),style=MaterialTheme.typography.headlineSmall)
                DrawerHeading(tr("player_settings_group"))
                NavigationDrawerItem(label={Text(tr("audio_settings_419a6c"))},selected=false,onClick={settings=true;scope.launch {drawer.close()}},icon={Icon(Icons.Default.Settings,null)})
                if(state.connected)NavigationDrawerItem(label={Text(tr("subtitle_settings_b3ad33"))},selected=false,onClick={captions=true;scope.launch {drawer.close()}},icon={Icon(Icons.Default.Subtitles,null)})
            }
            Text(tr("version_92b2c9")+BuildConfig.VERSION_NAME,Modifier.padding(24.dp),style=MaterialTheme.typography.labelSmall)
        }
    }) {
        Surface(Modifier.fillMaxSize(),color=MaterialTheme.colorScheme.background) {
            Column(Modifier.fillMaxSize().then(if(full)Modifier else Modifier.safeDrawingPadding().imePadding()),verticalArrangement=Arrangement.spacedBy(12.dp)) {
                if(!full)Row(Modifier.fillMaxWidth().padding(horizontal=8.dp),verticalAlignment=Alignment.CenterVertically) {
                    IconButton(onClick=guardedClick("MainActivity.kt:83dd4b018c"){scope.launch {drawer.open()}}){Icon(Icons.Default.Menu,tr("open_menu_b40b37"))}
                    Text("Sync Player",Modifier.weight(1f),style=MaterialTheme.typography.titleLarge,maxLines=1,overflow=TextOverflow.Ellipsis)
                    voiceActions()
                    if(state.connected) {
                        IconButton(onClick={roomPanel=true}){Icon(Icons.Default.Group,tr("room_members_and_chat_fda570"))}
                    }
                }
                if(!state.connected&&state.room.isEmpty())JoinForm(model,Modifier.weight(1f).padding(20.dp))
                else {
                    Box(if(full)Modifier.weight(1f).fillMaxWidth() else Modifier.fillMaxWidth().weight(1f,fill=false)) {
                        if(state.mode=="youtube")Box(Modifier.fillMaxWidth().aspectRatio(16f/9)){
                            YoutubeView(model)
                            if(state.loaded&&state.playbackHeld)Button(onClick={model.togglePlay()},modifier=Modifier.align(Alignment.Center)) {
                                Text(tr("play_pause_d42bcb"))
                            }
                            IconButton(onClick={openMediaMenu(androidx.compose.ui.geometry.Offset.Zero)},modifier=Modifier.align(Alignment.TopStart)){Icon(Icons.Default.FolderOpen,tr("player_open_media"))}
                        }
                        else MobilePlayer(model,full,{full=it},{captions=true},openSubtitle,::openMediaMenu,voiceActions,Modifier.fillMaxWidth(),
                            captionDraft=captionDraft,
                            onCaptionDrag={x,y->captionDraft=captionDraft?.copy(x=x,y=y)},
                            onCaptionEditDone={save->
                                val draft=captionDraft
                                if(save&&draft!=null&&!model.state.value.playing&&!model.state.value.autoResume)model.setCaptionStyle(draft)
                                captionDraft=null
                            })
                        if(state.room.isNotEmpty()) {
                            val tracksAvailable=state.loaded&&state.mode!="youtube"
                            val density=androidx.compose.ui.platform.LocalDensity.current
                            Box(Modifier.align(AbsoluteAlignment.TopLeft).absoluteOffset(with(density){menuPoint.x.toDp()},with(density){menuPoint.y.toDp()})) {
                                DropdownMenu(expanded=mediaMenu,onDismissRequest={mediaMenu=false}) {
                                    PanelContent(trackType.takeIf {tracksAvailable},Modifier){activeTrack->
                                    Column {
                                    if(activeTrack!=null) {
                                        DropdownMenuItem(text={Text(tr("player_menu_back"))},onClick={trackType=null})
                                        HorizontalDivider()
                                        if(activeTrack==C.TRACK_TYPE_AUDIO) AudioTrackItems(model){mediaMenu=false}
                                        else SubtitleTrackItems(model,{mediaMenu=false},{captions=true},openSubtitle)
                                    } else {
                                        DropdownMenuItem(text={Text(tr("open_local_file_be23a4"))},onClick=guardedClick("media-file"){picker.launch(arrayOf("video/*","audio/*","application/octet-stream"));mediaMenu=false})
                                        DropdownMenuItem(text={Text(tr("open_direct_link_2f6e03"))},onClick=guardedClick("media-link"){link="";linkKind="direct";mediaMenu=false})
                                        DropdownMenuItem(text={Text(tr("youtube_fb7acc"))},enabled=state.canControl,onClick=guardedClick("media-youtube"){link="";linkKind="youtube";mediaMenu=false})
                                        HorizontalDivider()
                                        DropdownMenuItem(text={Text(tr("subtitle_tracks_fff273"))},enabled=tracksAvailable,onClick={trackType=C.TRACK_TYPE_TEXT})
                                        DropdownMenuItem(text={Text(tr("audio_tracks_59d03b"))},enabled=tracksAvailable,onClick={trackType=C.TRACK_TYPE_AUDIO})
                                        DropdownMenuItem(text={Text(tr("subtitle_settings_b3ad33"))},onClick={mediaMenu=false;captions=true})
                                        DropdownMenuItem(text={Text(tr("audio_settings_419a6c"))},onClick={mediaMenu=false;settings=true})
                                        DropdownMenuItem(text={Text(tr("resync_4cfcd6"))},leadingIcon={Icon(Icons.Default.Sync,null)},onClick={model.resync();mediaMenu=false})
                                    }
                                    }
                                    }
                                }
                            }
                        }
                    }
                    if(!full)Column(Modifier.fillMaxWidth().padding(20.dp).panelEntrance(),verticalArrangement=Arrangement.spacedBy(16.dp)) {
                        if(state.loaded)Text(state.fileName,style=MaterialTheme.typography.titleMedium,maxLines=2)
                        Row(verticalAlignment=Alignment.CenterVertically) {
                            Text(tr("room_5fdb0c")+state.room+" · "+fa(state.members.size)+" / "+fa(state.capacity),Modifier.weight(1f),style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.primary)
                            IconButton(onClick={model.leave()}){Icon(Icons.Default.Logout,tr("leave_room_3ab962"))}
                        }
                        AnimatedVisibility(state.roomLink.isNotEmpty()) {
                            TextButton(onClick={model.openRoomLink()}){Text(tr("open_room_link"))}
                        }
                        Text(if(state.playable)tr("ready_to_watch_3b6c8c") else tr("waiting_for_everyone_c18e18"),style=MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
    NotificationLane(model,full)
    if(roomPanel)ModalBottomSheet(onDismissRequest={roomPanel=false},sheetState=rememberModalBottomSheetState(skipPartiallyExpanded=true)) {
        TabRow(roomTab) {Tab(roomTab==0,onClick=guardedClick("MainActivity.kt:e2668d2be0"){roomTab=0},text={Text(tr("members_1044a4"))});Tab(roomTab==1,onClick=guardedClick("MainActivity.kt:8fb588090a"){roomTab=1},text={Text(tr("chat_460b3a"))})}
        PanelContent(roomTab){page->
        if(page==1)ChatPanel(model) else LazyColumn(Modifier.fillMaxWidth().heightIn(max=500.dp).padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
            items(state.members,key={it.id}){person->Surface(Modifier.fillMaxWidth().clickable {if(person.id==state.id)settings=true else member=person},shape=MaterialTheme.shapes.medium,color=MaterialTheme.colorScheme.surfaceVariant) {
                Column(Modifier.padding(16.dp)) {Text(person.name+if(person.owner)tr("host_9f4dd9") else if(person.temporaryManager)" · "+Strings.translate("Temporary manager") else "");Text((if(person.client=="web")tr("platform_web") else person.client.replaceFirstChar {it.uppercase()})+" · "+if(person.ready)tr("ready_5fa7aa") else tr("not_ready_330010"),style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.primary)}
            }}
        }
        }
    }
    if(captions)ModalBottomSheet(onDismissRequest={captions=false}){
        CaptionSettings(model){
            val issue=when {
                !state.loaded||state.mode=="youtube"->"open_movie_for_subtitle_drag"
                state.playing||state.autoResume->"pause_before_subtitle_drag"
                model.cues.value.any {it.bitmap!=null}->"image_subtitle_limits"
                else->null
            }
            captions=false
            if(issue!=null)model.showNotice(tr(issue))
            else captionDraft=model.captionStyle.value.copy(original=false)
        }
    }
    val resumePosition by model.resumeOffer.collectAsState()
    if(resumePosition>0)AlertDialog(modifier=Modifier.panelEntrance(),onDismissRequest={model.chooseResume(false)},title={Text(tr("resume_saved_position"))},text={Text(clock(resumePosition/1000.0))},confirmButton={TextButton(onClick={model.chooseResume(true)}){Text(tr("resume_watching_e836ee"))}},dismissButton={TextButton(onClick={model.chooseResume(false)}){Text(tr("restart_movie"))}})
    if(!state.connected&&state.room.isNotEmpty())AlertDialog(modifier=Modifier.panelEntrance(),onDismissRequest={},title={Text(tr("connection_interrupted"))},text={CircularProgressIndicator()},confirmButton={},dismissButton={TextButton(onClick={model.leave()}){Text(tr("cancel_19766e"))}})
    if(linkKind!=null)AlertDialog(modifier=Modifier.panelEntrance(),onDismissRequest={linkKind=null},title={Text(if(linkKind=="youtube")tr("youtube_link_feb99f") else tr("direct_video_link_a81096"))},text={OutlinedTextField(value=link,onValueChange={link=it.take(4096)},singleLine=true)},confirmButton={TextButton(onClick=guardedClick("MainActivity.kt:968b854cd7",bypass=true){if(linkKind=="youtube")model.openYoutube(link.trim()) else {val value=link.trim();chooseSource {personal->model.direct(value,personal)}};linkKind=null}){Text(tr("open_ed077f"))}},dismissButton={TextButton(onClick=guardedClick("MainActivity.kt:095852b09a",bypass=true){linkKind=null}){Text(tr("cancel_19766e"))}})
    sourceChoice?.let {open->
        AlertDialog(modifier=Modifier.panelEntrance(),onDismissRequest={sourceChoice=null},title={Text(tr("movie_source_scope"))},
            confirmButton={TextButton(onClick={sourceChoice=null;open(true)}){Text(tr("movie_source_personal"))}},
            dismissButton={TextButton(onClick={sourceChoice=null;open(false)}){Text(tr("movie_source_shared"))}})
    }
    UpdateExperience(settings) { updateSettings ->
        if(settings)ModalBottomSheet(onDismissRequest={settings=false}){VoiceSettings(model,updateSettings)}
    }
    member?.let {person->
        var gain by remember(person.id){mutableFloatStateOf(100f)}
        AlertDialog(modifier=Modifier.panelEntrance(),onDismissRequest={member=null},title={Text(person.name)},text={Column {
            Text(tr("member_volume_0_732d0e",fa(gain.toInt())))
            Slider(value=gain,onValueChange={gain=it;model.voice.setGain(person.id,it.toInt())},valueRange=0f..100f)
            if(state.owner) {
                TextButton(onClick=guardedClick("MainActivity.kt:0245d2290b",bypass=true){model.permissions(person,!person.canControl);member=null}){Text(if(person.canControl)tr("revoke_control_c04fa5") else tr("grant_control_play_05bc20"))}
                TextButton(onClick=guardedClick("MainActivity.kt:e2bd6d0856",bypass=true){model.permissions(person,speak=!person.canSpeak);member=null}){Text(if(person.canSpeak)tr("disable_voice_100f8f") else tr("allow_voice_be0e9a"))}
            }
        }},confirmButton={TextButton(onClick=guardedClick("MainActivity.kt:4de1b3202f",bypass=true){member=null}){Text(tr("close_7d9eb7"))}})
    }
}

@Composable private fun NoticeCard(title:String,message:String,request:Boolean=false,error:Boolean=false,onClose:(()->Unit)?=null,actions:@Composable RowScope.()->Unit={}) {
    Surface(Modifier.widthIn(max=420.dp).fillMaxWidth().testTag("noticeCard"),shape=RoundedCornerShape(16.dp),color=Color.Transparent,contentColor=MaterialTheme.colorScheme.onSurface,border=BorderStroke(1.dp,Color(0x665C6F91)),shadowElevation=0.dp) {
        Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)) {
                Icon(if(request)Icons.Default.PersonAdd else if(error)Icons.Default.ErrorOutline else Icons.Default.Info,null,tint=if(error)Color(0xFFFFB4AB) else MaterialTheme.colorScheme.primary,modifier=Modifier.size(22.dp))
                Text(title,Modifier.weight(1f),style=MaterialTheme.typography.titleMedium)
                if(onClose!=null)IconButton(onClick=guardedClick("notice-close",bypass=true,action=onClose),modifier=Modifier.size(40.dp)){Icon(Icons.Default.Close,tr("dismiss_message_e8722f"),tint=MaterialTheme.colorScheme.onSurfaceVariant)}
            }
            Text(message,style=MaterialTheme.typography.bodyMedium,color=Color(0xFFBFCADD))
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.End,verticalAlignment=Alignment.CenterVertically,content=actions)
        }
    }
}

private data class OverlayEntry(val id:String,val kind:String,val notice:UiNotice?=null,val request:JoinRequest?=null)
private class OverlayPresentation(val item:OverlayEntry) {
    var visible by mutableStateOf(true)
    var height by mutableFloatStateOf(0f)
}

@Composable private fun NotificationLane(model:PlayerModel,full:Boolean) {
    val state by model.state.collectAsState()
    val toasts by model.notices.collectAsState()
    val rtl=LocalLayoutDirection.current==LayoutDirection.Rtl
    val density=LocalDensity.current.density
    LaunchedEffect(state.error,state.errorCode) {if(state.error.isNotEmpty())model.showNotice(state.error,state.errorCode,"error")}
    val incoming=buildList {
        state.joinRequests.asReversed().forEach {add(OverlayEntry("request:"+it.id,"request",request=it))}
        if(state.joining)add(OverlayEntry("pending:"+state.pendingRoom,"pending"))
        toasts.forEach {add(OverlayEntry("toast:"+it.id,it.kind,notice=it))}
    }
    val cards=remember {mutableStateListOf<OverlayPresentation>()}
    LaunchedEffect(incoming.map {it.id}) {
        val desired=incoming.map {it.id}.toSet()
        cards.forEach {it.visible=it.item.id in desired}
        incoming.asReversed().forEach {item->if(cards.none {it.item.id==item.id})cards.add(0,OverlayPresentation(item))}
        delay(210);cards.removeAll {!it.visible}
    }
    var offset=0f
    cards.take(3).forEach {card->
        val top=offset;offset+=card.height+10f
        key(card.item.id) {
            GlassNoticeWindow(card.visible,rtl,full,top) {
                val transition=remember {MutableTransitionState(false)};transition.targetState=card.visible
                AnimatedVisibility(visibleState=transition,enter=slideInHorizontally(tween(240)){if(rtl)it else -it}+fadeIn(tween(180)),exit=slideOutHorizontally(tween(180)){if(rtl)it else -it}+fadeOut(tween(150))) {
                    Box(Modifier.onSizeChanged {card.height=it.height/density}.testTag("notificationLane")) {
                        val item=card.item
                        if(item.request!=null) {
                            val request=item.request
                            NoticeCard(tr("request_to_join_dc80ec"),tr("join_request_message",request.name),request=true) {
                                TextButton(onClick=guardedClick("MainActivity.kt:f078493b64"){model.admit(request.id,false)}){Text(tr("decline_a2d285"))}
                                Button(onClick=guardedClick("MainActivity.kt:36310462e5"){model.admit(request.id,true)},shape=RoundedCornerShape(10.dp)){Text(tr("accept_89713b"))}
                            }
                        } else if(item.kind=="pending") {
                            NoticeCard(tr("waiting_for_approval_10c573"),tr("join_pending_message")) {TextButton(onClick=guardedClick("MainActivity.kt:f517d0c868",bypass=true){model.cancelJoin()}){Text(tr("cancel_join_request"))}}
                        } else item.notice?.let {notice->
                            NoticeCard(tr(if(item.kind=="error")"notice_error_title" else "notice_info_title"),if(item.kind=="error")Strings.error(notice.message,notice.code) else Strings.translate(notice.message),error=item.kind=="error",onClose={model.dismissNotice(notice.id)})
                        }
                    }
                }
            }
        }
    }
}

@Composable private fun JoinForm(model:PlayerModel,modifier:Modifier=Modifier) {
    var address by rememberSaveable {mutableStateOf("wss://sync.sculkmc.ir")}
    var name by rememberSaveable {mutableStateOf(model.savedName)}
    var code by rememberSaveable {mutableStateOf("")}
    var capacity by rememberSaveable {mutableIntStateOf(8)}
    var public by rememberSaveable {mutableStateOf(false)}
    var creating by rememberSaveable {mutableStateOf(false)}
    var needsName by remember {mutableStateOf(false)}
    val nameFocus=remember {FocusRequester()}
    val state by model.state.collectAsState()
    val submit:(String,Boolean)->Unit={room,create->
        if(name.isBlank()) {
            needsName=true;model.error(tr("display_name_needed"));nameFocus.requestFocus()
        } else {
            needsName=false;model.connect(address.trim(),name,room,create,capacity,public)
        }
    }
    LaunchedEffect(address) {delay(400);while(true){model.directory(address.trim());delay(10000)}}
    val form: @Composable ()->Unit = {
        LobbyCard {
            Text(tr("watch_room_ce07f8"),style=MaterialTheme.typography.headlineSmall)
            Text(tr("create_a_room_or_join_with_a_code_652306"),style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedTextField(name,{name=it.take(40);model.saveName(name);if(name.isNotBlank())needsName=false},label={Text(tr("display_name_2b7f6a"))},isError=needsName,singleLine=true,modifier=Modifier.fillMaxWidth().focusRequester(nameFocus).testTag("displayNameField"))
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                OutlinedTextField(address,{address=it},label={Text(tr("server_address_8be897"))},singleLine=true,modifier=Modifier.fillMaxWidth())
            }
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                LobbyChoice(tr("join_mode"),!creating,{creating=false},Modifier.weight(1f))
                LobbyChoice(tr("create_mode"),creating,{creating=true},Modifier.weight(1f))
            }
            PanelContent(creating){showCreate->
            Column(Modifier.fillMaxWidth(),verticalArrangement=Arrangement.spacedBy(12.dp)) {
            if(showCreate) {
                Text(tr("room_size"),style=MaterialTheme.typography.labelLarge)
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                    Row(verticalAlignment=Alignment.CenterVertically) {
                        PlayerSlider(capacity.toFloat(),{capacity=it.roundToInt()},Modifier.weight(1f),valueRange=2f..8f,steps=5)
                        Text(fa(capacity),Modifier.width(32.dp),color=MaterialTheme.colorScheme.primary)
                    }
                }
                Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                    Text(tr("public_room_d522a6"),Modifier.weight(1f))
                    Switch(public,guardedToggle("public-room"){public=it})
                }
                Text(tr(if(public)"public_help" else "private_help"),style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                Button(enabled=!state.connecting,onClick=guardedClick("MainActivity.kt:9b6dfb00f5"){submit("",true)},modifier=Modifier.fillMaxWidth(),shape=RoundedCornerShape(12.dp)){Text(tr("create_room_30abf9"))}
            } else {
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                    OutlinedTextField(code,{code=it.take(12)},label={Text(tr("room_code_362c59"))},singleLine=true,modifier=Modifier.fillMaxWidth())
                }
                Button(enabled=code.isNotBlank()&&!state.connecting,onClick=guardedClick("MainActivity.kt:a593024d2a"){submit(code,false)},modifier=Modifier.fillMaxWidth(),shape=RoundedCornerShape(12.dp)){Text(tr("join_room_cb2421"))}
            }
            }
            }
        }
    }
    val directory: @Composable ()->Unit = {
        LobbyCard {
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                Text(tr("public_rooms_5fefd7"),Modifier.weight(1f),style=MaterialTheme.typography.titleLarge)
                IconButton(onClick=guardedClick("MainActivity.kt:ca19ddba12"){model.directory(address.trim(),userInitiated=true)}){Icon(Icons.Default.Refresh,tr("refresh_0e9161"))}
            }
            state.recent?.let {room->
                Surface(shape=RoundedCornerShape(12.dp),color=MaterialTheme.colorScheme.primaryContainer) {
                    Column(Modifier.fillMaxWidth().padding(12.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                        Text(tr("recent_room_afd948")+" · "+room.creator)
                        Text(fa(room.count)+" / "+fa(room.capacity),style=MaterialTheme.typography.bodySmall)
                        OutlinedButton(enabled=!room.full||room.founder,onClick=guardedClick("MainActivity.kt:506aa498ca"){submit(room.code,false)}){Text(if(room.public&&!room.founder)tr("request_to_join_dc80ec") else tr("rejoin_fb5cde"))}
                    }
                }
            }
            if(state.publicRooms.isEmpty())Text(tr("no_public_rooms"),style=MaterialTheme.typography.bodyMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
            state.publicRooms.forEach {room->
                Surface(shape=RoundedCornerShape(12.dp),color=MaterialTheme.colorScheme.surfaceVariant) {
                    Column(Modifier.fillMaxWidth().padding(12.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                        Text(room.creator)
                        Text(fa(room.count)+" / "+fa(room.capacity)+(if(room.reserved)" · "+tr("host_slot_reserved_00e59b") else ""),style=MaterialTheme.typography.bodySmall)
                        TextButton(enabled=!room.full&&!(state.joining&&state.pendingRoom==room.code),onClick=guardedClick("MainActivity.kt:506aa498ca"){submit(room.code,false)}){Text(if(room.full)tr("full_008dac") else if(state.joining&&state.pendingRoom==room.code)tr("waiting_for_approval_10c573") else tr("request_to_join_dc80ec"))}
                    }
                }
            }
            if(state.directoryMore)TextButton(onClick=guardedClick("MainActivity.kt:0cb2ac4082"){model.directory(address.trim(),state.directoryPage+1,userInitiated=true)}){Text(Strings.translate("More"))}
        }
    }
    BoxWithConstraints(modifier.fillMaxWidth().panelEntrance()) {
        if(maxWidth>=700.dp) {
            Row(Modifier.fillMaxSize(),horizontalArrangement=Arrangement.spacedBy(16.dp)) {
                Column(Modifier.weight(1.2f).fillMaxHeight().verticalScroll(rememberScrollState())){form()}
                Column(Modifier.weight(1f).fillMaxHeight().verticalScroll(rememberScrollState())){directory()}
            }
        } else {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(20.dp)) {form();directory()}
        }
    }
}

@Composable private fun LobbyCard(content:@Composable ColumnScope.()->Unit) {
    Surface(Modifier.fillMaxWidth(),shape=RoundedCornerShape(20.dp),color=Color(0xFF151E2C),border=BorderStroke(1.dp,Color(0xFF303B50))) {
        Column(Modifier.fillMaxWidth().padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp),content=content)
    }
}

@Composable private fun LobbyChoice(label:String,selected:Boolean,onClick:()->Unit,modifier:Modifier=Modifier) {
    val background by animateColorAsState(if(selected)MaterialTheme.colorScheme.primary else Color(0xFF1E293B),tween(150),label="Choice background")
    val foreground by animateColorAsState(if(selected)MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,tween(150),label="Choice text")
    val outline by animateColorAsState(if(selected)Color(0xFFD0BFFF) else Color(0xFF39445A),tween(150),label="Choice border")
    OutlinedButton(onClick=guardedClick("choice:"+label,action=onClick),modifier=modifier.heightIn(min=48.dp),shape=RoundedCornerShape(11.dp),contentPadding=PaddingValues(horizontal=4.dp,vertical=8.dp),
        colors=ButtonDefaults.outlinedButtonColors(containerColor=background,contentColor=foreground),
        border=BorderStroke(1.dp,outline)) {Text(label)}
}

@OptIn(ExperimentalFoundationApi::class)
@Composable private fun ChatPanel(model:PlayerModel) {
    val state by model.state.collectAsState();var message by remember {mutableStateOf("")};val list=rememberLazyListState();val scope=rememberCoroutineScope()
    val density=LocalDensity.current.density
    LaunchedEffect(state.chatAck){if(state.chatAck==message.trim())message=""}
    LaunchedEffect(state.chat.size){if(state.chat.isNotEmpty())list.animateScrollToItem(state.chat.lastIndex)}
    Column(Modifier.fillMaxWidth().fillMaxHeight(.88f).windowInsetsPadding(WindowInsets.ime).padding(16.dp)) {
        LazyColumn(Modifier.weight(1f),state=list,verticalArrangement=Arrangement.spacedBy(8.dp)) {
            items(state.chat,key={it.id}){item->
                var drag by remember(item.id){mutableFloatStateOf(0f)}
                Surface(shape=MaterialTheme.shapes.medium,color=MaterialTheme.colorScheme.surfaceVariant,
                    modifier=Modifier.fillMaxWidth().combinedClickable(onClick=guardedClick("MainActivity.kt:da39a3ee5e"){},onLongClick={model.reply(item)}).pointerInput(item.id){detectHorizontalDragGestures(onHorizontalDrag={change,amount->drag+=amount;change.consume()},onDragEnd={if(drag< -48*density)model.reply(item);drag=0f},onDragCancel={drag=0f})}) {
                    Column(Modifier.padding(12.dp)) {
                        Text(item.name,style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.primary)
                        item.reply?.let {quote->Text(quote.optString("name")+" · "+quote.optString("text"),Modifier.clickable {val index=state.chat.indexOfFirst {it.id==quote.optString("id")};if(index>=0)scope.launch {list.animateScrollToItem(index)}},style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.primary,maxLines=2,overflow=TextOverflow.Ellipsis)}
                        Text(item.text)
                        TextButton(onClick=guardedClick("MainActivity.kt:1b80d5098c"){model.reply(item)}){Text(tr("reply_c253f4"))}
                    }
                }
            }
        }
        state.reply?.let {reply->Row(verticalAlignment=Alignment.CenterVertically){Text(reply.name+" · "+reply.text,Modifier.weight(1f),maxLines=2,overflow=TextOverflow.Ellipsis);IconButton(onClick=guardedClick("MainActivity.kt:9788a3bed9"){model.reply(null)}){Icon(Icons.Default.Close,tr("cancel_reply_2355f7"))}}}
        fun send(){model.chat(message)}
        CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr){
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                CompositionLocalProvider(LocalLayoutDirection provides if(state.language=="fa")LayoutDirection.Rtl else LayoutDirection.Ltr){
                OutlinedTextField(message,{message=it.take(500)},modifier=Modifier.weight(1f).widthIn(min=0.dp).testTag("chatInput"),singleLine=true,placeholder={Text(tr("your_message_46cc92"),maxLines=1,overflow=TextOverflow.Ellipsis)},keyboardOptions=KeyboardOptions(imeAction=ImeAction.Send),keyboardActions=KeyboardActions(onSend={send()}))
                }
                IconButton(enabled=message.isNotBlank()&&!state.chatSending,onClick=guardedClick("MainActivity.kt:95bcccb79c"){send()}){Icon(Icons.Default.Send,tr("send_message_93a26b"))}
            }
        }
    }
}

@Composable private fun VoiceSettings(model:PlayerModel, updateSettings:@Composable () -> Unit) {
    val state by model.state.collectAsState()
    var expanded by remember {mutableStateOf(false)}
    var selected by remember {mutableStateOf(tr("system_default_b04592"))}
    Column(Modifier.fillMaxWidth().heightIn(max=(LocalConfiguration.current.screenHeightDp*.8).dp).verticalScroll(rememberScrollState()).padding(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
        SettingsHeader(tr("audio_settings_419a6c"),R.drawable.sp_settings)
        SettingsSection {
            Text(tr("movie_volume_0bc225"),style=MaterialTheme.typography.titleMedium)
            PlayerSlider(if(state.movieMuted)0f else state.volume,model::setVolume,Modifier.fillMaxWidth())
        }
        SettingsSection {
            Text(tr("audio_devices_02f3a8"),style=MaterialTheme.typography.titleMedium)
            Text(tr("settings_devices_hint"),style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
            Text(tr("output_headphones_cb8195"),style=MaterialTheme.typography.labelLarge)
            Box {
                OutlinedButton(onClick=guardedClick("MainActivity.kt:0fc8ee8a52"){expanded=true},modifier=Modifier.fillMaxWidth().heightIn(min=48.dp),shape=RoundedCornerShape(11.dp),colors=ButtonDefaults.outlinedButtonColors(containerColor=Color(0xFF101723)),border=BorderStroke(1.dp,Color(0xFF3C4961))) {
                    Text(selected,Modifier.weight(1f));Icon(Icons.Default.KeyboardArrowDown,null)
                }
                DropdownMenu(expanded,{expanded=false}) {
                    DropdownMenuItem(text={Text(tr("system_default_b04592"))},onClick=guardedClick("MainActivity.kt:0fe7d51d3d"){selected=tr("system_default_b04592");model.voice.selectDevice(null);expanded=false})
                    model.voice.audioDevices().forEach {name->DropdownMenuItem(text={Text(name)},onClick=guardedClick("MainActivity.kt:a40b466e84"){selected=name;model.voice.selectDevice(name);expanded=false})}
                }
            }
        }
        updateSettings()
    }
}

@Composable private fun DeviceChoice(title:String,devices:List<AudioDeviceInfo>,choose:(AudioDeviceInfo?)->Unit) {
    var expanded by remember {mutableStateOf(false)};var current by remember {mutableStateOf(tr("system_default_b04592"))}
    Box {OutlinedButton(onClick=guardedClick("MainActivity.kt:0fc8ee8a52"){expanded=true}){Text("$title: $current")};DropdownMenu(expanded,{expanded=false}) {
        DropdownMenuItem(text={Text(tr("system_default_b04592"))},onClick=guardedClick("MainActivity.kt:e135ff2e89"){current=tr("system_default_b04592");choose(null);expanded=false})
        devices.forEach {device->DropdownMenuItem(text={Text(device.productName.toString())},onClick=guardedClick("MainActivity.kt:3cbddf72a8"){current=device.productName.toString();choose(device);expanded=false})}
    }}
}

@Composable private fun YoutubeView(model:PlayerModel) {
    val context=LocalContext.current
    val view=remember {
        WebView(context).apply {
            settings.javaScriptEnabled=true;settings.domStorageEnabled=true;settings.mediaPlaybackRequiresUserGesture=false;settings.allowFileAccess=false;settings.allowContentAccess=false
            webViewClient=object:WebViewClient(){override fun shouldOverrideUrlLoading(view:WebView,request:WebResourceRequest)=request.isForMainFrame&&request.url.host!="ir.sculkmc.syncplayer"}
            webChromeClient=object:WebChromeClient(){
                var dialog:Dialog?=null
                override fun onShowCustomView(custom:android.view.View,callback:CustomViewCallback){dialog=Dialog(context,android.R.style.Theme_Black_NoTitleBar_Fullscreen).apply {setContentView(custom);setOnDismissListener {callback.onCustomViewHidden()};show()}}
                override fun onHideCustomView(){dialog?.dismiss();dialog=null}
                override fun onPermissionRequest(request:PermissionRequest){request.deny()}
            }
            addJavascriptInterface(object {
                @JavascriptInterface fun clock():Double=monotonic()
                @JavascriptInterface fun ready(){post {model.youtubeReady()}}
                @JavascriptInterface fun publish(value:String){post {model.youtubeEvent(value)}}
            },"AndroidBridge")
            val page=context.assets.open("Youtube.html").bufferedReader().use {it.readText()}
            loadDataWithBaseURL("https://ir.sculkmc.syncplayer/",page,"text/html","UTF-8",null)
        }
    }
    LaunchedEffect(view){model.youtubeCommands.collect {command->view.evaluateJavascript("window.syncplayer && window.syncplayer.command($command);",null)}}
    DisposableEffect(view){onDispose{view.removeJavascriptInterface("AndroidBridge");view.stopLoading();view.destroy()}}
    AndroidView(factory={view},modifier=Modifier.fillMaxSize())
}

@Composable private fun DrawerHeading(text:String) {
    HorizontalDivider(Modifier.padding(horizontal=20.dp,vertical=8.dp),color=MaterialTheme.colorScheme.outline.copy(alpha=.45f))
    Text(text,Modifier.padding(horizontal=24.dp,vertical=8.dp),style=MaterialTheme.typography.labelLarge,color=MaterialTheme.colorScheme.primary)
}
