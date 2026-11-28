package ir.sculkmc.syncplayer

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color as NativeColor
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextDirectionHeuristics
import android.text.TextPaint
import android.view.View
import android.widget.FrameLayout
import androidx.core.content.res.ResourcesCompat
import androidx.media3.common.text.Cue
import androidx.media3.ui.PlayerView
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.awaitTouchSlopOrCancellation
import androidx.compose.foundation.gestures.drag
import androidx.compose.foundation.BorderStroke
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Check
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import java.util.Locale
import kotlin.math.roundToInt

private const val CAPTION_PURPLE = 0xFF8080FF.toInt()

data class CaptionStyle(val size:Float=40f,val color:Int=CAPTION_PURPLE,val outline:Float=2f,val shadow:Float=3f,val x:Float=.5f,val y:Float=1f-14f/720f,val original:Boolean=false,val font:String="lalezar")

@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
class CaptionView(context:Context):View(context) {
    var cues:List<Cue> =emptyList()
    var style=CaptionStyle()
    var legacy=false
    var videoWidth=16;var videoHeight=9;var obstruction=0f
    var videoZoom=1f
    var editing=false
    private val captionBounds=RectF()
    private val pictureBounds=RectF()
    private val touchPadding=12*resources.displayMetrics.density

    fun dragAnchor(touch:Offset):Offset? {
        if(captionBounds.isEmpty||!pictureBounds.contains(touch.x,touch.y)||
            touch.x !in (captionBounds.left-touchPadding)..(captionBounds.right+touchPadding)||
            touch.y !in (captionBounds.top-touchPadding)..(captionBounds.bottom+touchPadding))return null
        return Offset(captionBounds.centerX()-touch.x,captionBounds.bottom-touch.y)
    }
    fun normalizedAnchor(anchor:Offset):Offset? {
        if(pictureBounds.isEmpty)return null
        return Offset(((anchor.x-pictureBounds.left)/pictureBounds.width()).coerceIn(0f,1f),
            ((anchor.y-pictureBounds.top)/pictureBounds.height()).coerceIn(0f,1f))
    }
    private val faces=mapOf("lalezar" to (ResourcesCompat.getFont(context,R.font.lalezar)?:Typeface.DEFAULT),
        "vazirmatn" to (ResourcesCompat.getFont(context,R.font.vazirmatn)?:Typeface.DEFAULT),
        "rounded" to (ResourcesCompat.getFont(context,R.font.vazirmatn_rd)?:Typeface.DEFAULT),
        "system" to Typeface.DEFAULT,"serif" to Typeface.SERIF)
    override fun onDraw(canvas:Canvas) {
        super.onDraw(canvas)
        val bounds=VideoGeometry.bounds(width.toFloat(),height.toFloat(),videoWidth.toFloat()/videoHeight.coerceAtLeast(1),videoZoom)
        val left=bounds.left.coerceAtLeast(0f);val top=bounds.top.coerceAtLeast(0f)
        val vw=bounds.right.coerceAtMost(width.toFloat())-left;val vh=bounds.bottom.coerceAtMost(height.toFloat())-top
        val unit=vh/720f;val safeBottom=minOf(top+vh-14*unit,height-obstruction-8*unit)
        val available=(safeBottom-top-20*unit).coerceAtLeast(1f)
        val text=cues.mapNotNull {it.text?.toString()}.joinToString("\n")
        captionBounds.setEmpty()
        pictureBounds.set(left,top,left+vw,top+vh)
        if(text.isEmpty()||vw<=0||vh<=0)return
        val paint=TextPaint(Paint.ANTI_ALIAS_FLAG).apply {typeface=faces[this@CaptionView.style.font]?:faces["lalezar"];isFakeBoldText=false;color=this@CaptionView.style.color;textSize=this@CaptionView.style.size*unit}
        fun layout()=StaticLayout.Builder.obtain(text,0,text.length,paint,minOf(kotlin.math.ceil(Layout.getDesiredWidth(text,paint)).toInt()+2,(vw-40*unit).toInt()).coerceAtLeast(1))
            .setAlignment(Layout.Alignment.ALIGN_CENTER).setIncludePad(true)
            .setTextDirection(if(legacy)TextDirectionHeuristics.LTR else TextDirectionHeuristics.FIRSTSTRONG_RTL).build()
        var document=layout()
        if(document.height>available){paint.textSize*=available/document.height;document=layout()}
        val x=(left+vw*style.x-document.width/2).coerceIn(left,(left+vw-document.width).coerceAtLeast(left))
        val y=(top+vh*style.y-document.height).coerceIn(top,(safeBottom-document.height).coerceAtLeast(top))
        captionBounds.set(x,y,x+document.width,y+document.height)
        canvas.save();canvas.clipRect(left,top,left+vw,safeBottom)
        if(editing){
            val highlight=RectF(captionBounds).apply {inset(-4*resources.displayMetrics.density,-2*resources.displayMetrics.density)}
            val border=Paint(Paint.ANTI_ALIAS_FLAG)
            border.color=0x55101520;canvas.drawRoundRect(highlight,8f,8f,border)
            border.color=0xFFB2A1FF.toInt();border.style=Paint.Style.STROKE;border.strokeWidth=resources.displayMetrics.density
            canvas.drawRoundRect(highlight,8f,8f,border)
        }
        canvas.translate(x,y)
        if(style.outline>0f||style.shadow>0f) {
            paint.style=if(style.outline>0f)Paint.Style.STROKE else Paint.Style.FILL
            paint.strokeJoin=Paint.Join.ROUND
            paint.strokeWidth=style.outline*2*unit
            paint.color=NativeColor.BLACK
            val shadow=style.shadow*unit
            if(shadow>0f)paint.setShadowLayer(shadow,shadow,shadow,0x80000000.toInt())
            document.draw(canvas)
        }
        paint.clearShadowLayer();paint.style=Paint.Style.FILL;paint.color=style.color;document.draw(canvas);canvas.restore()
    }
}

