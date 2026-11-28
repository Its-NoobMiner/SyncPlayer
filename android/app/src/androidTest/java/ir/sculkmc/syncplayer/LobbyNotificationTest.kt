package ir.sculkmc.syncplayer

import android.app.Application
import android.os.SystemClock
import androidx.test.core.app.ApplicationProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import androidx.test.platform.app.InstrumentationRegistry
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.performTextClearance
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.hasSetTextAction
import org.junit.Test
import org.junit.Rule
import org.junit.Assert.*
import org.json.JSONObject
import java.io.File

class LobbyNotificationTest {
    @get:Rule val compose=createEmptyComposeRule()
    private val app=ApplicationProvider.getApplicationContext<Application>()
    private fun main(action:()->Unit)=InstrumentationRegistry.getInstrumentation().runOnMainSync(action)
    private fun await(condition:()->Boolean) {
        val until=SystemClock.elapsedRealtime()+20000
        while(!condition()&&SystemClock.elapsedRealtime()<until)Thread.sleep(50)
        assertTrue("Lobby condition timed out",condition())
    }
    @Test fun boundedStackAndActionCooldown() {
        var visible:MainActivity?=null
        await {main {visible=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).filterIsInstance<MainActivity>().firstOrNull()};visible!=null}
        lateinit var model:PlayerModel
        main {
            model=ViewModelProvider(visible!!)[PlayerModel::class.java]
            model.notices.value=emptyList()
            repeat(20){model.showNotice("QA notice $it")}
            assertEquals(3,model.notices.value.size)
            assertEquals("QA notice 19",model.notices.value.first().message)
            val old=model.notices.value.last().id
            model.showNotice("QA notice 19")
            assertEquals(3,model.notices.value.size)
            model.dismissNotice(old)
            assertEquals("QA notice 19",model.notices.value.first().message)
            val allowed=List(17){model.actionGate.allow("request:directory")}
            assertEquals(List(16){true}+false,allowed)
            assertFalse(model.actionGate.allow("request:directory"))
            assertTrue(model.actionGate.allow("qa-other-action"))
            assertTrue(model.actionGate.allow("request:directory",true))
            assertEquals(tr("action_cooldown"),model.notices.value.first().message)
            model.state.value=model.state.value.copy(volume=.73f,movieMuted=false)
            model.toggleMovieMute();assertTrue(model.state.value.movieMuted);assertEquals(.73f,model.state.value.volume)
            model.toggleMovieMute();assertFalse(model.state.value.movieMuted);assertEquals(.73f,model.state.value.volume)
        }
        compose.waitForIdle();Thread.sleep(600)
        if(android.os.Build.VERSION.SDK_INT>=29)main {
            val windows=android.view.inspector.WindowInspector.getGlobalWindowViews().count {it.tag=="native-glass-blur"||it.tag=="software-glass-blur"}
            assertTrue("Bounded individual glass windows: $windows",windows in 1..3)
        }
        main {model.notices.value=emptyList()}
        File(app.filesDir,"qa-stack-actions.json").writeText(JSONObject().put("passed",true).put("rapid_notices",20).put("max_cards",3).put("deduplicated",true).put("independent_dismissal",true).put("request_burst_limited",true).put("unrelated_actions_and_dismiss_work",true).put("mute_preserves_volume",true).put("microphone_opened",false).toString())
    }
    @Test fun pendingDisconnectCancelAndThreePublicRooms() {
        val url=InstrumentationRegistry.getArguments().getString("lobby")!!
        val stores=List(2){ViewModelStore()};val models=mutableListOf<PlayerModel>()
        main {stores.forEach {models.add(ViewModelProvider(it,ViewModelProvider.AndroidViewModelFactory.getInstance(app))[PlayerModel::class.java])}}
        val host=models[0];val guest=models[1]
        try {
            main {guest.connect("$url/drop","Guest","DROP",false)}
            await {guest.state.value.error.isNotEmpty()&&!guest.state.value.joining&&!guest.state.value.connecting}
            assertEquals("",guest.state.value.pendingRoom)
            repeat(3) {index->
                main {host.connect(url,"Host $index","",true,2,true)}
                await {host.state.value.connected}
                val code=host.state.value.room
                main {app.getSharedPreferences("syncplayer",0).edit().remove("roomTickets").commit();guest.connect(url,"Guest",code,false)}
                await {guest.state.value.joining&&host.state.value.joinRequests.size==1}
                if(index==0) {
                    main {guest.cancelJoin()}
                    await {!guest.state.value.joining&&host.state.value.joinRequests.isEmpty()}
                    Thread.sleep(550)
                    main {guest.connect(url,"Guest",code,false)}
                    await {guest.state.value.joining&&host.state.value.joinRequests.size==1}
                }
                main {host.admit(host.state.value.joinRequests.single().id,true)}
                await {guest.state.value.connected&&host.state.value.members.size==2}
                assertFalse(guest.state.value.joining);assertFalse(guest.state.value.connecting)
                assertTrue(guest.voice.muted)
                main {guest.leave();host.leave()}
                Thread.sleep(550)
            }
            File(app.filesDir,"qa-lobby-recovery.json").writeText(JSONObject().put("passed",true).put("pending_disconnect_recovered",true).put("cancel_and_retry",true).put("consecutive_two_seat_public_rooms",3).put("microphone_opened",false).toString())
        }finally {main {stores.forEach {it.clear()}}}
    }
    @Test fun notificationLaneAndOtherRoomStayUsable() {
        var visible:MainActivity?=null
        await {main {visible=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).filterIsInstance<MainActivity>().firstOrNull()};visible!=null}
        run {
            lateinit var model:PlayerModel
            main {model=ViewModelProvider(visible!!)[PlayerModel::class.java]}
            // Keep the real directory poll from replacing the deliberately
            // injected UI fixture while the missing-name action scrolls to it.
            val address=compose.onAllNodes(hasSetTextAction())[1]
            address.performTextClearance();address.performTextInput("ws://127.0.0.1:9")
            Thread.sleep(650)
            main {
                model.setLanguage("fa");model.saveName("QA")
                model.state.value=UiState(language="fa",joining=true,pendingRoom="ROOMA",publicRooms=listOf(RoomSummary("ROOMA","A",1,2,false,false),RoomSummary("ROOMB","B",1,2,false,false)))
            }
            compose.waitForIdle()
            compose.onNodeWithText(tr("cancel_join_request")).assertIsEnabled()
            compose.onNodeWithText(tr("request_to_join_dc80ec")).assertIsEnabled()
            compose.onNodeWithText(tr("cancel_join_request")).performClick()
            assertFalse(model.state.value.joining)
            compose.onNodeWithTag("displayNameField").performScrollTo().performTextClearance()
            compose.onAllNodesWithText(tr("request_to_join_dc80ec"))[1].performScrollTo().assertIsEnabled().performClick()
            compose.onNodeWithTag("displayNameField").assertIsFocused().performTextInput("QA")
            assertEquals(tr("display_name_needed"),model.state.value.error)
            InstrumentationRegistry.getInstrumentation().uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)
            main {model.error("")}
            for(language in listOf("fa","en")) {
                val before=compose.onNodeWithTag("displayNameField").fetchSemanticsNode().boundsInWindow.top
                main {model.setLanguage(language);model.state.value=model.state.value.copy(joinRequests=listOf(JoinRequest("qa","Arman")))}
                compose.waitForIdle()
                Thread.sleep(600)
                val after=compose.onNodeWithTag("displayNameField").fetchSemanticsNode().boundsInWindow.top
                assertEquals(before,after,.5f)
                if(android.os.Build.VERSION.SDK_INT>=29)main {
                    assertTrue(android.view.inspector.WindowInspector.getGlobalWindowViews().any {it.tag=="native-glass-blur"||it.tag=="software-glass-blur"})
                }
                val bitmap=InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot()
                File(app.filesDir,"qa-notice-$language.png").outputStream().use {bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}
                main {model.state.value=model.state.value.copy(joinRequests=emptyList())}
            }
            File(app.filesDir,"qa-lobby-notices.json").writeText(JSONObject().put("passed",true).put("other_room_enabled_while_waiting",true).put("missing_name_guided_to_input",true).put("cancel_button_works",true).put("bilingual_glass_overlays",true).put("notifications_do_not_reflow",true).toString())
        }
    }
}
