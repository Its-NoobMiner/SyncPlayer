package ir.sculkmc.syncplayer
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.LayoutDirection

@Composable fun PlayerAction(icon:String,label:String,enabled:Boolean=true,prominent:Boolean=false,slashed:Boolean=false,immediate:Boolean=false,onClick:()->Unit) {
    val click=guardedClick("player:"+if(icon=="play"||icon=="pause")"transport" else icon,bypass=immediate||(icon in listOf("microphone","headphones","volume")&&!slashed),action=onClick)
    val interaction=remember {MutableInteractionSource()};val pressed by interaction.collectIsPressedAsState()
    val resource=when(icon){"sync"->R.drawable.sp_sync;"back"->R.drawable.sp_back;"forward"->R.drawable.sp_forward;"pause"->R.drawable.sp_pause;"audio"->R.drawable.sp_audio;"subtitles"->R.drawable.sp_subtitles;"volume"->R.drawable.sp_volume;"fullscreen"->R.drawable.sp_fullscreen;"microphone"->R.drawable.sp_microphone;"headphones"->R.drawable.sp_headphones;else->R.drawable.sp_play}
    Box(Modifier.size(48.dp).clip(RoundedCornerShape(11.dp)).background(if(pressed)Color(0xFF3D3558) else if(prominent)Color(0xFF3D315B) else Color.Transparent)
        .clickable(enabled=enabled,role=Role.Button,interactionSource=interaction,indication=null,onClick=click),contentAlignment=Alignment.Center) {
        Icon(painterResource(resource),label,Modifier.size(if(prominent)26.dp else 22.dp).alpha(if(enabled)1f else .28f),tint=Color.Unspecified)
        if(slashed)Canvas(Modifier.size(27.dp)){drawLine(Color(0xFFE7C8FF),Offset(2f,2f),Offset(size.width-2,size.height-2),strokeWidth=2.dp.toPx(),cap=StrokeCap.Round)}
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable fun PlayerSlider(value:Float,onValueChange:(Float)->Unit,modifier:Modifier=Modifier,valueRange:ClosedFloatingPointRange<Float> =0f..1f,steps:Int=0,enabled:Boolean=true,onFinished:()->Unit={}) {
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
    Slider(value=value,onValueChange=onValueChange,onValueChangeFinished=onFinished,valueRange=valueRange,steps=steps,enabled=enabled,modifier=modifier.heightIn(min=48.dp),
        thumb={Spacer(Modifier.size(12.dp))},
        track={Canvas(Modifier.fillMaxWidth().height(4.dp)) {
            val fraction=((value-valueRange.start)/(valueRange.endInclusive-valueRange.start)).coerceIn(0f,1f)
            val centerY=size.height/2
            val knob=Offset(size.width*fraction,centerY)
            drawLine(Color(0xFF354057),Offset(0f,centerY),Offset(size.width,centerY),strokeWidth=4.dp.toPx(),cap=StrokeCap.Round)
            drawLine(Color(0xFFB2A1FF),Offset(0f,centerY),knob,strokeWidth=4.dp.toPx(),cap=StrokeCap.Round)
            if(steps>0)for(i in 0..steps+1)drawCircle(Color(0xFF8F9BB0),2.dp.toPx(),Offset(size.width*i/(steps+1),centerY))
            drawCircle(Color(0xFFD6CAFF),6.dp.toPx(),knob)
        }})
    }
}
