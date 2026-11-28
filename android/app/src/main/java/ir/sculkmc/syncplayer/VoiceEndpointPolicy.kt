package ir.sculkmc.syncplayer

import livekit.org.webrtc.PeerConnection
import org.json.JSONObject
import java.net.URI
import okhttp3.OkHttpClient

/** Explicit ICE configuration prevents the SDK's public STUN fallback. */
object VoiceEndpointPolicy {
    fun ice(config:JSONObject):PeerConnection.RTCConfiguration {
        val hosts=config.getJSONArray("ice_hosts").let {values->(0 until values.length()).map {values.getString(it).lowercase()}.toSet()}
        val servers=config.getJSONArray("ice_servers")
        require(servers.length()>0){"Own ICE servers required"}
        val entries=(0 until servers.length()).map {index->
            val server=servers.getJSONObject(index)
            val raw=server.get("urls")
            val urls=if(raw is org.json.JSONArray)(0 until raw.length()).map {raw.getString(it)} else listOf(raw as String)
            require(urls.isNotEmpty())
            urls.forEach {url->
                val match=Regex("^(?:stun|stuns|turn|turns):(?://)?(\\[[^\\]]+\\]|[^:/?]+)(?::[0-9]+)?(?:\\?transport=(?:udp|tcp))?$").matchEntire(url)
                require(match!=null&&match.groupValues[1].removeSurrounding("[","]").lowercase() in hosts){"Unapproved ICE endpoint"}
            }
            val names=urls.map {it.substringAfter(':').removePrefix("//").substringBefore(':').substringBefore('?')}.distinct()
            require(names.size==1){"One ICE hostname per credential group is required"}
            // WebRTC accepts a hostname override only when the ICE URL uses an IP address.
            // These URLs already carry the hostname used for DNS and TLS.
            PeerConnection.IceServer.builder(urls).setUsername(server.optString("username")).setPassword(server.optString("credential")).createIceServer()
        }
        return PeerConnection.RTCConfiguration(entries)
    }
    fun http(config:JSONObject):OkHttpClient {
        val endpoint=URI(config.getString("url"))
        require(endpoint.scheme in listOf("wss","ws")&&endpoint.host!=null)
        require(endpoint.scheme=="wss"||endpoint.host=="127.0.0.1"){"Voice requires TLS"}
        val port=if(endpoint.port<0){if(endpoint.scheme=="wss")443 else 80}else endpoint.port
        return OkHttpClient.Builder().followRedirects(false).followSslRedirects(false).addInterceptor {chain->
            val url=chain.request().url
            require(url.host==endpoint.host&&url.port==port){"Unapproved voice endpoint"}
            chain.proceed(chain.request())
        }.build()
    }
}
