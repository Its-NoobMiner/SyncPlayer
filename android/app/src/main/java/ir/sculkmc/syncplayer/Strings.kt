package ir.sculkmc.syncplayer
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import org.json.JSONObject
import java.util.Locale

object Strings {
    private lateinit var context:Context
    private var catalog=JSONObject()
    private var reverse=emptyMap<String,String>()
    var language by mutableStateOf("en")
        private set
    fun init(app:Context) {
        context=app.applicationContext
        catalog=JSONObject(context.assets.open("strings.json").bufferedReader().use {it.readText()})
        reverse=buildMap {
            val keys=catalog.keys()
            while(keys.hasNext()) {
                val key=keys.next();val entry=catalog.getJSONObject(key)
                put(entry.getString("en"),key);put(entry.getString("fa"),key)
                entry.optJSONArray("aliases")?.let {a->for(i in 0 until a.length())put(a.getString(i),key)}
            }
        }
        language=context.getSharedPreferences("syncplayer",0).getString("language",null)?:if(Locale.getDefault().language=="fa")"fa" else "en"
    }
    fun set(value:String){language=if(value=="fa")"fa" else "en";context.getSharedPreferences("syncplayer",0).edit().putString("language",language).apply()}
    fun text(key:String,vararg args:Any):String {
        var value=catalog.optJSONObject(key)?.optString(language,key)?:key
        args.forEachIndexed {index,arg->value=value.replace("{$index}",arg.toString())};return value
    }
    fun error(value:String,code:String):String {
        val keys=catalog.keys()
        while(keys.hasNext()){val key=keys.next();if(catalog.getJSONObject(key).optString("code")==code&&code.isNotEmpty())return text(key)}
        return reverse[value]?.let {text(it)}?:translate("Request failed. Please try again.")
    }
    fun translate(value:String):String {
        return reverse[value]?.let {text(it)}?:value
    }
}
fun tr(key:String,vararg args:Any)=Strings.text(key,*args)
