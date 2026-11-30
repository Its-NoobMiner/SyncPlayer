package ir.sculkmc.syncplayer

import android.app.Application
import android.content.Context
import android.content.res.Configuration
import android.media.AudioManager
import android.os.SystemClock
import android.provider.Settings
import android.view.*
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.lifecycle.*
import androidx.media3.common.text.Cue
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import org.junit.*
import org.junit.Assert.*
import org.json.*
import java.io.File
import kotlin.math.abs

@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
class MobilePlayerTest {
    @get:Rule val compose=createEmptyComposeRule()
    private val app=ApplicationProvider.getApplicationContext<Application>()
    private val instrumentation=InstrumentationRegistry.getInstrumentation()
    private val args=InstrumentationRegistry.getArguments()
    private val shots=JSONArray()
    @Test fun soloPlaybackStaysPausedAfterHomeAndBrightnessReachesZero() {
        var activity:MainActivity?=null
        await("QA activity resumed") {main {activity=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).filterIsInstance<MainActivity>().firstOrNull()};activity!=null}
        val screen=activity!!
        lateinit var model:PlayerModel
        var priorBrightness=-1f
        main {
            model=ViewModelProvider(screen)[PlayerModel::class.java]
            priorBrightness=screen.window.attributes.screenBrightness
            screen.setContent {SyncTheme {androidx.compose.material3.Surface {MobilePlayer(model,true,{}, {}, {}, {}, {})}}}
            model.connect(args.getString("lobby")!!,"Android lifecycle QA","",true,2,false)
        }
        fun playing():Boolean { var value=false;main {value=model.player.isPlaying};return value }
        fun position():Long { var value=0L;main {value=model.player.currentPosition};return value }
        fun brightness():Float { var value=0f;main {value=screen.window.attributes.screenBrightness};return value }
        try {
            await("Solo room ready") {model.state.value.canControl&&model.state.value.members.size==1}
            main {model.direct(args.getString("source")!!,false)}
            await("Media loaded") {model.state.value.loaded&&model.state.value.playable}
            main {if(model.resumeOffer.value>0)model.chooseResume(false);assertTrue(model.togglePlay())}
            await("Decoder playing") {playing()&&position()>900L}
            var width=0
            var height=0
            main {width=screen.window.decorView.width;height=screen.window.decorView.height}
            assertTrue(width>0&&height>0)
            val x=(width*.15).toInt()
            repeat(3) {
                val command="input swipe $x ${(height*.15).toInt()} $x ${(height*.80).toInt()} 500"
                android.os.ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command)).use {it.readBytes()}
            }
            await("Minimum window brightness") {brightness()==0f}
            assertTrue(instrumentation.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_HOME))
            await("Home pauses playback and restores window brightness") {model.state.value.playbackHeld&&!playing()&&brightness()==priorBrightness}
            val stoppedAt=position()
            Thread.sleep(1100)
            assertEquals("Playback time remains fixed on Home",stoppedAt.toDouble(),position().toDouble(),200.0)
            android.os.ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand("am start -n ${app.packageName}/ir.sculkmc.syncplayer.MainActivity")).use {it.readBytes()}
            await("QA activity returned") {var resumed=false;main {resumed=ActivityLifecycleMonitorRegistry.getInstance().getLifecycleStageOf(screen)==Stage.RESUMED};resumed}
            assertTrue(model.state.value.playbackHeld)
            assertFalse(playing())
            await("Minimum brightness restored within the player") {brightness()==0f}
            main {assertTrue(model.togglePlay())}
            await("Play resumes from the previous position") {playing()&&position()>stoppedAt+150}
        } finally {main {model.leave()}}
    }
    @Test fun fullscreenChromeStaysHiddenAfterDisposalAndPlaybackUpdates() {
        var activity:MainActivity?=null
        await("QA activity resumed") {main {activity=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).filterIsInstance<MainActivity>().firstOrNull()};activity!=null}
        val host=activity!!
        lateinit var model:PlayerModel
        main {
            model=ViewModelProvider(host)[PlayerModel::class.java]
            // A real decoder and surface, isolated from room readiness changes.
            // The fixture is served by the test driver's loopback HTTP server.
            model.state.value=model.state.value.copy(loaded=true,playing=true)
            host.setContent {SyncTheme {androidx.compose.material3.Surface {MobilePlayer(model,true,{}, {}, {}, {}, {
                PlayerAction("microphone",tr("toggle_microphone_542e86"),slashed=true){}
                PlayerAction("headphones",tr("deafen_voice")){}
            })}}}
            model.player.setMediaItem(androidx.media3.common.MediaItem.fromUri(args.getString("source")!!))
            model.player.prepare()
            model.player.playWhenReady=true
        }
        compose.mainClock.autoAdvance=false
        compose.mainClock.advanceTimeBy(500)
        await("Real fixture is playing") {var playing=false;main {playing=model.player.isPlaying};playing}
        compose.onNodeWithTag("movieTimeline").assertIsDisplayed()
        repeat(3) {
            compose.mainClock.advanceTimeBy(4000)
            compose.waitForIdle()
            compose.onNodeWithTag("movieTimeline").assertDoesNotExist()
            compose.onNodeWithTag("fullscreenTopBar").assertDoesNotExist()
        }
        shot("chrome-hidden")
        // Buffering and a transient room pause must not reveal hidden chrome.
        main {model.state.value=model.state.value.copy(playing=false)}
        compose.mainClock.advanceTimeBy(500)
        compose.onNodeWithTag("movieTimeline").assertDoesNotExist()
        main {model.state.value=model.state.value.copy(playing=true)}
        compose.onNodeWithTag("playerSurface").performTouchInput {click(center)}
        compose.mainClock.advanceTimeBy(700)
        compose.onNodeWithTag("movieTimeline").assertIsDisplayed()
        compose.onNodeWithTag("fullscreenTopBar").assertIsDisplayed()
        compose.onNodeWithContentDescription(tr("toggle_microphone_542e86")).assertIsDisplayed()
        shot("chrome-shown")
        compose.mainClock.advanceTimeBy(4000)
        compose.waitForIdle()
        compose.onNodeWithTag("movieTimeline").assertDoesNotExist()
        compose.onNodeWithTag("fullscreenTopBar").assertDoesNotExist()
    }
    @Test fun playerLongPressShowsSourceTrackAndSettingsActions() {
        var activity:MainActivity?=null
        await("QA activity resumed") {main {activity=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).filterIsInstance<MainActivity>().firstOrNull()};activity!=null}
        val host=activity!!
        main {
            val model=ViewModelProvider(host)[PlayerModel::class.java]
            model.state.value=model.state.value.copy(connected=true,room="QA")
            host.setContent {SyncTheme {CompositionLocalProvider(LocalUiActionGate provides model.actionGate){SyncApp(model)}}}
        }
        val automation=instrumentation.uiAutomation
        fun find(label:String):android.view.accessibility.AccessibilityNodeInfo? {
            fun visit(node:android.view.accessibility.AccessibilityNodeInfo?):android.view.accessibility.AccessibilityNodeInfo? {
                if(node==null)return null
                if(node.text?.toString()==label||node.contentDescription?.toString()==label)return node
                for(index in 0 until node.childCount)visit(node.getChild(index))?.let {return it}
                return null
            }
            return visit(automation.rootInActiveWindow)
        }
        val prompt=tr("choose_a_local_file_or_video_link_fr_3101b0")
        await("Player visible") {find(prompt)!=null}
        val bounds=android.graphics.Rect().also {find(prompt)!!.getBoundsInScreen(it)}
        val down=SystemClock.uptimeMillis()
        fun touch(action:Int){
            val event=MotionEvent.obtain(down,SystemClock.uptimeMillis(),action,bounds.centerX().toFloat(),bounds.centerY().toFloat(),0).apply {source=InputDevice.SOURCE_TOUCHSCREEN}
            automation.injectInputEvent(event,true);event.recycle()
        }
        touch(MotionEvent.ACTION_DOWN);Thread.sleep(700);touch(MotionEvent.ACTION_UP)
        for(key in listOf("open_local_file_be23a4","open_direct_link_2f6e03","youtube_fb7acc",
            "subtitle_tracks_fff273","audio_tracks_59d03b","subtitle_settings_b3ad33","audio_settings_419a6c","resync_4cfcd6")) {
            await("Player menu shows "+key) {find(tr(key))!=null}
        }
        compose.onNode(hasText(tr("subtitle_tracks_fff273")) and hasAnyAncestor(isPopup())).assertIsNotEnabled()
        compose.onNode(hasText(tr("audio_tracks_59d03b")) and hasAnyAncestor(isPopup())).assertIsNotEnabled()
        compose.onNode(hasText(tr("subtitle_settings_b3ad33")) and hasAnyAncestor(isPopup())).assertIsEnabled()
        compose.onNode(hasText(tr("audio_settings_419a6c")) and hasAnyAncestor(isPopup())).assertIsEnabled()
        assertNull(find(tr("player_more")))
        automation.takeScreenshot().let {bmp->File(app.filesDir,"mobile-source-menu.png").outputStream().use {bmp.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}}
    }
    private fun main(action:()->Unit)=instrumentation.runOnMainSync(action)
    private fun await(label:String,condition:()->Boolean) {
        val end=SystemClock.elapsedRealtime()+25000
        while(!condition()&&SystemClock.elapsedRealtime()<end){compose.mainClock.advanceTimeByFrame();Thread.sleep(60)}
        assertTrue(label,condition())
    }
    private fun shot(name:String,settle:Long=750) {
        if(settle<200)compose.mainClock.advanceTimeByFrame() else compose.waitForIdle()
        Thread.sleep(settle)
        instrumentation.uiAutomation.takeScreenshot().let {bmp->File(app.filesDir,"mobile-$name.png").outputStream().use {bmp.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}}
        shots.put(name)
    }
    private fun back(){instrumentation.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK);Thread.sleep(600)}
    private fun doubleAt(x:Float,y:Float) {
        repeat(2) {
            val down=SystemClock.uptimeMillis()
            for(action in listOf(MotionEvent.ACTION_DOWN,MotionEvent.ACTION_UP)) {
                val event=MotionEvent.obtain(down,SystemClock.uptimeMillis(),action,x,y,0).apply {source=InputDevice.SOURCE_TOUCHSCREEN}
                instrumentation.uiAutomation.injectInputEvent(event,true);event.recycle();Thread.sleep(30)
            }
            Thread.sleep(65)
        }
    }
    private fun pinch(surface:androidx.compose.ui.geometry.Rect) {
        val center=surface.center;val down=SystemClock.uptimeMillis()
        fun event(action:Int,count:Int,spread:Float) {
            val props=Array(count){MotionEvent.PointerProperties().apply {id=it;toolType=MotionEvent.TOOL_TYPE_FINGER}}
            val coords=Array(count){i->MotionEvent.PointerCoords().apply {x=center.x+if(i==0)-spread else spread;y=center.y;pressure=1f;size=1f}}
            val e=MotionEvent.obtain(down,SystemClock.uptimeMillis(),action,count,props,coords,0,0,1f,1f,0,0,InputDevice.SOURCE_TOUCHSCREEN,0)
            instrumentation.uiAutomation.injectInputEvent(e,true);e.recycle();Thread.sleep(20)
        }
        event(MotionEvent.ACTION_DOWN,1,30f);event(MotionEvent.ACTION_POINTER_DOWN or (1 shl MotionEvent.ACTION_POINTER_INDEX_SHIFT),2,30f)
        for(i in 1..12)event(MotionEvent.ACTION_MOVE,2,30f+i*8)
        event(MotionEvent.ACTION_POINTER_UP or (1 shl MotionEvent.ACTION_POINTER_INDEX_SHIFT),2,126f);event(MotionEvent.ACTION_UP,1,126f)
    }
    private fun findFrame(view:View):VideoFrame? {
        if(view is VideoFrame)return view
        if(view is ViewGroup)for(i in 0 until view.childCount)findFrame(view.getChildAt(i))?.let {return it}
        return null
    }
    private fun diagnostics(model:PlayerModel):String {
        var value=""
        main {
            val fields=listOf("identity","sourceReady","published","aligned","prepare","lastReady","manualPause").joinToString {name->
                val field=PlayerModel::class.java.getDeclaredField(name).apply {isAccessible=true};"$name=${field.get(model)}"
            }
            value="$fields; buffer=${model.player.bufferedPosition}/${model.player.duration}, percent=${model.player.bufferedPercentage}, position=${model.player.currentPosition}, engine=${model.player.playbackState}, members=${model.state.value.members.map {it.name+":"+it.ready}}"
        }
        return value
    }
    @Test fun realPlayerPresentationAndGestures() {
        app.filesDir.listFiles()?.filter {it.name.startsWith("mobile-")&&it.extension=="png"||it.name=="qa-mobile-player.json"}?.forEach {it.delete()}
        var activity:MainActivity?=null
        await("QA activity resumed"){main {activity=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).filterIsInstance<MainActivity>().firstOrNull()};activity!=null}
        val hostActivity=activity!!;lateinit var host:PlayerModel;lateinit var guest:PlayerModel
        lateinit var guestView:androidx.media3.ui.PlayerView
        val store=ViewModelStore();var originalOrientation=0;var originalBrightness=-1f
        val audio=app.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val systemBrightness=Settings.System.getInt(app.contentResolver,Settings.System.SCREEN_BRIGHTNESS)
        val brightnessMode=Settings.System.getInt(app.contentResolver,Settings.System.SCREEN_BRIGHTNESS_MODE)
        main {
            host=ViewModelProvider(hostActivity)[PlayerModel::class.java]
            guest=ViewModelProvider(store,ViewModelProvider.AndroidViewModelFactory.getInstance(app))[PlayerModel::class.java]
            // A video-only fixture needs an actual output on both clients;
            // otherwise a headless Media3 instance cannot finish preparation.
            guestView=LayoutInflater.from(hostActivity).inflate(R.layout.player_video_view,null) as androidx.media3.ui.PlayerView
            guestView.player=guest.player;guestView.alpha=.01f;guestView.importantForAccessibility=View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            (hostActivity.window.decorView as ViewGroup).addView(guestView,ViewGroup.LayoutParams(16,16))
            originalOrientation=hostActivity.requestedOrientation;originalBrightness=hostActivity.window.attributes.screenBrightness
            host.setLanguage("en");guest.connect(args.getString("lobby")!!,"Owner QA","",true,2,false)
        }
        try {
            await("Owner connected"){guest.state.value.connected&&guest.state.value.canControl}
            main {
                app.getSharedPreferences("syncplayer",0).edit().remove("roomTickets").commit()
                host.connect(args.getString("lobby")!!,"Player QA",guest.state.value.room,false)
            }
            await("Two real clients joined"){guest.state.value.connected&&host.state.value.members.size==2}
            main {guest.permissions(guest.state.value.members.first {it.id==host.state.value.id},control=true)}
            await("Player granted control"){host.state.value.canControl}
            main {host.direct(args.getString("source")!!,false)}
            try {
                await("Guest received the room link"){guest.state.value.roomLink==args.getString("source")}
            } catch (error: AssertionError) {
                throw AssertionError("Link fixture unavailable: ${host.state.value.error}; ${diagnostics(host)}", error)
            }
            assertFalse(guest.state.value.loaded)
            main {guest.openRoomLink()}
            await("Both clients loaded"){host.state.value.loaded&&guest.state.value.loaded&&host.state.value.playable}
            main {if(host.resumeOffer.value>0)host.chooseResume(false);host.togglePlay()};await("Shared play"){host.state.value.playing&&guest.state.value.playing}
            Thread.sleep(600);main {host.togglePlay()};await("Shared pause"){!host.state.value.playing&&!guest.state.value.playing}
            main {guest.setForeground(false)}
            Thread.sleep(550)
            main {host.togglePlay()}
            await("Background guest stays ready without playing"){host.state.value.playable&&host.state.value.playing&&guest.state.value.playbackHeld&&!guest.state.value.playing}
            Thread.sleep(1000)
            main {guest.setForeground(true)}
            assertTrue(guest.state.value.playable)
            assertFalse(guest.state.value.playing)
            main {assertTrue(guest.togglePlay())}
            await("Guest explicitly rejoins playback"){guest.state.value.playing}
            main {host.togglePlay()}
            await("Both clients pause on command"){!host.state.value.playing&&!guest.state.value.playing}
            fun openPlaybackMenu() {
                compose.onNodeWithTag("playerSurface").performTouchInput {longClick()}
            }
            fun popupItem(key:String)=compose.onNode(hasText(tr(key)) and hasAnyAncestor(isPopup()))
            val alternateAudio=host.state.value.audioTracks.withIndex().first { !it.value.selected }
            openPlaybackMenu()
            popupItem("audio_tracks_59d03b").performScrollTo().performClick()
            compose.onNode(hasText(tr("audio_track_5bec1e")+(alternateAudio.index+1)+" · "+alternateAudio.value.label)
                and hasAnyAncestor(isPopup())).performClick()
            await("Quick access selects an actual audio track") {
                host.state.value.audioTracks.any {it.group==alternateAudio.value.group&&it.index==alternateAudio.value.index&&it.selected}
            }
            openPlaybackMenu()
            popupItem("subtitle_tracks_fff273").performScrollTo().performClick()
            popupItem("subtitles_off_6a5216").assertIsDisplayed()
            popupItem("player_menu_back").performClick()
            val savedCaptionStyle=host.captionStyle.value
            try {
                popupItem("subtitle_settings_b3ad33").performScrollTo().performClick()
                compose.onNodeWithText(tr("reset_appearance_54ba48")).performScrollTo().performClick()
                assertEquals(0xFF8080FF.toInt(),host.captionStyle.value.color)
                assertEquals("lalezar",host.captionStyle.value.font)
                assertEquals(2f,host.captionStyle.value.outline,0f)
                assertEquals(3f,host.captionStyle.value.shadow,0f)
                compose.onNodeWithText(tr("caption_purple")).performScrollTo().performClick()
                compose.onNode(hasText(tr("white_3495e7")) and hasAnyAncestor(isPopup())).performClick()
                assertEquals(android.graphics.Color.WHITE,host.captionStyle.value.color)
                compose.onNodeWithText(tr("white_3495e7")).performClick()
                compose.onNode(hasText(tr("yellow_19dd83")) and hasAnyAncestor(isPopup())).performClick()
                assertEquals(android.graphics.Color.YELLOW,host.captionStyle.value.color)
                compose.onNodeWithText(tr("yellow_19dd83")).performClick()
                compose.onNode(hasText(tr("caption_custom_color")) and hasAnyAncestor(isPopup())).performClick()
                compose.onNode(hasSetTextAction()).performTextReplacement("#52C1FE")
                compose.onNodeWithText(tr("apply_31e392")).performClick()
                assertEquals(0xFF52C1FE.toInt(),host.captionStyle.value.color)
                assertEquals(0xFF52C1FE.toInt(),app.getSharedPreferences("syncplayer",0).getInt("caption.color",0))
                assertEquals(2f,host.captionStyle.value.outline,0f)
                assertEquals(3f,host.captionStyle.value.shadow,0f)
                compose.onNodeWithText(tr("reset_appearance_54ba48")).performScrollTo().performClick()
                back()
                main {host.cues.value=listOf(Cue.Builder().setText("سلام، این یک زیرنویس آزمایشی است").build())}
                shot("caption-purple")
            } finally {
                main {host.setCaptionStyle(savedCaptionStyle)}
            }
            val styleBeforeDrag=host.captionStyle.value
            main {
                host.setCaptionStyle(styleBeforeDrag.copy(x=.5f,y=.96f,original=false))
                host.cues.value=listOf(Cue.Builder().setText("Drag this subtitle").build())
            }
            fun openCaptionDrag(){
                compose.onNodeWithContentDescription(tr("subtitle_tracks_fff273")).performClick()
                compose.onNode(hasText(tr("subtitle_settings_b3ad33")) and hasAnyAncestor(isPopup())).performClick()
                compose.onNodeWithText(tr("move_subtitle_touch")).performClick()
                compose.onNodeWithText(tr("subtitle_drag_hint")).assertIsDisplayed()
            }
            fun dragCaption(){
                var start=Offset.Zero
                main {
                    val view=findFrame(hostActivity.window.decorView)!!.captions
                    val x=view.width*.5f
                    val hit=(0 until view.height).lastOrNull {view.dragAnchor(Offset(x,it.toFloat()))!=null}
                    assertNotNull("Rendered caption target exists",hit)
                    start=Offset(x,hit!!.toFloat()-8f)
                }
                compose.onNodeWithTag("videoViewport").performTouchInput {
                    swipe(start,start+Offset(width*.16f,-height*.35f),500)
                }
                compose.waitForIdle()
                var draft=CaptionStyle()
                main {draft=findFrame(hostActivity.window.decorView)!!.captions.style}
                assertTrue("Caption moved in both axes: $draft",draft.x>.57f&&draft.y<.80f)
            }
            openCaptionDrag();dragCaption()
            compose.onNodeWithText(tr("cancel_19766e")).performClick()
            assertEquals(.96f,host.captionStyle.value.y)
            openCaptionDrag();dragCaption()
            compose.onNodeWithText(tr("save_changes_dd0ae7")).performClick()
            val moved=host.captionStyle.value
            assertTrue(moved.x>.57f&&moved.y<.80f)
            assertEquals(moved.y,app.getSharedPreferences("syncplayer",0).getFloat("caption.y",0f))
            main {host.setCaptionStyle(styleBeforeDrag)}
            val originalRoom=host.state.value.room
            val originalMember=host.state.value.id
            var originalItem:androidx.media3.common.MediaItem?=null
            main {
                originalItem=host.player.currentMediaItem
                val socket=PlayerModel::class.java.getDeclaredField("socket").apply {isAccessible=true}.get(host) as okhttp3.WebSocket
                socket.cancel()
            }
            await("Connection loss retains open room"){!host.state.value.connected&&host.state.value.room==originalRoom}
            await("Reconnect republishes the loaded movie"){host.state.value.connected&&host.state.value.playable&&guest.state.value.playable}
            assertEquals(originalMember,host.state.value.id)
            main {
                assertEquals(originalItem,host.player.currentMediaItem)
                val oldPosition=host.state.value.position
                host.control("seek",13.0,true)
                assertEquals(13.0,host.state.value.pendingSeek!!,0.001)
                assertEquals(oldPosition,host.state.value.position,0.001)
            }
            await("Both clients reach the bookmark"){abs(host.state.value.position-13)<.4&&abs(guest.state.value.position-13)<.4}
            await("Timeline returns to actual position after the seek settles"){host.state.value.pendingSeek==null}
            val originalStyle=host.captionStyle.value
            main {
                host.setCaptionStyle(originalStyle.copy(color=android.graphics.Color.YELLOW,size=55f,y=.8f))
                host.direct(args.getString("source")!!,false)
            }
            try {await("Reload offers the saved position"){host.resumeOffer.value in 12600..13400}}
            catch(error:AssertionError){throw AssertionError("Resume offer=${host.resumeOffer.value}, control=${host.state.value.canControl}, loaded=${host.state.value.loaded}, duration=${host.state.value.duration}, position=${host.state.value.position}",error)}
            main {host.chooseResume(true)}
            await("Room resumes the saved position"){host.state.value.playable&&abs(host.state.value.position-13)<.4&&abs(guest.state.value.position-13)<.4&&host.resumeOffer.value==0L}
            main {
                assertEquals(55f,host.captionStyle.value.size)
                assertEquals(.8f,host.captionStyle.value.y)
                assertEquals(android.graphics.Color.YELLOW,host.captionStyle.value.color)
                host.setCaptionStyle(originalStyle);host.control("seek",0.0,true)
            }
            await("Both clients return to start"){host.state.value.playable&&host.state.value.position<.4&&guest.state.value.position<.4}
            val center=compose.onNodeWithTag("playerSurface").fetchSemanticsNode().boundsInWindow.center
            Thread.sleep(550)
            doubleAt(center.x,center.y)
            await("Center double tap plays on both clients"){host.state.value.playing&&guest.state.value.playing}
            shot("center-play",50)
            Thread.sleep(550)
            doubleAt(center.x,center.y)
            await("Center double tap pauses on both clients"){!host.state.value.playing&&!guest.state.value.playing}
            shot("center-pause",50)
            // A paused still image hid transition regressions in the old suite.
            // Keep the decoder running while rotating and leaving fullscreen.
            compose.mainClock.autoAdvance=false
            for(language in listOf("fa","en")) {
                main {host.setLanguage(language)};compose.mainClock.advanceTimeBy(300);compose.waitForIdle()
                val before=compose.onNodeWithTag("videoViewport").fetchSemanticsNode().boundsInWindow
                main {host.control("seek",0.0)}
                await("Prepare playing transition from start"){host.state.value.position<1&&host.state.value.playable}
                Thread.sleep(550)
                compose.onNodeWithContentDescription(tr("play_pause_d42bcb")).performTouchInput {click()}
                await("Visible play button starts both clients"){host.state.value.playing&&guest.state.value.playing}
                compose.mainClock.advanceTimeBy(100)
                val startPosition=host.state.value.position
                compose.onNodeWithContentDescription(tr("fullscreen_c461db")).performTouchInput {click()}
                compose.mainClock.advanceTimeBy(300)
                compose.onNodeWithContentDescription(tr("player_rotate")).performTouchInput {click()}
                await("Playing landscape"){hostActivity.resources.configuration.orientation==Configuration.ORIENTATION_LANDSCAPE}
                Thread.sleep(900);compose.mainClock.advanceTimeBy(500);shot("$language-playing-landscape")
                if(language=="fa") {
                    compose.mainClock.advanceTimeBy(3500)
                    compose.onNodeWithTag("movieTimeline").assertDoesNotExist()
                    compose.onNodeWithTag("playerSurface").performTouchInput {click(center)}
                    compose.mainClock.advanceTimeBy(190)
                    compose.onNodeWithTag("movieTimeline").assertIsDisplayed()
                    compose.onNodeWithTag("fullscreenTopBar").assertIsDisplayed()
                }
                val movingSurface=compose.onNodeWithTag("playerSurface").fetchSemanticsNode().boundsInWindow
                doubleAt(movingSurface.left+movingSurface.width*.85f,movingSurface.center.y)
                await("Double tap seeks and resumes while playing"){host.state.value.position>9&&guest.state.value.position>9&&host.state.value.playing}
                compose.mainClock.advanceTimeBy(200)
                compose.onNodeWithTag("movieTimeline").performTouchInput {swipe(Offset(width*.3f,height/2f),Offset(width*.55f,height/2f),350)}
                await("Timeline drag seeks both playing clients"){host.state.value.position>23&&guest.state.value.position>23&&host.state.value.playing}
                compose.mainClock.advanceTimeBy(200)
                // The player popup stays available beyond chrome auto-hide.
                compose.onNodeWithTag("playerSurface").performTouchInput {longClick(Offset(width*.48f,height*.4f))}
                compose.mainClock.advanceTimeBy(300)
                Thread.sleep(3500);compose.mainClock.advanceTimeBy(3500);compose.waitForIdle()
                compose.onNode(hasText(tr("open_local_file_be23a4")) and hasAnyAncestor(isPopup())).assertIsDisplayed()
                compose.onNode(hasText(tr("resync_4cfcd6")) and hasAnyAncestor(isPopup())).assertExists()
                back()
                if(compose.onAllNodesWithContentDescription(tr("fullscreen_c461db")).fetchSemanticsNodes().isEmpty()) {
                    compose.onNodeWithTag("playerSurface").performTouchInput {click()}
                    compose.mainClock.advanceTimeBy(700)
                    compose.waitForIdle()
                }
                compose.onNodeWithContentDescription(tr("fullscreen_c461db")).performTouchInput {click()}
                await("Exit restores portrait"){hostActivity.resources.configuration.orientation==Configuration.ORIENTATION_PORTRAIT}
                compose.mainClock.advanceTimeBy(500);compose.waitForIdle();Thread.sleep(750);shot("$language-playing-exit")
                val after=compose.onNodeWithTag("videoViewport").fetchSemanticsNode().boundsInWindow
                assertEquals("No horizontal shift on exit",before.left,after.left,1f)
                assertEquals("Same video width on exit",before.width,after.width,1f)
                assertEquals("Same video top on exit",before.top,after.top,1f)
                main {
                    val frame=findFrame(hostActivity.window.decorView)!!
                    val actual=IntArray(2);frame.getLocationOnScreen(actual)
                    assertEquals("Native video aligns with Compose after rotation",after.left,actual[0].toFloat(),1f)
                    assertEquals("Native video stays centered",frame.width/2f,(frame.movie.left+frame.movie.right)/2f,1f)
                }
                assertTrue("Playback advances through presentation changes",host.state.value.position>startPosition+2)
                compose.onNodeWithContentDescription(tr("play_pause_d42bcb")).performTouchInput {click()}
                await("Visible pause button stops both clients"){!host.state.value.playing&&!guest.state.value.playing}
            }
            compose.mainClock.autoAdvance=true
            main {host.control("seek",0.0)}
            await("Reset timeline for seek tests"){host.state.value.position<1&&guest.state.value.position<1&&host.state.value.playable}
            val surface=compose.onNodeWithTag("playerSurface").fetchSemanticsNode().boundsInWindow
            val dock=compose.onNodeWithTag("playbackControls").fetchSemanticsNode().boundsInWindow
            assertTrue("Portrait controls below picture",dock.top>=surface.bottom-1)
            val row=compose.onNodeWithTag("transportRow").fetchSemanticsNode().boundsInWindow
            for(key in listOf("back_10_seconds_b07313","play_pause_d42bcb","forward_10_seconds_26551d","player_volume","fullscreen_c461db")) {
                val b=compose.onNodeWithContentDescription(tr(key)).fetchSemanticsNode().boundsInWindow
                assertTrue("Single control row: $key",abs(b.center.y-row.center.y)<3)
            }
            doubleAt(surface.left+surface.width*.86f,surface.center.y)
            shot("en-seek-feedback",120)
            await("Seek reached both clients"){host.state.value.position>9&&guest.state.value.position>9}
            shot("en-portrait-seek")
            Thread.sleep(550);doubleAt(surface.left+surface.width*.14f,surface.center.y)
            await("Back seek reached both clients"){host.state.value.position<2&&guest.state.value.position<2}
            val old=host.state.value.position
            main {guest.permissions(guest.state.value.members.first {it.id==host.state.value.id},control=false)}
            await("Server revoked control"){!host.state.value.canControl}
            Thread.sleep(550);doubleAt(surface.left+surface.width*.86f,surface.center.y);Thread.sleep(700)
            assertEquals("Spectator gesture cannot seek",old,host.state.value.position,.5)
            main {guest.permissions(guest.state.value.members.first {it.id==host.state.value.id},control=true)}
            await("Server restored control"){host.state.value.canControl}
            compose.onNodeWithContentDescription(tr("player_volume")).performClick()
            compose.onNodeWithContentDescription(tr("mute_unmute_movie_m_890e99")).performClick()
            assertTrue(host.state.value.movieMuted)
            val remembered=host.state.value.volume
            compose.waitForIdle()
            assertEquals(0f,compose.onNodeWithTag("movieVolumeSlider").fetchSemanticsNode().config[androidx.compose.ui.semantics.SemanticsProperties.ProgressBarRangeInfo].current,0f)
            Thread.sleep(550);compose.onNodeWithContentDescription(tr("mute_unmute_movie_m_890e99")).performClick()
            assertEquals(remembered,host.state.value.volume,0f);back()
            compose.onNodeWithContentDescription(tr("audio_tracks_59d03b")).performClick()
            assertTrue(host.state.value.audioTracks.size>=2)
            val audioIndex=host.state.value.audioTracks.indexOfFirst {!it.selected}
            val selectedAudio=host.state.value.audioTracks[audioIndex]
            val audioLabel=tr("audio_track_5bec1e")+(audioIndex+1)+" · "+selectedAudio.label
            compose.onNodeWithText(audioLabel,substring=true).assertIsDisplayed();shot("en-audio-tracks")
            compose.onNodeWithText(audioLabel,substring=true).performClick()
            await("Audio selection applied"){host.state.value.audioTracks.any {it.group==selectedAudio.group&&it.index==selectedAudio.index&&it.selected}}
            compose.onNodeWithContentDescription(tr("subtitle_tracks_fff273")).performClick()
            compose.onNode(hasText(tr("external_subtitle_d5b32b")) and hasAnyAncestor(isPopup())).assertIsDisplayed()
            compose.onNode(hasText(tr("subtitle_settings_b3ad33")) and hasAnyAncestor(isPopup())).performClick()
            compose.onNodeWithText(tr("subtitles_0ee695")).assertIsDisplayed();shot("en-caption-settings");back()
            val subtitle=File(app.filesDir,"qa-player.srt").apply {writeText("1\n00:00:00,000 --> 00:00:44,000\nExternal caption stays ready after pause\n")}
            main {host.subtitle(android.net.Uri.fromFile(subtitle))}
            await("External subtitle prepares after a manual pause"){var ready=false;main {ready=host.player.playbackState==androidx.media3.common.Player.STATE_READY};ready&&host.state.value.subtitles.isNotEmpty()&&host.state.value.playable}
            for(language in listOf("en","fa")) {
                main {host.setLanguage(language)};Thread.sleep(600)
                shot("$language-portrait")
                compose.onNodeWithContentDescription(tr("fullscreen_c461db")).performClick();Thread.sleep(700)
                compose.onNodeWithContentDescription(tr("player_rotate")).performClick()
                await("Manual landscape despite system lock"){hostActivity.resources.configuration.orientation==Configuration.ORIENTATION_LANDSCAPE}
                Thread.sleep(750)
                shot("$language-landscape")
                compose.onNodeWithContentDescription(tr("player_fill")).performClick();Thread.sleep(600)
                shot("$language-fill")
                var fitted=1f
                main {fitted=findFrame(hostActivity.window.decorView)!!.zoom}
                assertTrue("Fill zooms: $fitted",fitted>1f)
                compose.onNodeWithContentDescription(tr("player_fit")).performClick();Thread.sleep(600)
                val fullSurface=compose.onNodeWithTag("playerSurface").fetchSemanticsNode().boundsInWindow
                val systemVolume=audio.getStreamVolume(AudioManager.STREAM_MUSIC)
                main {host.setVolume(.4f)}
                compose.onNodeWithTag("playerSurface").performTouchInput {swipe(Offset(width*.87f,height*.55f),Offset(width*.87f,height*.25f),500)}
                await("Right swipe adjusts only movie volume"){host.state.value.volume>.55f}
                assertEquals(systemVolume,audio.getStreamVolume(AudioManager.STREAM_MUSIC))
                shot("$language-volume")
                compose.onNodeWithTag("playerSurface").performTouchInput {swipe(Offset(width*.12f,height*.55f),Offset(width*.12f,height*.25f),500)}
                assertTrue(hostActivity.window.attributes.screenBrightness in 0f..1f)
                assertEquals(brightnessMode,Settings.System.getInt(app.contentResolver,Settings.System.SCREEN_BRIGHTNESS_MODE))
                // Adaptive brightness may change its own level while we test.
                if(brightnessMode==0)assertEquals(systemBrightness,Settings.System.getInt(app.contentResolver,Settings.System.SCREEN_BRIGHTNESS))
                shot("$language-brightness")
                pinch(fullSurface);compose.waitForIdle();Thread.sleep(650)
                shot("$language-pinch")
                main {val z=findFrame(hostActivity.window.decorView)!!.zoom;assertTrue("Pinch changes movie geometry: $z",z>1.3f)}
                if(language=="en") {
                    File(app.filesDir,"qa-hold-background").writeText("1")
                    assertTrue(instrumentation.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_HOME))
                    await("Background restores window brightness"){var current=0f;main {current=hostActivity.window.attributes.screenBrightness};current==originalBrightness}
                    File(app.filesDir,"qa-hold-background").delete()
                    android.os.ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand("am start -n ${app.packageName}/ir.sculkmc.syncplayer.MainActivity")).use {it.readBytes()}
                    await("QA app resumes"){var resumed=false;main {resumed=ActivityLifecycleMonitorRegistry.getInstance().getLifecycleStageOf(hostActivity)==Stage.RESUMED};resumed}
                    compose.waitForIdle()
                    assertTrue(hostActivity.window.attributes.screenBrightness in 0f..1f)
                    main {assertTrue(host.togglePlay())}
                    if(compose.onAllNodesWithContentDescription(tr("player_rotate")).fetchSemanticsNodes().isEmpty()) {
                        compose.onNodeWithTag("playerSurface").performTouchInput {click()};compose.waitForIdle()
                    }
                    shot("en-resumed")
                }
                compose.onNodeWithContentDescription(tr("player_fit")).performClick();Thread.sleep(550)
                compose.onNodeWithContentDescription(tr("player_rotate")).performClick()
                await("Manual portrait fullscreen"){hostActivity.resources.configuration.orientation==Configuration.ORIENTATION_PORTRAIT}
                shot("$language-portrait-full")
                compose.onNodeWithContentDescription(tr("fullscreen_c461db")).performClick();compose.waitForIdle();Thread.sleep(650)
                assertEquals(originalBrightness,hostActivity.window.attributes.screenBrightness,0f)
                assertEquals(originalOrientation,hostActivity.requestedOrientation)
            }
            // Real decoder geometry, including black bars encoded into the file.
            for(key in listOf("wide","portrait","barred")) {
                main {host.cues.value=emptyList();host.direct(args.getString(key)!!,false)}
                await("Guest received $key"){guest.state.value.roomLink==args.getString(key)}
                main {guest.openRoomLink()}
                val expected=when(key){"wide"->640f/268;"portrait"->270f/480;else->16f/9}
                try {await("Decode $key"){host.state.value.loaded&&host.state.value.playable&&abs(host.state.value.videoAspect-expected)<.02f&&abs(guest.state.value.videoAspect-expected)<.02f}}
                catch(error:AssertionError) {
                    throw AssertionError("Decode $key: host ${diagnostics(host)}; guest ${diagnostics(guest)}",error)
                }
                main {host.setCaptionOrder("standard");host.cues.value=listOf(Cue.Builder().setText("زیرنویس آزمایشی · Sync Player\nThe whole caption stays visible").build())}
                Thread.sleep(650);shot("source-$key")
                main {
                    val frame=findFrame(hostActivity.window.decorView)!!
                    assertTrue(frame.movie.width<=frame.width+2&&frame.movie.height<=frame.height+2)
                    assertEquals(host.state.value.videoAspect,frame.movie.width.toFloat()/frame.movie.height,.03f)
                }
            }
            compose.onNodeWithContentDescription(tr("fullscreen_c461db")).performClick();compose.waitForIdle()
            compose.onNodeWithContentDescription(tr("player_rotate")).performClick()
            await("Barred source landscape"){hostActivity.resources.configuration.orientation==Configuration.ORIENTATION_LANDSCAPE}
            // Configuration changes precede the physical rotation animation.
            // Inject screen coordinates only once that animation has settled.
            Thread.sleep(750);compose.waitForIdle();pinch(compose.onNodeWithTag("playerSurface").fetchSemanticsNode().boundsInWindow)
            shot("barred-zoom-captions")
            main {assertTrue("Encoded black bars can be cropped",findFrame(hostActivity.window.decorView)!!.zoom>1.3f)}
            back();compose.waitForIdle()
            compose.onNodeWithContentDescription(tr("open_menu_b40b37")).performClick();Thread.sleep(650);shot("fa-drawer");back()
            compose.onNodeWithContentDescription(tr("room_members_and_chat_fda570")).performClick()
            compose.onNodeWithText(tr("chat_460b3a")).performClick()
            val placeholder=mutableListOf<androidx.compose.ui.text.TextLayoutResult>()
            compose.onNodeWithText(tr("your_message_46cc92"),useUnmergedTree=true).performSemanticsAction(androidx.compose.ui.semantics.SemanticsActions.GetTextLayoutResult){it(placeholder)}
            assertEquals("Chat hint stays on one line",1,placeholder.single().lineCount)
            compose.onNodeWithTag("chatInput").performClick().performTextInput("سلام، تصویر و کنترل‌ها مرتبن")
            shot("fa-chat-keyboard")
            compose.onNodeWithContentDescription(tr("send_message_93a26b")).performClick()
            await("Chat reaches guest"){guest.state.value.chat.any {it.text.contains("کنترل‌ها")}}
            main {hostActivity.setContent {SyncTheme {CompositionLocalProvider(LocalUiActionGate provides host.actionGate){Box(Modifier.width(320.dp)){SyncApp(host)}}}}}
            compose.waitForIdle();shot("fa-320dp")
            assertTrue("Narrow screen combines track buttons",compose.onAllNodesWithContentDescription(tr("audio_tracks_59d03b")).fetchSemanticsNodes().isEmpty())
            compose.onNodeWithContentDescription(tr("subtitle_tracks_fff273")).performClick()
            compose.onNodeWithText(tr("audio_tracks_59d03b")).assertIsDisplayed();back()
            main {host.notices.value=emptyList();repeat(6){host.control("seek",1.0)}}
            await("First discrete seek reaches other client"){abs(guest.state.value.position-1)<.4&&host.state.value.playable}
            assertTrue("Frequent seeks do not trigger a warning",host.notices.value.isEmpty())
            main {host.control("seek",8.0)}
            await("Subsequent discrete seek reaches guest"){abs(guest.state.value.position-8)<.4}
            main {repeat(17){host.actionGate.allow("request:directory")}}
            assertEquals(tr("action_cooldown"),host.notices.value.single().message)
            main {host.control("seek",3.0,continuous=true)}
            await("Timeline stays responsive during a directory request burst"){abs(guest.state.value.position-3)<.4&&host.state.value.playable}
            val noticeId=host.notices.value.single().id
            repeat(10) {
                val language=host.state.value.language
                compose.onNodeWithContentDescription(tr("switch_language")).performTouchInput {click()}
                compose.waitForIdle()
                assertNotEquals("Local language click is never throttled",language,host.state.value.language)
            }
            assertTrue("Local controls never create cooldown notices",host.notices.value.all {it.id==noticeId})
            assertTrue(host.voice.muted&&guest.voice.muted)
            File(app.filesDir,"qa-mobile-player.json").writeText(JSONObject().put("passed",true).put("physical_device",true).put("two_client_play_pause_seek",true).put("playing_fullscreen_rotation_exit_both_languages",true).put("no_horizontal_or_vertical_shift_after_exit",true).put("playing_timeline_drag_and_double_tap",true).put("quick_single_tap_reveals_controls",true).put("background_guest_pauses_and_can_rejoin",true).put("more_menu_survives_autohide",true).put("external_subtitle_after_pause",true).put("drag_subtitle_and_persist",true).put("local_controls_unlimited",true).put("server_requests_rate_limited",true).put("continuous_input_exempt",true).put("spectator_seek_blocked",true).put("one_control_row",true).put("movie_volume_only",true).put("window_brightness_only",true).put("rotation_lock_respected",true).put("pinch_and_fill",true).put("mute_restores_volume",true).put("microphone_opened",false).put("screenshots",shots).toString())
        }finally {File(app.filesDir,"qa-hold-background").delete();main {guestView.player=null;(guestView.parent as? ViewGroup)?.removeView(guestView);host.leave();guest.leave();store.clear()}}
    }
}