/** Only the texture-backed movie grows; both subtitle renderers stay readable. */
@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
class VideoFrame(context:Context):FrameLayout(context) {
    val movie=android.view.LayoutInflater.from(context).inflate(R.layout.player_video_view,this,false) as PlayerView
    val original=movie.subtitleView!!
    val captions=CaptionView(context)
    var aspect=16f/9;var zoom=1f;var obstruction=0
    init {
        clipChildren=true;clipToPadding=true
        (original.parent as? android.view.ViewGroup)?.removeView(original)
        addView(movie,LayoutParams(-1,-1));addView(original,LayoutParams(-1,-1));addView(captions,LayoutParams(-1,-1))
    }
    override fun onMeasure(widthMeasureSpec:Int,heightMeasureSpec:Int) {
        super.onMeasure(widthMeasureSpec,heightMeasureSpec)
        val r=VideoGeometry.bounds(measuredWidth.toFloat(),measuredHeight.toFloat(),aspect,zoom)
        movie.measure(MeasureSpec.makeMeasureSpec(r.width.toInt(),MeasureSpec.EXACTLY),MeasureSpec.makeMeasureSpec(r.height.toInt(),MeasureSpec.EXACTLY))
    }
    override fun onLayout(changed:Boolean,l:Int,t:Int,r:Int,b:Int) {
        val bounds=VideoGeometry.bounds(width.toFloat(),height.toFloat(),aspect,zoom)
        movie.layout(bounds.left.toInt(),bounds.top.toInt(),bounds.right.toInt(),bounds.bottom.toInt())
        original.layout(0,0,width,height);captions.layout(0,0,width,height)
        val left=bounds.left.coerceAtLeast(0f).toInt();val top=bounds.top.coerceAtLeast(0f).toInt()
        val right=(width-bounds.right).coerceAtLeast(0f).toInt()
        val bottom=maxOf((height-bounds.bottom).toInt(),obstruction).coerceAtLeast(0)
        original.setPadding(left,top,right,bottom)
    }
}

