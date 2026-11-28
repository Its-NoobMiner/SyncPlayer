package ir.sculkmc.syncplayer

import android.app.Activity
import android.graphics.*
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.PixelCopy
import android.view.WindowManager
import androidx.activity.ComponentDialog
import androidx.activity.compose.LocalActivity
import androidx.compose.runtime.*
import androidx.compose.ui.platform.ComposeView
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import java.util.function.Consumer
import kotlinx.coroutines.delay

/** A nonmodal, non-focusing overlay: background blur never changes app layout. */
@Composable fun GlassNoticeWindow(active:Boolean,rtl:Boolean,full:Boolean,offset:Float=0f,content:@Composable ()->Unit) {
    val activity=LocalActivity.current ?: return
    val latest=rememberUpdatedState(content)
    val gate=LocalUiActionGate.current
    var nativeWindow by remember {mutableStateOf<android.view.Window?>(null)}
    val animatedOffset by animateFloatAsState(offset,tween(260),label="noticeStackOffset")
    SideEffect {nativeWindow?.let {window->window.attributes=window.attributes.apply {y=(((if(full)12 else 64)+animatedOffset)*activity.resources.displayMetrics.density).toInt()}}}
    var mounted by remember {mutableStateOf(active)}
    LaunchedEffect(active){if(active)mounted=true else {delay(200);mounted=false}}
    if(!mounted)return
    DisposableEffect(activity,rtl,full) {
        val dialog=ComponentDialog(activity,R.style.SyncNoticeWindow)
        dialog.setCancelable(false)
        dialog.setContentView(ComposeView(activity).apply {setContent {SyncTheme {CompositionLocalProvider(LocalUiActionGate provides gate){latest.value()}}}})
        val window=dialog.window!!
        nativeWindow=window
        window.addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL)
        window.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
        val density=activity.resources.displayMetrics.density
        val radius=16*density
        val handler=Handler(Looper.getMainLooper())
        var nativeBlur=false;var alive=true
        fun updateBlur(enabled:Boolean) {
            nativeBlur=enabled
            if(Build.VERSION.SDK_INT>=31)window.setBackgroundBlurRadius(if(enabled)80 else 0)
            window.setBackgroundDrawable(GradientDrawable().apply {cornerRadius=radius;setColor(if(enabled)0x99182232.toInt() else 0xDD182232.toInt())})
            window.decorView.tag=if(enabled)"native-glass-blur" else "software-glass-blur"
        }
        updateBlur(Build.VERSION.SDK_INT>=31&&activity.windowManager.isCrossWindowBlurEnabled)
        dialog.show()
        window.setLayout(minOf((420*density).toInt(),activity.resources.displayMetrics.widthPixels-(32*density).toInt()),WindowManager.LayoutParams.WRAP_CONTENT)
        window.attributes=window.attributes.apply {
            gravity=Gravity.TOP or if(rtl)Gravity.RIGHT else Gravity.LEFT
            x=(16*density).toInt();y=(((if(full)12 else 64)+offset)*density).toInt();windowAnimations=0
        }
        val listener=Consumer<Boolean>{if(alive)updateBlur(it)}
        if(Build.VERSION.SDK_INT>=31)activity.windowManager.addCrossWindowBlurEnabledListener(listener)
        // Pre-Android-12 / disabled compositor blur: copy only our activity's
        // surface (not this separate overlay), downsample and blur the crop.
        val refresh=object:Runnable {
            override fun run() {
                if(!alive)return
                if(!nativeBlur&&window.decorView.width>0&&window.decorView.height>0) {
                    val popup=IntArray(2);val source=IntArray(2)
                    window.decorView.getLocationOnScreen(popup);activity.window.decorView.getLocationOnScreen(source)
                    val area=Rect(popup[0]-source[0],popup[1]-source[1],popup[0]-source[0]+window.decorView.width,popup[1]-source[1]+window.decorView.height)
                    if(area.intersect(0,0,activity.window.decorView.width,activity.window.decorView.height)&&area.width()>0&&area.height()>0) {
                        val bitmap=Bitmap.createBitmap(area.width(),area.height(),Bitmap.Config.ARGB_8888)
                        runCatching {PixelCopy.request(activity.window,area,bitmap,{result->
                            if(alive&&!nativeBlur&&result==PixelCopy.SUCCESS) {
                                val small=Bitmap.createScaledBitmap(bitmap,maxOf(1,bitmap.width/4),maxOf(1,bitmap.height/4),true)
                                runCatching {blurBitmap(activity,small)}
                                window.setBackgroundDrawable(GlassBitmap(small,radius))
                            }
                            bitmap.recycle()
                        },handler)}.onFailure {bitmap.recycle()}
                    }
                }
                handler.postDelayed(this,750)
            }
        }
        handler.post(refresh)
        onDispose {
            alive=false;handler.removeCallbacksAndMessages(null)
            nativeWindow=null
            if(Build.VERSION.SDK_INT>=31)activity.windowManager.removeCrossWindowBlurEnabledListener(listener)
            dialog.dismiss()
        }
    }
}

@Suppress("DEPRECATION")
private fun blurBitmap(activity:Activity,bitmap:Bitmap) {
    val rs=android.renderscript.RenderScript.create(activity)
    try {
        val input=android.renderscript.Allocation.createFromBitmap(rs,bitmap)
        val output=android.renderscript.Allocation.createTyped(rs,input.type)
        val blur=android.renderscript.ScriptIntrinsicBlur.create(rs,android.renderscript.Element.U8_4(rs))
        try {blur.setRadius(12f);blur.setInput(input);blur.forEach(output);output.copyTo(bitmap)}
        finally {blur.destroy();output.destroy();input.destroy()}
    }finally {rs.destroy()}
}

private class GlassBitmap(val bitmap:Bitmap,val radius:Float):Drawable() {
    private val paint=Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    override fun draw(canvas:Canvas) {
        val shape=RectF(bounds);val path=Path().apply {addRoundRect(shape,radius,radius,Path.Direction.CW)}
        val save=canvas.save();canvas.clipPath(path);canvas.drawBitmap(bitmap,null,bounds,paint)
        canvas.drawColor(0xA0182232.toInt());canvas.restoreToCount(save)
    }
    override fun getOutline(outline:Outline){outline.setRoundRect(bounds,radius)}
    override fun setAlpha(alpha:Int){paint.alpha=alpha}
    override fun setColorFilter(filter:ColorFilter?){paint.colorFilter=filter}
    @Deprecated("Deprecated in Java") override fun getOpacity()=PixelFormat.TRANSLUCENT
}
