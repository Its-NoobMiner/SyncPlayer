package ir.sculkmc.syncplayer

import android.net.Uri
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Test
import org.junit.Assume.assumeTrue
import java.io.File

@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
class DirectImportTest {
    @Test fun directAndPersianSubtitle() {
        val runner=InstrumentationRegistry.getInstrumentation()
        val app=runner.targetContext.applicationContext as android.app.Application
        val link=File(app.cacheDir,"qa-direct.txt")
        val sub=File(app.cacheDir,"qa-persian.srt")
        assumeTrue(link.exists() && sub.exists())
        val store=ViewModelStore()
        lateinit var model:PlayerModel
        fun await(label:String,ready:()->Boolean) {
            repeat(200) {
                if(ready())return
                Thread.sleep(200)
            }
            error(label+" tracks="+model.state.value.subtitles+" cues="+model.cues.value.size+" loaded="+model.state.value.loaded+" verified="+(model.state.value.fileName=="Online stream")+" error="+model.state.value.error.take(80))
        }
        try {
            val url=link.readText().trim()
            runner.runOnMainSync {
                model=ViewModelProvider(store,ViewModelProvider.AndroidViewModelFactory(app))[PlayerModel::class.java]
                model.direct(url,true)
            }
            await("single import"){model.state.value.let {it.loaded&&it.fileName=="Online stream"}}
            runner.runOnMainSync { model.subtitle(Uri.fromFile(sub)) }
            await("external subtitle"){model.state.value.subtitles.any {it.selected&&it.label.startsWith("external-")}}
            runner.runOnMainSync { model.player.volume=0f; model.player.seekTo(27500);model.player.play() }
            await("decoded cue"){model.cues.value.any {cue->cue.text?.let {text->'\uFFFD' !in text && text.any {it in '\u0600'..'\u06ff'}}==true}}
        } finally {
            runner.runOnMainSync {store.clear()}
            link.delete()
            sub.delete()
        }
    }
}