@androidx.annotation.OptIn(markerClass=[androidx.media3.common.util.UnstableApi::class])
@Composable fun NativeVideo(model:PlayerModel,controlsHeight:Float,zoom:Float=1f,videoAspect:Float=16f/9,
    captionDraft:CaptionStyle?=null,onCaptionDrag:(Float,Float)->Unit={_,_->}) {
    val cues by model.cues.collectAsState();val style by model.captionStyle.collectAsState();val version by model.captionVersion.collectAsState()
    val density=androidx.compose.ui.platform.LocalDensity.current.density
    val move by rememberUpdatedState(onCaptionDrag)
    var captionView by remember {mutableStateOf<CaptionView?>(null)}
    Box(Modifier.fillMaxSize()) {
        AndroidView(factory={ctx->VideoFrame(ctx).apply {movie.player=model.player;captionView=captions}},
            modifier=Modifier.fillMaxSize(),onReset=null,onRelease={it.movie.player=null},update={frame->
                val player=frame.movie
                player.subtitleView?.visibility=if(captionDraft==null&&(style.original||cues.any {it.bitmap!=null}))View.VISIBLE else View.GONE
                player.subtitleView?.setBottomPaddingFraction(.02f)
                val overlay=frame.captions
                overlay.videoWidth=(videoAspect*720).toInt().coerceAtLeast(1);overlay.videoHeight=720
                val aspect=videoAspect;val obstruction=(controlsHeight*density).toInt()
                if(frame.aspect!=aspect||frame.zoom!=zoom||frame.obstruction!=obstruction) {
                    frame.aspect=aspect;frame.zoom=zoom;frame.obstruction=obstruction;frame.requestLayout()
                }
                val textCues=if(captionDraft!=null&&cues.none {!it.text.isNullOrBlank()})
                    listOf(Cue.Builder().setText(tr("subtitle_drag_preview")).build()) else cues
                overlay.tag=version
                overlay.videoZoom=zoom
                overlay.cues=if(captionDraft==null&&style.original)emptyList() else textCues
                overlay.style=captionDraft?:style
                overlay.legacy=model.captionOrder(textCues.joinToString("\n"){it.text?.toString().orEmpty()})=="legacy"
                overlay.obstruction=controlsHeight*density
                overlay.editing=captionDraft!=null
                overlay.invalidate()
        })
        if(captionDraft!=null) {
            Box(Modifier.matchParentSize().pointerInput(captionView) {
                val view=captionView?:return@pointerInput
                awaitEachGesture {
                    val down=awaitFirstDown()
                    val anchor=view.dragAnchor(down.position)?:return@awaitEachGesture
                    val first=awaitTouchSlopOrCancellation(down.id){change,_->change.consume()}
                        ?:return@awaitEachGesture
                    fun moveTo(point:Offset){view.normalizedAnchor(point+anchor)?.let {move(it.x,it.y)}}
                    moveTo(first.position)
                    drag(first.id){change->moveTo(change.position);change.consume()}
                }
            })
        }
    }
}

