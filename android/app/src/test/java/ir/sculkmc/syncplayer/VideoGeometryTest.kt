package ir.sculkmc.syncplayer
import org.junit.Test
import org.junit.Assert.*
class VideoGeometryTest {
    @Test fun fitAndFillNeverStretchAndStayCentered() {
        for(aspect in listOf(16f/9,2.39f,9f/16))for((w,h) in listOf(360f to 200f,850f to 390f,390f to 850f)) {
            val fit=VideoGeometry.bounds(w,h,aspect,1f)
            assertTrue(fit.width<=w+.01f&&fit.height<=h+.01f)
            assertEquals(aspect,fit.width/fit.height,.001f)
            val fill=VideoGeometry.bounds(w,h,aspect,VideoGeometry.fillZoom(w,h,aspect))
            assertTrue(fill.width>=w-.01f&&fill.height>=h-.01f)
            assertEquals(w,fill.left*2+fill.width,.01f);assertEquals(h,fill.top*2+fill.height,.01f)
            assertEquals(aspect,fill.width/fill.height,.001f)
            val zoom=VideoGeometry.bounds(w,h,aspect,VideoGeometry.pinchZoom(1f,20f))
            assertEquals(fit.width*3,zoom.width,.01f)
        }
    }
    @Test fun gestureBoundsAndPhysicalSides() {
        assertEquals(1f,VideoGeometry.adjust(.5f,-900f,400f),0f)
        assertEquals(0f,VideoGeometry.adjust(.5f,900f,400f),0f)
        assertEquals(.01f,VideoGeometry.adjust(.5f,196f,400f),.0001f)
        assertEquals(0f,VideoGeometry.normalizedBrightness(0,255),0f)
        assertEquals("brightness",VideoGeometry.dragZone(10f,400f))
        assertEquals("volume",VideoGeometry.dragZone(390f,400f))
        assertEquals("",VideoGeometry.dragZone(200f,400f))
        assertEquals(3f,VideoGeometry.pinchZoom(1f,20f),0f)
        assertEquals(1f,VideoGeometry.pinchZoom(2f,.1f),0f)
        assertEquals(4.05f,VideoGeometry.pinchZoom(4.5f,.9f),.001f)
        assertEquals(.325f,VideoGeometry.normalizedBrightness(1331,4095),.001f)
        assertEquals(.5f,VideoGeometry.normalizedBrightness(128,255),.003f)
    }
}
