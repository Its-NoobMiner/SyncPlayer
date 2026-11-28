package ir.sculkmc.syncplayer
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class RoomTickets(context:Context) {
    private val prefs=context.getSharedPreferences("syncplayer",0)
    private fun key():SecretKey {
        val store=KeyStore.getInstance("AndroidKeyStore").apply {load(null)}
        (store.getKey("room-tickets",null) as? SecretKey)?.let {return it}
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder("room-tickets",KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        }.generateKey()
    }
    private fun read():JSONObject=runCatching {
        val bytes=Base64.decode(prefs.getString("roomTickets","")!!,Base64.NO_WRAP)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,bytes.copyOfRange(0,12)))
        JSONObject(String(cipher.doFinal(bytes.copyOfRange(12,bytes.size)),Charsets.UTF_8))
    }.getOrElse {JSONObject()}
    fun get(server:String,room:String)=read().optJSONObject(server)?.optString(room,"")?:""
    fun save(server:String,room:String,token:String) {
        val values=read();val rooms=values.optJSONObject(server)?:JSONObject();rooms.put(room,token);values.put(server,rooms)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key())
        prefs.edit().putString("roomTickets",Base64.encodeToString(cipher.iv+cipher.doFinal(values.toString().toByteArray()),Base64.NO_WRAP)).putString("lastRoom",room).putString("lastServer",server).apply()
    }
}