@Composable fun CaptionSettings(model:PlayerModel,onMoveCaption:()->Unit) {
    val style by model.captionStyle.collectAsState();var advanced by remember {mutableStateOf(false)}
    Column(Modifier.fillMaxWidth().heightIn(max=580.dp).verticalScroll(rememberScrollState()).padding(20.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
        SettingsHeader(tr("subtitles_0ee695"),R.drawable.sp_subtitles)
        SettingsSection {
        OutlinedButton(onClick=onMoveCaption,modifier=Modifier.fillMaxWidth()){Text(tr("move_subtitle_touch"))}
        var fonts by remember {mutableStateOf(false)}
        val choices=listOf("vazirmatn" to "Vazirmatn","rounded" to tr("rounded_dots_font"),"system" to tr("system_font"),"serif" to tr("classic_serif"),"lalezar" to "Lalezar-Regular.ttf")
        Text(tr("subtitle_font"),style=MaterialTheme.typography.labelLarge)
        Box {
            OutlinedButton(onClick=guardedClick("Captions.kt:8441f87661"){fonts=true},modifier=Modifier.fillMaxWidth()) {Text(choices.firstOrNull {it.first==style.font}?.second?:"Lalezar-Regular.ttf",Modifier.weight(1f));Icon(Icons.Default.ArrowDropDown,null)}
            DropdownMenu(expanded=fonts,onDismissRequest={fonts=false}) {
                choices.forEach {(key,title)->DropdownMenuItem(text={Text(title)},trailingIcon={if(style.font==key)Icon(Icons.Default.Check,null)},onClick=guardedClick("Captions.kt:6b8cc5de88"){model.setCaptionStyle(style.copy(font=key));fonts=false})}
            }
        }
        Text(tr("subtitle_color"),style=MaterialTheme.typography.labelLarge)
        CaptionColorPicker(style.color){color->
            model.setCaptionStyle(model.captionStyle.value.copy(color=color,original=false))
        }
        Text(tr("subtitle_size"),style=MaterialTheme.typography.labelLarge)
        PlayerSlider(style.size,{model.setCaptionStyle(style.copy(size=it))},valueRange=12f..100f)
        Text(tr("outline_0_da7e40",style.outline.roundToInt()))
        PlayerSlider(style.outline,{model.setCaptionStyle(style.copy(outline=it))},valueRange=0f..8f,steps=7)
        Text(tr("shadow_0_d1c851",style.shadow.roundToInt()))
        PlayerSlider(style.shadow,{model.setCaptionStyle(style.copy(shadow=it))},valueRange=0f..12f,steps=11)
        TextButton(onClick=guardedClick("Captions.kt:47518bc017"){advanced=!advanced}){Text(if(advanced)tr("hide_advanced_4b6c07") else tr("advanced_9f088d"))}
        AnimatedVisibility(
            visible=advanced,
            enter=expandVertically(tween(220),expandFrom=Alignment.Top)+fadeIn(tween(170)),
            exit=shrinkVertically(tween(180),shrinkTowards=Alignment.Top)+fadeOut(tween(140))
        ) {
            Column(Modifier.fillMaxWidth(),verticalArrangement=Arrangement.spacedBy(8.dp)) {
            Text(tr("bottom_anchor_0_ead4a7",(style.y*100).toInt()));PlayerSlider(style.y,{model.setCaptionStyle(style.copy(y=it))})
            Text(tr("horizontal_anchor_9a6f68"));PlayerSlider(style.x,{model.setCaptionStyle(style.copy(x=it))})
            Row {Text(tr("keep_original_subtitle_styling_8e91d9"),Modifier.weight(1f));Switch(style.original,guardedToggle("subtitle-original"){model.setCaptionStyle(style.copy(original=it))})}
            TextButton(onClick=guardedClick("Captions.kt:295773c302"){model.setCaptionOrder(if(model.captionOrder()=="legacy")"standard" else "legacy")}){Text(tr("text_order_c56621")+model.captionOrder())}
            }
        }
        TextButton(onClick=guardedClick("Captions.kt:015cf095dd"){model.setCaptionStyle(CaptionStyle())}){Text(tr("reset_appearance_54ba48"))}
        }
    }
}

private val captionColors = listOf(
    "caption_purple" to CAPTION_PURPLE,
    "white_3495e7" to NativeColor.WHITE,
    "yellow_19dd83" to NativeColor.YELLOW,
    "caption_lavender" to 0xFFB2A1FF.toInt(),
    "caption_mint" to 0xFF80CBC4.toInt(),
    "caption_coral" to 0xFFFFB4AB.toInt(),
    "caption_cyan" to NativeColor.CYAN
)

private fun captionHex(color:Int):String = String.format(Locale.ROOT,"#%06X",color and 0xFFFFFF)

@Composable private fun CaptionSwatch(color:Int) {
    Surface(
        modifier=Modifier.size(28.dp,20.dp),
        shape=MaterialTheme.shapes.extraSmall,
        color=Color(color),
        border=BorderStroke(1.dp,MaterialTheme.colorScheme.outline)
    ) {}
}

@Composable private fun CaptionColorPicker(color:Int,onColor:(Int)->Unit) {
    var expanded by remember {mutableStateOf(false)}
    var custom by remember {mutableStateOf(false)}
    val selected=captionColors.firstOrNull {it.second==color}
    Box(Modifier.fillMaxWidth()) {
        OutlinedButton(onClick={expanded=true},modifier=Modifier.fillMaxWidth()) {
            CaptionSwatch(color)
            Spacer(Modifier.width(12.dp))
            Text(selected?.let {tr(it.first)}?:captionHex(color),Modifier.weight(1f))
            Icon(Icons.Default.ArrowDropDown,null)
        }
        DropdownMenu(expanded,{expanded=false}) {
            captionColors.forEach { (name,value)->
                DropdownMenuItem(
                    text={Text(tr(name))},
                    leadingIcon={CaptionSwatch(value)},
                    trailingIcon={if(color==value)Icon(Icons.Default.Check,null)},
                    onClick={expanded=false;onColor(value)}
                )
            }
            HorizontalDivider()
            DropdownMenuItem(text={Text(tr("caption_custom_color"))},onClick={expanded=false;custom=true})
        }
    }
    if(custom) {
        var hex by remember(color) {mutableStateOf(captionHex(color))}
        val rgb=hex.trim().removePrefix("#").takeIf {it.matches(Regex("[0-9a-fA-F]{6}"))}?.toInt(16)
        val preview=rgb?.or(0xFF000000.toInt())
        AlertDialog(
            modifier=Modifier.panelEntrance(),
            onDismissRequest={custom=false},
            title={Text(tr("caption_custom_color"))},
            text={
                OutlinedTextField(
                    value=hex,onValueChange={hex=it},singleLine=true,
                    label={Text(tr("caption_hex_color"))},
                    textStyle=TextStyle(fontFamily=FontFamily.Monospace,textDirection=TextDirection.Ltr),
                    leadingIcon={CaptionSwatch(preview?:color)},
                    supportingText={Text(tr("caption_hex_hint"))},
                    isError=preview==null
                )
            },
            confirmButton={TextButton(enabled=preview!=null,onClick={preview?.let(onColor);custom=false}){Text(tr("apply_31e392"))}},
            dismissButton={TextButton(onClick={custom=false}){Text(tr("cancel_19766e"))}}
        )
    }
}
