package ir.sculkmc.syncplayer

import kotlin.math.*

/** Local viewing geometry; never part of a shared room timeline. */
data class VideoBounds(val left:Float,val top:Float,val width:Float,val height:Float) {
    val right get()=left+width
    val bottom get()=top+height
}
object VideoGeometry {
    fun bounds(width:Float,height:Float,aspect:Float,zoom:Float):VideoBounds {
        val ratio=aspect.takeIf {it.isFinite()&&it>0}?:16f/9
        val w=min(width,height*ratio).coerceAtLeast(1f)*(zoom.takeIf {it.isFinite()}?:1f).coerceAtLeast(1f)
        val h=w/ratio
        return VideoBounds((width-w)/2,(height-h)/2,w,h)
    }
    fun fillZoom(width:Float,height:Float,aspect:Float):Float {
        val fit=bounds(width,height,aspect,1f)
        return max(width/fit.width,height/fit.height).coerceAtLeast(1f)
    }
    // Manual zoom tops out at 3x. A Fill preset can exceed that for a very tall
    // source; allow a smooth pinch back down instead of jumping straight to 3x.
    fun pinchZoom(current:Float,factor:Float)=(current*factor).coerceIn(1f,max(3f,current))
    fun normalizedBrightness(value:Int,maximum:Int)=(value.toFloat()/maximum.coerceAtLeast(1)).coerceIn(.05f,1f)
    fun adjust(start:Float,drag:Float,height:Float,brightness:Boolean=false)=
        (start-drag/height.coerceAtLeast(1f)).coerceIn(if(brightness).05f else 0f,1f)
    fun dragZone(x:Float,width:Float)=when {x<width*.4f->"brightness";x>width*.6f->"volume";else->""}
}
