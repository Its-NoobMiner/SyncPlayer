package ir.sculkmc.syncplayer

import android.app.Application
import android.content.Context
import android.net.Uri
import android.os.SystemClock
import android.widget.LinearLayout
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.media3.common.C
import androidx.media3.ui.PlayerView
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.doubleClick
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.isPopup
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.printToString
import org.json.JSONObject
import org.junit.*
import org.junit.Assert.*
import org.junit.runners.MethodSorters
import org.junit.runner.RunWith
import java.io.File
import kotlin.math.*

@RunWith(AndroidJUnit4::class)
@FixMethodOrder(MethodSorters.NAME_ASCENDING)
@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
class InteropTest {
    @get:Rule val compose=createEmptyComposeRule()
    private val app=ApplicationProvider.getApplicationContext<Application>()
    private val args=InstrumentationRegistry.getArguments()
    private fun main(action:()->Unit)=InstrumentationRegistry.getInstrumentation().runOnMainSync(action)
    private fun await(seconds:Int=45,condition:()->Boolean) {
        val until=SystemClock.elapsedRealtime()+seconds*1000
        while(!condition()&&SystemClock.elapsedRealtime()<until)Thread.sleep(50)
        assertTrue("Android condition timed out",condition())
    }
    private fun report(name:String,data:JSONObject) {
        File(app.filesDir,"qa-$name.json").writeText(data.put("passed",true).toString())
    }
    private fun models(count:Int,scenario:ActivityScenario<MainActivity>,store:ViewModelStore):List<PlayerModel> {
        val result=mutableListOf<PlayerModel>()
        scenario.onActivity {activity->
            val row=LinearLayout(activity);row.orientation=LinearLayout.HORIZONTAL
            repeat(count){index->
                val model=ViewModelProvider(store,ViewModelProvider.AndroidViewModelFactory.getInstance(app)).get("client-$index",PlayerModel::class.java)
                result+=model
                row.addView(PlayerView(activity).apply {player=model.player;useController=false},LinearLayout.LayoutParams(0,-1,1f))
            }
            activity.setContentView(row)
        }
        return result
    }
    @Test fun b_windowsAndroidHybrid() {
        Assume.assumeTrue(args.containsKey("ws"))
        val store=ViewModelStore()
        ActivityScenario.launch(MainActivity::class.java).use {scenario->
            val model=models(1,scenario,store).single()
            try {
                main {model.connect(args.getString("ws")!!,"Android QA",args.getString("room")!!,false)}
                await {model.state.value.connected&&model.state.value.hybrid}
                val trio=args.getString("trio")=="1"
                val platformClients=if(trio)listOf("android","web","windows") else listOf("android","windows")
                await {model.state.value.members.map {it.client}.sorted()==platformClients}
                main {model.direct(args.getString("source")!!,true)}
                await {model.state.value.loaded&&model.state.value.playable}
                assertTrue(model.state.value.error.isEmpty());assertTrue(model.voice.muted)
                main {model.chat("QA:play")}
                await {model.state.value.playing&&model.state.value.position>1}
                main {model.chat("QA:seek")}
                var lastLog=0L
                await {if(SystemClock.elapsedRealtime()-lastLog>1000){lastLog=SystemClock.elapsedRealtime();android.util.Log.i("SyncPlayerQA","SEEK "+model.state.value.toString())};model.state.value.playing&&model.state.value.position in 11.9..20.0}
                await {model.state.value.audioTracks.size>=2}
                val choice=model.state.value.audioTracks.last()
                main {model.selectTrack(choice,C.TRACK_TYPE_AUDIO)}
                await {model.state.value.audioTracks.any {it.group==choice.group&&it.index==choice.index&&it.selected}}
                main {model.chat("QA:pause")}
                await {!model.state.value.playing&&model.state.value.playable}
                var mediaId:String?=null;main {mediaId=model.player.currentMediaItem?.mediaId}
                main {model.chat("QA:resume")}
                await {model.state.value.playing}
                main {assertEquals(mediaId,model.player.currentMediaItem?.mediaId)}
                val drifts=mutableListOf<Double>()
                repeat(30){Thread.sleep(100);drifts+=abs(model.state.value.drift)}
                assertTrue(drifts.sorted()[28]<500)
                val movie=File(app.cacheDir,"renamed-local-movie.mp4")
                java.net.URL(args.getString("source")!!).openStream().use {input->movie.outputStream().use {input.copyTo(it)}}
                main {model.openFile(Uri.fromFile(movie),true)}
                await {model.state.value.mode=="local"&&model.state.value.loaded&&model.state.value.playable&&model.state.value.playing}
                val srt=File(app.cacheDir,"mixed.srt")
                srt.writeText("1\n00:00:00,000 --> 00:00:44,000\nÙ¾Ø³ ØªÙˆ Ù…Ø£Ù…ÙˆØ± FBI Ù†ÛŒØ³ØªÛŒØŸ\n")
                main {model.subtitle(Uri.fromFile(srt))}
                await {model.state.value.subtitles.isNotEmpty()&&model.state.value.loaded&&model.state.value.playable}
                report("windows",JSONObject().put("drift_median_ms",drifts.sorted()[15]).put("drift_p95_ms",drifts.sorted()[28]).put("track_selection",true).put("pause_preserved_media",true).put("personal_local_file",true).put("external_subtitle",true))
                if(trio){
                    main {model.chat("QA:trio-done")}
                    await {model.state.value.chat.any {it.text=="QA:trio-done"}}
                }
            }finally {main {store.clear()}}
        }
    }
    @Test fun c_twoAndroidPlayers() {
        Assume.assumeTrue(args.containsKey("ws"))
        val store=ViewModelStore()
        ActivityScenario.launch(MainActivity::class.java).use {scenario->
            val clients=models(2,scenario,store)
            try {
                main {clients.forEachIndexed {i,c->
                    // Each model stands for an independent installation in this shared emulator.
                    app.getSharedPreferences("syncplayer",0).edit().remove("roomTickets").commit()
                    c.connect(args.getString("ws")!!,"Android ${i+1}",args.getString("room")!!,false)}}
                await {clients.all {it.state.value.connected&&it.state.value.hybrid}}
                main {clients.forEach {it.direct(args.getString("source")!!,true)}}
                await {clients.all {it.state.value.loaded&&it.state.value.playable}}
                main {clients[0].chat("QA:twoplay")}
                await {clients.all {it.state.value.playing&&it.state.value.position>1}}
                val errors=mutableListOf<Double>()
                repeat(30){Thread.sleep(100);errors+=abs(clients[0].state.value.position-clients[1].state.value.position)*1000}
                report("android",JSONObject().put("pair_median_ms",errors.sorted()[15]).put("pair_p95_ms",errors.sorted()[28]).put("players",2))
                assertTrue(errors.sorted()[28]<500)
                assertTrue(clients.all {it.voice.muted})
            }finally {main {store.clear()}}
        }
    }
    @Test fun d_platformLabelsInActualComposeRoom() {
        Assume.assumeTrue(args.containsKey("ws"))
        ActivityScenario.launch(MainActivity::class.java).use {scenario->
            lateinit var model:PlayerModel
            scenario.onActivity {activity->model=ViewModelProvider(activity)[PlayerModel::class.java]}
            try {
                main {model.connect(args.getString("ws")!!,"Android Platform UI",args.getString("room")!!,false)}
                await {model.state.value.members.any {it.client=="windows"}&&model.state.value.members.any {it.client=="android"}}
                main {
                    val movieVolume=model.player.volume;val muted=model.voice.muted
                    model.toggleDeafen();assertTrue(model.state.value.deafened&&model.voice.deafened)
                    assertEquals(movieVolume,model.player.volume);assertEquals(muted,model.voice.muted)
                    model.toggleDeafen();assertFalse(model.state.value.deafened||model.voice.deafened)
                    model.setLanguage("fa");assertEquals("fa",model.state.value.language)
                    model.setLanguage("en");assertEquals("en",app.getSharedPreferences("syncplayer",0).getString("language",""))
                    model.saveName("Persistent draft")
                    val vault=RoomTickets(app);vault.save("wss://qa.invalid","QA","private-test-ticket")
                    assertEquals("private-test-ticket",RoomTickets(app).get("wss://qa.invalid","QA"))
                    assertFalse(app.getSharedPreferences("syncplayer",0).getString("roomTickets","")!!.contains("private-test-ticket"))
                }
                assertEquals("Persistent draft",app.getSharedPreferences("syncplayer",0).getString("name",""))
                compose.onNodeWithContentDescription("Open menu").performClick()
                compose.onNodeWithText("Subtitle settings").assertIsDisplayed()
                compose.onNodeWithText("Audio settings").assertIsDisplayed()
                InstrumentationRegistry.getInstrumentation().uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)
                compose.waitUntil(5000){compose.onNodeWithText("Subtitle settings").fetchSemanticsNode().boundsInRoot.right<=0f}
                compose.onNodeWithContentDescription("Open menu").performClick()
                compose.onNodeWithText("Subtitle settings").performClick()
                compose.onNodeWithText("Subtitle font").assertIsDisplayed()
                compose.onNodeWithText("Subtitle color").assertIsDisplayed()
                compose.onNodeWithText("Subtitle size").assertIsDisplayed()
                compose.onNodeWithText("Lalezar-Regular.ttf").performClick()
                compose.onNodeWithText("Vazirmatn").performClick()
                assertEquals("vazirmatn",model.captionStyle.value.font)
                compose.onNodeWithText("Vazirmatn").performClick()
                compose.onAllNodesWithText("Lalezar-Regular.ttf").fetchSemanticsNodes().let {assertTrue(it.isNotEmpty())}
                compose.onNodeWithText("Lalezar-Regular.ttf").performClick()
                assertEquals("lalezar",model.captionStyle.value.font)
                InstrumentationRegistry.getInstrumentation().uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)
                compose.onNodeWithContentDescription("Room members and chat").performClick()
                compose.waitForIdle();Thread.sleep(1500)
                runCatching {File(app.filesDir,"ui-tree.txt").writeText(compose.onRoot(useUnmergedTree=true).printToString())}
                InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot().let {image->File(app.filesDir,"ui-screen.png").outputStream().use {image.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}}
                compose.waitUntil(10000){compose.onAllNodesWithText("Windows",substring=true,useUnmergedTree=true).fetchSemanticsNodes().isNotEmpty()&&compose.onAllNodesWithText("Android",substring=true,useUnmergedTree=true).fetchSemanticsNodes().isNotEmpty()}
                compose.onNodeWithText("Windows Â·",substring=true,useUnmergedTree=true).assertIsDisplayed()
                compose.onNodeWithText("Android Â·",substring=true,useUnmergedTree=true).assertIsDisplayed()
                assertNotNull(androidx.core.content.res.ResourcesCompat.getFont(app,R.font.lalezar))
                main {
                    val image=android.graphics.Bitmap.createBitmap(1280,720,android.graphics.Bitmap.Config.ARGB_8888)
                    CaptionView(app).apply {
                        layout(0,0,1280,720);videoWidth=1920;videoHeight=800;obstruction=104f;legacy=true
                        cues=listOf(androidx.media3.common.text.Cue.Builder().setText("Ù†ÛŒØ³ØªÛŒØŸ FBI Ù¾Ø³ ØªÙˆ Ù…Ø£Ù…ÙˆØ±").build())
                        draw(android.graphics.Canvas(image))
                    }
                    var ink=0
                    for(y in 0 until 720)for(x in 0 until 1280)if(android.graphics.Color.alpha(image.getPixel(x,y))>0){assertTrue(y<616&&y>=93);ink++}
                    assertTrue(ink>100)
                    File(app.filesDir,"caption-preview.png").outputStream().use {image.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}
                }

                report("platform-ui",JSONObject().put("windows_label_visible",true).put("android_label_visible",true))
            }finally {main {model.leave()}}
        }
    }
    @Test fun e_publicAdmissionReplyAndFounderReturn() {
        Assume.assumeTrue(args.containsKey("lobby"))
        val url=args.getString("lobby")!!;val store=ViewModelStore()
        ActivityScenario.launch(MainActivity::class.java).use {scenario->
            val clients=models(2,scenario,store);val host=clients[0];val guest=clients[1]
            try {
                main {host.connect(url,"Founder", "",true,2,true)}
                await {host.state.value.connected};val room=host.state.value.room;val founder=host.state.value.id
                val token=RoomTickets(app).get(url,room);assertTrue(token.isNotEmpty())
                main {
                    app.getSharedPreferences("syncplayer",0).edit().remove("roomTickets").commit()
                    guest.connect(url,"Guest",room,false)
                }
                await {guest.state.value.joining&&host.state.value.joinRequests.size==1}
                assertFalse(guest.state.value.connected)
                main {host.admit(host.state.value.joinRequests.single().id,true)}
                await {guest.state.value.connected&&host.state.value.members.size==2}
                main {host.chat("Original quote")};await {guest.state.value.chat.any {it.text=="Original quote"}}
                main {guest.reply(guest.state.value.chat.last());guest.chat("Reply text")}
                await {host.state.value.chat.any {it.text=="Reply text"}}
                val quote=host.state.value.chat.last().reply!!
                assertEquals("Original quote",quote.getString("text"));assertEquals("Founder",quote.getString("name"))
                main {host.leave()};await {guest.state.value.owner&&guest.state.value.ownerReserved}
                main {RoomTickets(app).save(url,room,token);host.connect(url,"Founder returned",room,false)}
                await {host.state.value.connected&&host.state.value.owner&&!guest.state.value.owner}
                assertEquals(founder,host.state.value.id);assertEquals(2,host.state.value.members.size)
                report("persistent",JSONObject().put("public_approval",true).put("reply_quote",true).put("reserved_founder_return",true))
            }finally {main {store.clear()}}
        }
    }

    @Test fun f_playerGesturesAndChatComposer() {
        Assume.assumeTrue(args.containsKey("lobby")&&args.containsKey("source"))
        ActivityScenario.launch(MainActivity::class.java).use {scenario->
            lateinit var model:PlayerModel
            scenario.onActivity {activity->model=ViewModelProvider(activity)[PlayerModel::class.java]}
            try {
                main {model.setLanguage("en");model.connect(args.getString("lobby")!!,"Player UI", "",true,2,false)}
                await {model.state.value.connected&&model.state.value.canControl}
                main {model.direct(args.getString("source")!!,false)}
                await {model.state.value.loaded&&model.state.value.playable}
                compose.waitForIdle()
                val surface=compose.onNodeWithTag("playerSurface").fetchSemanticsNode().boundsInWindow
                fun doubleAt(fraction:Float) {
                    // Inject physical events: a playing movie intentionally updates Compose
                    // every frame, so Espresso's idle requirement is inappropriate here.
                    repeat(2) {
                        val down=SystemClock.uptimeMillis()
                        for(action in listOf(android.view.MotionEvent.ACTION_DOWN,android.view.MotionEvent.ACTION_UP)) {
                            val event=android.view.MotionEvent.obtain(down,SystemClock.uptimeMillis(),action,surface.left+surface.width*fraction,surface.top+20f,0)
                            event.source=android.view.InputDevice.SOURCE_TOUCHSCREEN
                            InstrumentationRegistry.getInstrumentation().uiAutomation.injectInputEvent(event,true);event.recycle()
                            Thread.sleep(30)
                        }
                        Thread.sleep(70)
                    }
                }
                doubleAt(.85f);await {model.state.value.position in 9.5..10.5}
                doubleAt(.15f);await {model.state.value.position<.5}
                doubleAt(.5f);await {model.state.value.playing}
                doubleAt(.5f);await {!model.state.value.playing}
                compose.onNodeWithTag("playerSurface").performTouchInput {longClick(Offset(width*.5f,20f))}
                for(label in listOf("Open local file","Open direct link","YouTube")) {
                    compose.onNode(androidx.compose.ui.test.hasText(label) and hasAnyAncestor(isPopup())).assertIsDisplayed()
                }
                InstrumentationRegistry.getInstrumentation().uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)
                compose.onNodeWithContentDescription("Fullscreen").performClick()
                compose.onNodeWithContentDescription("Fullscreen").assertIsDisplayed()
                var barsHidden=false
                await(6) {scenario.onActivity {activity->barsHidden=!androidx.core.view.WindowInsetsCompat.toWindowInsetsCompat(activity.window.decorView.rootWindowInsets).isVisible(androidx.core.view.WindowInsetsCompat.Type.systemBars())};barsHidden}
                InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot().let {image->File(app.filesDir,"chrome-fullscreen.png").outputStream().use {image.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}}
                compose.onNodeWithContentDescription("Fullscreen").performClick()
                compose.onNodeWithContentDescription("Room members and chat").performClick()
                compose.onNodeWithText("Chat").performClick()
                compose.onNode(hasSetTextAction()).assertIsDisplayed().performClick().performTextInput("Visible composer")
                InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot().let {image->File(app.filesDir,"chrome-chat.png").outputStream().use {image.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}}
                compose.onNodeWithContentDescription("Send message").assertIsDisplayed().performClick()
                await {model.state.value.chat.any {it.text=="Visible composer"}}
                report("chrome",JSONObject().put("physical_double_tap_zones",true).put("long_press_sources",true).put("fullscreen_controls",true).put("chat_composer",true))
            }finally {main {model.leave()}}
        }
    }

}
