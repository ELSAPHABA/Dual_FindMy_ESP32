package dev.elsaphaba.dual

import android.graphics.drawable.GradientDrawable
import android.view.MotionEvent
import android.location.Location
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import org.osmdroid.config.Configuration
import org.osmdroid.tileprovider.tilesource.XYTileSource
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.TilesOverlay
import org.osmdroid.views.CustomZoomButtonsController
import java.io.File

@Composable
fun MapPanel(fixes: List<Fix>, focused: Fix?, phone: Location?, enabled: Boolean, enable: () -> Unit) {
    val here = phone?.let { GeoPoint(it.latitude, it.longitude) }
    val center = focused?.let { GeoPoint(it.lat, it.lon) } ?: here ?: return
    val label = focused?.source?.label ?: "내 휴대전화"
    val tint = focused?.source?.tint ?: Color(0xffffa13b)
    val colors = fixes.associateWith { it.source.tint.toArgb() }
    val ink = Color(0xff123b46)
    val dark = isSystemInDarkTheme()
    val uri = LocalUriHandler.current
    Box(Modifier.fillMaxWidth().clip(Rounded).background(ink)) {
        if (!enabled) {
            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("$label 위치", color = Color.White, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                Text("지도를 열면 표시 영역과 IP 주소가 OpenStreetMap 타일 서버에 전달됩니다. 좌표는 아래에서 바로 확인할 수 있습니다.",
                    color = Color(0xffd0e9e6), fontSize = 14.sp)
                Button(onClick = enable, colors = ButtonDefaults.buttonColors(Color(0xff8cf0d2), Ink)) {
                    Text("이번 로그인 동안 지도 보기")
                }
            }
        } else {
            key(focused, fixes, dark) {
                var map by remember { mutableStateOf<MapView?>(null) }
                var phoneMarker by remember { mutableStateOf<Marker?>(null) }
                AndroidView(modifier = Modifier.fillMaxWidth().height(300.dp),
                    factory = { context ->
                        Configuration.getInstance().apply {
                            userAgentValue = "DualFindMy/0.1 (dev.elsaphaba.dual; https://github.com/ELSAPHABA/Dual_FindMy_ESP32)"
                            osmdroidBasePath = File(context.cacheDir, "osm")
                            osmdroidTileCache = File(osmdroidBasePath, "tiles").apply { mkdirs() }
                            expirationExtendedDuration = 7L * 86400000
                        }
                        object : MapView(context) {
                            override fun dispatchTouchEvent(event: MotionEvent): Boolean {
                                parent?.requestDisallowInterceptTouchEvent(true)
                                return super.dispatchTouchEvent(event)
                            }
                        }.apply {
                            setTileSource(XYTileSource("OSM", 0, 19, 256, ".png", arrayOf("https://tile.openstreetmap.org/")))
                            if (dark) overlayManager.tilesOverlay.setColorFilter(TilesOverlay.INVERT_COLORS)
                            setMultiTouchControls(true)
                            zoomController.setVisibility(CustomZoomButtonsController.Visibility.NEVER)
                            controller.setZoom(16.0)
                            controller.setCenter(center)
                            map = this
                            val scale = resources.displayMetrics.density
                            fixes.sortedBy { it == focused }.forEach { fix ->
                                val size = ((if (fix == focused) 26 else 16) * scale).toInt()
                                overlays.add(Marker(this).apply {
                                    position = GeoPoint(fix.lat, fix.lon)
                                    title = fix.source.label
                                    setAnchor(0.5f, 0.5f)
                                    icon = GradientDrawable().apply {
                                        shape = GradientDrawable.OVAL
                                        setColor(colors.getValue(fix))
                                        setStroke((3 * scale).toInt(), android.graphics.Color.WHITE)
                                        setSize(size, size)
                                    }
                                })
                            }
                        }
                    }, update = { view ->
                        val marker = phoneMarker ?: Marker(view).apply {
                            title = "내 휴대전화"
                            setAnchor(0.5f, 0.5f)
                            val scale = view.resources.displayMetrics.density
                            icon = GradientDrawable().apply {
                                shape = GradientDrawable.OVAL
                                setColor(0xffffa13b.toInt())
                                setStroke((3 * scale).toInt(), android.graphics.Color.WHITE)
                                setSize((22 * scale).toInt(), (22 * scale).toInt())
                            }
                            phoneMarker = this
                            view.overlays.add(this)
                        }
                        marker.isEnabled = here != null
                        if (here != null) marker.position = here
                        view.invalidate()
                    }, onRelease = { it.onDetach() })
                if (here != null) FilledTonalButton(
                    onClick = { map?.controller?.animateTo(here) },
                    modifier = Modifier.align(Alignment.TopEnd).padding(8.dp)
                ) { Text("내 위치") }
            }
            Text(label, color = if (tint.luminance() > 0.4f) ink else Color.White, fontWeight = FontWeight.Bold,
                modifier = Modifier.padding(10.dp).background(tint, Rounded).padding(horizontal = 12.dp, vertical = 6.dp))
            Text("© OpenStreetMap contributors", fontSize = 12.sp, color = ink,
                modifier = Modifier.align(Alignment.BottomEnd).background(Color.White)
                    .clickable { runCatching { uri.openUri("https://www.openstreetmap.org/copyright") } }
                    .padding(horizontal = 6.dp, vertical = 3.dp))
        }
    }
}
