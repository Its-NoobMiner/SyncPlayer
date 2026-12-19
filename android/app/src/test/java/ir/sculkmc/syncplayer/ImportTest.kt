package ir.sculkmc.syncplayer

import okhttp3.*
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class ImportTest {
    @Test fun persianText() {
        val text="1\r\n00:00:01,000 --> 00:00:02,000\r\nسلام دنيا!"
        for(encoding in listOf("windows-1256","UTF-8","UTF-16LE","UTF-16BE","UTF-16")) {
            assertEquals(text, SubtitleText.decode(text.toByteArray(charset(encoding))))
        }
        assertEquals(text, SubtitleText.decode(("\uFEFF"+text).toByteArray()))
    }

    private val url="https://example.invalid/video.mkv"
    private fun response(request:Request,code:Int,data:String)=Response.Builder()
        .request(request).protocol(Protocol.HTTP_1_1).code(code).message("test")
        .header("Content-Range","Bytes 0-"+(data.length-1)+"/4")
        .body(data.toResponseBody()).build()

    @Test fun retryOnlyInterruptedRange(){
        val ranges=mutableListOf<String>()
        val client=OkHttpClient.Builder().addInterceptor {
            val request=it.request()
            ranges.add(request.header("Range")!!)
            when(ranges.size) {
                1 -> response(request,206,"a")
                2 -> throw IOException()
                3 -> response(request,503,"")
                else -> response(request,206,"abcd")
            }
        }.build()
        assertEquals(ContentId.digest(4){_,_->"abcd".toByteArray()},identifyRemote(url,client).fingerprint)
        assertEquals(listOf("bytes=0-0","bytes=0-3","bytes=0-3","bytes=0-3"),ranges)
    }
    @Test fun rejectUnauthorizedOrWrongRange(){
        for(code in listOf(401,403,200,206)) {
            var count=0
            val client=OkHttpClient.Builder().addInterceptor { count++;response(it.request(),code,"abcd") }.build()
            assertTrue(runCatching {identifyRemote(url,client)}.isFailure)
            assertEquals(1,count)
        }
    }
}
