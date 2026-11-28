package ir.sculkmc.syncplayer

import android.app.*
import android.content.Intent
import android.os.IBinder
import android.os.Build
import android.content.pm.ServiceInfo

class VoiceService:Service() {
    companion object {var stopVoice:(()->Unit)?=null}
    override fun onCreate() {
        super.onCreate()
        Strings.init(this)
        getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel("voice",Strings.text("room_voice_88110d"),NotificationManager.IMPORTANCE_LOW))
    }
    override fun onStartCommand(intent:Intent?,flags:Int,startId:Int):Int {
        if(intent?.action=="STOP"){stopVoice?.invoke();return START_NOT_STICKY}
        val microphone=intent?.getBooleanExtra("microphone",false)==true
        val open=PendingIntent.getActivity(this,0,Intent(this,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val stop=PendingIntent.getService(this,1,Intent(this,VoiceService::class.java).setAction("STOP"),PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val builder=Notification.Builder(this,"voice").setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle("Sync Player").setContentText(Strings.text(if(microphone)"voice_service_mic_on" else "voice_service_receive")).setContentIntent(open).setOngoing(true)
        if(microphone)builder.addAction(Notification.Action.Builder(null,Strings.text("voice_service_mute"),stop).build())
        val notification=builder.build()
        if(Build.VERSION.SDK_INT>=29)startForeground(17,notification,ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK or (if(microphone)ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0))
        else startForeground(17,notification)
        return START_NOT_STICKY
    }
    override fun onBind(intent:Intent?):IBinder?=null
}
