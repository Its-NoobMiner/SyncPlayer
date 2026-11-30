package ir.sculkmc.syncplayer

import android.app.Activity
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.provider.Settings
import android.view.WindowManager
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat

/** Own only this activity's presentation; never write global display settings. */
class PlayerWindowSession(private val activity:Activity) {
    private val orientation=activity.requestedOrientation
    private val priorBrightness=activity.window.attributes.screenBrightness
    var brightness=if(priorBrightness>=0)priorBrightness else runCatching {
        val id=activity.resources.getIdentifier("config_screenBrightnessSettingMaximum","integer","android")
        val maximum=if(id==0)255 else activity.resources.getInteger(id)
        VideoGeometry.normalizedBrightness(Settings.System.getInt(activity.contentResolver,Settings.System.SCREEN_BRIGHTNESS),maximum)
    }.getOrDefault(.5f)
        private set
    fun enter() {
        WindowCompat.getInsetsController(activity.window,activity.window.decorView).apply {
            systemBarsBehavior=WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsetsCompat.Type.systemBars())
        }
    }
    fun rotate() {
        activity.requestedOrientation=if(activity.resources.configuration.orientation==Configuration.ORIENTATION_LANDSCAPE)ActivityInfo.SCREEN_ORIENTATION_PORTRAIT else ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
    }
    fun setBrightness(value:Float){brightness=value.coerceIn(WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_OFF,1f);resumeBrightness()}
    fun pauseBrightness(){activity.window.attributes=activity.window.attributes.apply {screenBrightness=priorBrightness}}
    fun resumeBrightness(){activity.window.attributes=activity.window.attributes.apply {screenBrightness=brightness}}
    fun close() {
        pauseBrightness();activity.requestedOrientation=orientation
        WindowCompat.getInsetsController(activity.window,activity.window.decorView).show(WindowInsetsCompat.Type.systemBars())
    }
}
