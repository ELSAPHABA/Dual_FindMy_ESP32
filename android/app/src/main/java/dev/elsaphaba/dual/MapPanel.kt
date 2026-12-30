package dev.elsaphaba.dual

import android.graphics.drawable.GradientDrawable
import android.view.MotionEvent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.key
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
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
import org.osmdroid.views.CustomZoomButtonsController
import java.io.File

@Composable
fun MapPanel(fixes: List<Fix>, focused: Fix, enabled: Boolean, enable: () -> Unit) {
    val uri = LocalUriHandler.current
    Box(Modifier.fillMaxWidth().clip(Rounded).background(Ink)) {
        if (!enabled) {
            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("${focused.source.label} 위치", color = Color.White, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                Text("지도를 열면 표시 영역과 IP 주소가 OpenStreetMap 타일 서버에 전달됩니다. 좌표는 아래에서 바로 확인할 수 있습니다.",
                    color = Color(0xffd0e9e6), fontSize = 14.sp)
                Button(onClick = enable, colors = ButtonDefaults.buttonColors(Color(0xff8cf0d2), Ink)) {
                    Text("이번 로그인 동안 지도 보기")
                }
            }
        } else {
            key(focused) {
                AndroidView(modifier = Modifier.fillMaxWidth().height(260.dp),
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
                            setMultiTouchControls(true)
                            zoomController.setVisibility(CustomZoomButtonsController.Visibility.NEVER)
                            controller.setZoom(16.0)
                            controller.setCenter(GeoPoint(focused.lat, focused.lon))
                            val scale = resources.displayMetrics.density
                            fixes.sortedBy { it == focused }.forEach { fix ->
                                val size = ((if (fix == focused) 26 else 16) * scale).toInt()
                                overlays.add(Marker(this).apply {
                                    position = GeoPoint(fix.lat, fix.lon)
                                    title = fix.source.label
                                    setAnchor(0.5f, 0.5f)
                                    icon = GradientDrawable().apply {
                                        shape = GradientDrawable.OVAL
                                        setColor(fix.source.tint.toArgb())
                                        setStroke((3 * scale).toInt(), android.graphics.Color.WHITE)
                                        setSize(size, size)
                                    }
                                })
                            }
                        }
                    }, onRelease = { it.onDetach() })
            }
            Text(focused.source.label, color = Color.White, fontWeight = FontWeight.Bold,
                modifier = Modifier.padding(10.dp).background(focused.source.tint, Rounded).padding(horizontal = 12.dp, vertical = 6.dp))
            Text("© OpenStreetMap contributors", fontSize = 12.sp, color = Ink,
                modifier = Modifier.align(Alignment.BottomEnd).background(Color.White)
                    .clickable { runCatching { uri.openUri("https://www.openstreetmap.org/copyright") } }
                    .padding(horizontal = 6.dp, vertical = 3.dp))
        }
    }
}
