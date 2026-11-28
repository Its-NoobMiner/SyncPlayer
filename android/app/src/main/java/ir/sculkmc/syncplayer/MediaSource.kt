package ir.sculkmc.syncplayer

import android.content.Context
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.LoadControl
import androidx.media3.exoplayer.analytics.PlayerId
import androidx.media3.exoplayer.source.TrackGroupArray
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId
import androidx.media3.exoplayer.trackselection.ExoTrackSelection
import androidx.media3.common.Timeline
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.ByteArrayOutputStream
import java.util.concurrent.TimeUnit

@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
class MemoryLoadControl(private val original:LoadControl=DefaultLoadControl.Builder()
    .setBufferDurationsMs(3000,30000,1000,3000).setTargetBufferBytes(112*1024*1024)
    .setBackBuffer(3000,true).build()):LoadControl {
    @Volatile var manualPause=false
    @Volatile var preparing=false
    override fun getAllocator()=original.allocator
    override fun onPrepared(playerId:PlayerId)=original.onPrepared(playerId)
    override fun onTracksSelected(parameters:LoadControl.Parameters,trackGroups:TrackGroupArray,trackSelections:Array<out ExoTrackSelection?>)=original.onTracksSelected(parameters,trackGroups,trackSelections)
    override fun onStopped(playerId:PlayerId)=original.onStopped(playerId)
    override fun onReleased(playerId:PlayerId)=original.onReleased(playerId)
    override fun getBackBufferDurationUs(playerId:PlayerId)=original.getBackBufferDurationUs(playerId)
    override fun retainBackBufferFromKeyframe(playerId:PlayerId)=original.retainBackBufferFromKeyframe(playerId)
    override fun shouldStartPlayback(parameters:LoadControl.Parameters)=original.shouldStartPlayback(parameters)
    override fun shouldContinuePreloading(timeline:Timeline,mediaPeriodId:MediaPeriodId,bufferedDurationUs:Long)=original.shouldContinuePreloading(timeline,mediaPeriodId,bufferedDurationUs)
    override fun shouldContinueLoading(parameters:LoadControl.Parameters):Boolean {
        if(manualPause&&!preparing)return false
        if(manualPause&&preparing&&parameters.bufferedDurationUs>=3000000)return false
        return original.shouldContinueLoading(parameters)
    }
}

data class SourceIdentity(val size:Long,val fingerprint:String,val name:String)
object MediaSource {
    private val http=OkHttpClient.Builder().connectTimeout(20,TimeUnit.SECONDS).readTimeout(20,TimeUnit.SECONDS)
        .followSslRedirects(true).build()
    fun validHttp(value:String):Boolean {
        val uri=Uri.parse(value)
        return value.length<=4096&&uri.scheme in listOf("http","https")&&!uri.host.isNullOrEmpty()&&uri.userInfo==null
    }
    fun identify(context:Context,uri:Uri):SourceIdentity {
        if(uri.scheme in listOf("http","https")) {
            require(validHttp(uri.toString()))
            var validator:Pair<String?,String?>?=null
            fun read(offset:Long,length:Int,size:Long?):Pair<ByteArray,Long> {
                val request=Request.Builder().url(uri.toString()).header("Range","bytes=$offset-${offset+length-1}")
                    .header("Accept-Encoding","identity").header("User-Agent","SyncPlayer/1.7").build()
                http.newCall(request).execute().use { response->
                    check(response.code==206){"Range is required"}
                    val range=response.header("Content-Range")?:error("Missing range")
                    val match=Regex("bytes $offset-${offset+length-1}/([0-9]+)").matchEntire(range)?:error("Invalid range")
                    val total=match.groupValues[1].toLong();require(total>0&&(size==null||size==total))
                    val tag=response.header("ETag") to response.header("Last-Modified")
                    require(validator==null||validator==tag);validator=tag
                    val output=ByteArrayOutputStream(length)
                    response.body!!.byteStream().use { stream->
                        val buffer=ByteArray(8192)
                        while(output.size()<=length){val n=stream.read(buffer,0,minOf(buffer.size,length+1-output.size()));if(n<0)break;output.write(buffer,0,n)}
                    }
                    require(output.size()==length)
                    return output.toByteArray() to total
                }
            }
            val size=read(0,1,null).second
            val fingerprint=ContentId.digest(size){offset,length->read(offset,length,size).first}
            return SourceIdentity(size,fingerprint,"Online stream")
        }
        val resolver=context.contentResolver
        var name="Local file";var queriedSize=-1L
        resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE),null,null,null)?.use { cursor->
            if(cursor.moveToFirst()){name=cursor.getString(0)?:name;if(!cursor.isNull(1))queriedSize=cursor.getLong(1)}
        }
        val descriptor=resolver.openFileDescriptor(uri,"r")?:error("File is not readable")
        val size=descriptor.statSize.takeIf {it>0}?:queriedSize;require(size>0)
        val fingerprint=ParcelFileDescriptor.AutoCloseInputStream(descriptor).use { stream->
            ContentId.digest(size){offset,length->
                stream.channel.position(offset)
                val bytes=ByteArray(length);var used=0
                while(used<length){val n=stream.read(bytes,used,length-used);if(n<0)break;used+=n}
                require(used==length);bytes
            }
        }
        return SourceIdentity(size,fingerprint,name)
    }
}
