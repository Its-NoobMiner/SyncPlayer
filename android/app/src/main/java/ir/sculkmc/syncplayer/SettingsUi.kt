package ir.sculkmc.syncplayer

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.togetherWith
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.Animatable
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp

@Composable internal fun Modifier.panelEntrance():Modifier {
    val progress=remember {Animatable(0f)}
    LaunchedEffect(progress) {progress.animateTo(1f,tween(200))}
    return graphicsLayer {
        alpha=progress.value
        translationY=(1f-progress.value)*8.dp.toPx()
    }
}

@Composable internal fun <T> PanelContent(value:T,modifier:Modifier=Modifier.fillMaxWidth(),content:@Composable (T)->Unit) {
    AnimatedContent(
        targetState=value,
        modifier=modifier,
        contentAlignment=Alignment.TopStart,
        transitionSpec={
            (fadeIn(tween(170))+slideInVertically(tween(220)){it.coerceAtMost(32)/2})
                .togetherWith(fadeOut(tween(120)))
        },
        label="Panel reveal"
    ) { page->content(page) }
}

@Composable fun SettingsHeader(title:String,icon:Int) {
    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
        Surface(shape=RoundedCornerShape(11.dp),color=Color(0xFF302944),border=BorderStroke(1.dp,Color(0xFF51456A))) {
            Box(Modifier.size(42.dp),contentAlignment=Alignment.Center){Icon(painterResource(icon),null,Modifier.size(24.dp),tint=Color(0xFFD1D1D6))}
        }
        Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(4.dp)) {
            Text(title,style=MaterialTheme.typography.titleLarge)
            Text(tr("settings_intro"),style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable fun SettingsSection(content:@Composable ColumnScope.()->Unit) {
    Surface(Modifier.fillMaxWidth(),shape=RoundedCornerShape(16.dp),color=Color.Transparent,border=BorderStroke(1.dp,Color(0xFF2B3447))) {
        Column(Modifier.background(Brush.verticalGradient(listOf(Color(0xFF1B2231),Color(0xFF131A26)))).padding(18.dp),verticalArrangement=Arrangement.spacedBy(12.dp),content=content)
    }
}
