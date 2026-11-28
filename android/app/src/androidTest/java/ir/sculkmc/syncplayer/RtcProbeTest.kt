package ir.sculkmc.syncplayer
import android.app.Application
import android.os.SystemClock
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Test
import org.junit.Assert.*
import org.json.JSONObject
import java.io.File
import android.content.Intent

class RtcProbeTest {
    @Test fun mediaModeInLiveRoom() {
        val args=InstrumentationRegistry.getArguments()
        val code=args.getString("room") ?: return org.junit.Assume.assumeTrue(false)
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val app=ApplicationProvider.getApplicationContext<Application>()
        val store=androidx.lifecycle.ViewModelStore()
        lateinit var model:PlayerModel
        instrumentation.runOnMainSync {
            model=androidx.lifecycle.ViewModelProvider(store,androidx.lifecycle.ViewModelProvider.AndroidViewModelFactory.getInstance(app))[PlayerModel::class.java]
            model.connect(args.getString("lobby")!!,"Media QA",code,false)
        }
        try {
            val end=SystemClock.elapsedRealtime()+60000
            while(model.voice.receivedFrames<30 && SystemClock.elapsedRealtime()<end)Thread.sleep(100)
            assertTrue("No synthetic audio received",model.voice.receivedFrames>=30)
            assertTrue(model.voice.muted)
            val manager=app.getSystemService(android.media.AudioManager::class.java)
            assertEquals(android.media.AudioManager.MODE_NORMAL,manager.mode)
            val before=model.voice.receivedFrames
            instrumentation.uiAutomation.executeShellCommand("input keyevent KEYCODE_HOME").close()
            Thread.sleep(2200)
            assertTrue(model.voice.receivedFrames>before)
        } finally {instrumentation.runOnMainSync {store.clear()}}
    }
    @Test fun receiveFromOwnedSfuWithoutOpeningMicrophone() {
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val args=InstrumentationRegistry.getArguments()
        val app=ApplicationProvider.getApplicationContext<Application>()
        fun stage(value:String){File(app.filesDir,"qa-rtc-stage.txt").writeText(value)}
        stage("bootstrap")
        // Old server payloads must still resolve TURN by hostname.
        val ice=VoiceEndpointPolicy.ice(JSONObject().put("ice_hosts",org.json.JSONArray().put("turn.owned.test"))
            .put("bootstrap",JSONObject().put("turn.owned.test",org.json.JSONArray().put("127.0.0.1")))
            .put("ice_servers",org.json.JSONArray().put(JSONObject().put("urls","turns:turn.owned.test:443?transport=tcp"))))
        assertTrue(ice.iceServers[0].hostname.isNullOrEmpty())
        assertEquals("turns:turn.owned.test:443?transport=tcp",ice.iceServers[0].urls[0])
        stage("bootstrap checked")
        lateinit var voice:RtcVoiceEngine
        instrumentation.runOnMainSync {voice=RtcVoiceEngine(app,status={_,_->});voice.start(JSONObject().put("url",args.getString("url")).put("token",args.getString("token")).put("ice_hosts",org.json.JSONArray().put(java.net.URI(args.getString("url")).host)).put("ice_servers",org.json.JSONArray().put(JSONObject().put("urls",args.getString("stun")))))}
        try {
            stage("receiving")
            val until=SystemClock.elapsedRealtime()+60000
            while((!voice.ready||voice.receivedFrames<20)&&SystemClock.elapsedRealtime()<until)Thread.sleep(100)
            assertTrue("Native WebRTC did not receive the synthetic SFU audio",voice.receivedFrames>=20)
            assertTrue("Native WebRTC did not become ready",voice.ready)
            assertTrue(voice.muted)
            val manager=app.getSystemService(android.media.AudioManager::class.java)
            assertEquals("Voice uses media mode",android.media.AudioManager.MODE_NORMAL,manager.mode)
            stage("audio received")
            instrumentation.runOnMainSync {app.startForegroundService(Intent(app,VoiceService::class.java).putExtra("microphone",false))}
            instrumentation.uiAutomation.executeShellCommand("input keyevent KEYCODE_HOME").close()
            stage("background")
            val before=voice.receivedFrames;val backgroundUntil=SystemClock.elapsedRealtime()+5000
            while(voice.receivedFrames<before+20&&SystemClock.elapsedRealtime()<backgroundUntil)Thread.sleep(100)
            assertTrue("Voice stopped in the background",voice.receivedFrames>=before+20)
            stage("background audio received")
            instrumentation.runOnMainSync {voice.setDeafened(true);assertTrue(voice.deafened);voice.setDeafened(false)}
            File(app.filesDir,"qa-rtc-probe.json").writeText(JSONObject().put("passed",true).put("received_frames",voice.receivedFrames).put("background_receive",true).put("pinned_ice_preserves_tls_name",true).put("microphone_opened",false).toString())
        }finally {stage("closing voice");instrumentation.runOnMainSync {voice.close();app.stopService(Intent(app,VoiceService::class.java))};stage("closed")}
    }
}
