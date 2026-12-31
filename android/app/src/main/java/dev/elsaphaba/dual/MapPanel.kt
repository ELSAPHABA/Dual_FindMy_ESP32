package dev.elsaphaba.dual

import android.graphics.drawable.GradientDrawable
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.doOnLayout
import org.osmdroid.config.Configuration
import org.osmdroid.tileprovider.tilesource.XYTileSource
import org.osmdroid.util.BoundingBox
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.TilesOverlay
import org.osmdroid.views.CustomZoomButtonsController
import java.io.File
import java.util.Locale

data class Camera(val center: GeoPoint, val zoom: Double)
val Fix.point get() = GeoPoint(lat, lon)

private fun MapView.pin(point: GeoPoint, name: String, color: Int, size: Int, anchor: Float = 0.5f, tap: () -> Unit) {
    val scale = resources.displayMetrics.density
    overlays.add(Marker(this).apply {
        position = point
        title = name
        setAnchor(anchor, 0.5f)
        icon = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(color)
            setStroke(((if (size < 20) 2 else 3) * scale).toInt(), android.graphics.Color.WHITE)
            setSize((size * scale).toInt(), (size * scale).toInt())
        }
        setOnMarkerClickListener { _, _ -> tap(); true }
    })
}

private fun MapView.frame(points: List<GeoPoint>) {
    if (points.isEmpty()) return
    doOnLayout {
        if (points.distinct().size == 1) {
            controller.setZoom(16.0)
            controller.setCenter(points.first())
        } else {
            val margin = (132 * resources.displayMetrics.density).toInt().coerceAtMost(minOf(width, height) / 3)
            zoomToBoundingBox(BoundingBox.fromGeoPoints(points), false, margin)
            if (zoomLevelDouble > 17.0) controller.setZoom(17.0)
        }
    }
}

@Composable
fun MapPanel(vm: Dashboard) {
    val context = LocalContext.current
    val dark = isSystemInDarkTheme()
    val uri = LocalUriHandler.current
    val phone = if (vm.showPhone) phoneLocation() else null
    val here = phone?.let { GeoPoint(it.latitude, it.longitude) }
    val device = vm.selected
    val data = vm.reports
    val historyMode = vm.historyMode && device != null
    var picked by remember(vm.overview) { mutableStateOf<Pair<Device, Fix>?>(null) }
    val focused = picked?.takeIf { historyMode && it.first == device && data?.history?.contains(it.second) == true }
        ?.second ?: data?.fixes?.firstOrNull()
    var details by remember(device) { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    val map = remember(context, dark) {
        Configuration.getInstance().apply {
            userAgentValue = "DualFindMy/0.1 (dev.elsaphaba.dual; https://github.com/ELSAPHABA/Dual_FindMy_ESP32)"
            osmdroidBasePath = File(context.cacheDir, "osm")
            osmdroidTileCache = File(osmdroidBasePath, "tiles").apply { mkdirs() }
            expirationExtendedDuration = 7L * 86400000
        }
        MapView(context).apply {
            setTileSource(XYTileSource("OSM", 0, 19, 256, ".png", arrayOf("https://tile.openstreetmap.org/")))
            if (dark) overlayManager.tilesOverlay.setColorFilter(TilesOverlay.INVERT_COLORS)
            setMultiTouchControls(true)
            zoomController.setVisibility(CustomZoomButtonsController.Visibility.NEVER)
            val initial = vm.camera ?: Camera(GeoPoint(36.4, 127.8), 6.0)
            controller.setZoom(initial.zoom)
            controller.setCenter(initial.center)
        }
    }
    DisposableEffect(map) {
        onDispose {
            if (vm.signedIn) vm.camera = Camera(GeoPoint(map.mapCenter), map.zoomLevelDouble)
            map.onDetach()
        }
    }

    val pins = if (historyMode) {
        remember(device, data) { data?.history.orEmpty().map { device to it } }
    } else vm.readings.flatMap { (owner, reports) -> reports.fixes.map { owner to it } }
    val selectedPin = if (historyMode && focused != null) device to focused else null
    val apple = Source.APPLE.tint.toArgb()
    val google = Source.GOOGLE.tint.toArgb()
    val choose: (Device, Fix) -> Unit = { owner, fix ->
        val zoom = historyMode && owner == device
        vm.showHistory(owner)
        picked = owner to fix
        details = false
        if (zoom) {
            map.controller.setZoom(16.0)
            map.controller.setCenter(fix.point)
        }
    }
    val latest = {
        picked = null
        vm.showLatest()
    }
    BackHandler(enabled = historyMode && !details && !menu) { latest() }

    LaunchedEffect(map, pins, selectedPin, here, historyMode) {
        map.overlays.clear()
        if (here != null) map.pin(here, "내 위치", 0xffffa13b.toInt(), 22) { map.controller.animateTo(here) }
        // Split coincident Apple and Google markers while keeping their coordinates intact.
        val positions = pins.groupBy { it.second.lat to it.second.lon }
        val shared = positions.filterValues { group -> group.any { it.second.source != group.first().second.source } }
        val newest = data?.fixes.orEmpty()
        val ordered = pins.sortedBy { (_, fix) ->
            when {
                fix == selectedPin?.second -> 2
                fix in newest -> 1
                else -> 0
            }
        }
        for ((owner, fix) in ordered) {
            val isApple = fix.source == Source.APPLE
            val anchor = if ((fix.lat to fix.lon) !in shared) 0.5f else if (isApple) 1f else 0f
            val size = when {
                (owner to fix) == selectedPin -> 32
                !historyMode || fix in newest -> 24
                else -> 14
            }
            map.pin(fix.point, "${owner.name} · ${fix.source.label}", if (isApple) apple else google,
                size, anchor) { choose(owner, fix) }
        }
        map.invalidate()
    }
    var framed by remember(map) { mutableIntStateOf(if (vm.camera != null) vm.overview else -1) }
    var previousMode by remember(map) { mutableStateOf(if (historyMode) device else null) }
    val target = if (historyMode) device else null
    LaunchedEffect(map, vm.overview, pins, here != null, target) {
        if (pins.isNotEmpty() && (framed != vm.overview || previousMode != target)) {
            map.frame(pins.map { it.second.point })
            framed = vm.overview
            previousMode = target
        } else if (pins.isEmpty() && here != null) map.frame(listOf(here))
    }

    Box(Modifier.fillMaxSize()) {
        key(map) { AndroidView(factory = { map }, modifier = Modifier.fillMaxSize()) }
        Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Box(Modifier.weight(1f)) {
                Surface(shape = Rounded, shadowElevation = 4.dp,
                    onClick = {
                        if (!vm.signedIn) vm.settings = true
                        else if (device == null) vm.deviceTab = true
                        else menu = true
                    }) {
                    Row(Modifier.padding(horizontal = 16.dp).height(52.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.LocationOn, null, tint = Accent)
                        Spacer(Modifier.width(8.dp))
                        Text(device?.name ?: "Dual FindMy", Modifier.weight(1f), fontWeight = FontWeight.Bold,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Icon(Icons.Default.ArrowDropDown, "기기 선택")
                    }
                }
                DropdownMenu(menu, onDismissRequest = { menu = false }) {
                    DropdownMenuItem(text = { Text("전체 기기  ${vm.devices.size}") }, onClick = {
                        menu = false
                        if (historyMode) latest() else map.frame(pins.map { it.second.point })
                    })
                    vm.devices.forEach { owner ->
                        DropdownMenuItem(text = { Text(owner.name) }, onClick = {
                            menu = false
                            picked = null
                            vm.showHistory(owner)
                            if (historyMode && owner == device) map.frame(pins.map { it.second.point })
                        })
                    }
                }
            }
            FloatingActionButton(onClick = { vm.settings = true }, containerColor = MaterialTheme.colorScheme.surface) {
                Icon(Icons.Default.Settings, "설정")
            }
        }

        if (vm.signedIn && device != null) {
            Surface(modifier = Modifier.align(Alignment.TopStart).padding(start = 14.dp, top = 78.dp),
                shape = Rounded, shadowElevation = 2.dp) {
                Row(Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(if (historyMode) period(vm.days) else "최신 위치", fontSize = 13.sp, color = Ink)
                    for (source in Source.entries) {
                        Text("● " + source.label + if (historyMode) " " + pins.count { it.second.source == source } else "",
                            fontSize = 13.sp, fontWeight = FontWeight.Bold, color = source.tint)
                    }
                }
            }
        }

        Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(horizontal = 14.dp),
            horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (historyMode) FilledTonalButton(onClick = latest) { Text("전체 기기") }
            SmallFloatingActionButton(onClick = {
                if (here == null) vm.settings = true else {
                    map.controller.setZoom(16.0)
                    map.controller.animateTo(here)
                }
            }, containerColor = MaterialTheme.colorScheme.surface) {
                Icon(Icons.Default.LocationOn, "내 위치", tint = if (here != null) Color(0xffde7915) else Muted)
            }
            SmallFloatingActionButton(onClick = { if (vm.signedIn) vm.refresh() else vm.settings = true }) {
                Icon(Icons.Default.Refresh, "새로고침")
            }
            Surface(modifier = Modifier.fillMaxWidth(), shape = Rounded, shadowElevation = 4.dp, onClick = {
                when {
                    !vm.signedIn -> vm.settings = true
                    device == null -> vm.deviceTab = true
                    data == null -> vm.refresh()
                    else -> details = true
                }
            }) {
                Column(Modifier.padding(horizontal = 18.dp, vertical = 12.dp)) {
                    val fix = focused
                    Text(device?.name ?: if (vm.signedIn) "기기 추가" else "연결 설정",
                        fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    when {
                        fix != null -> Text("${fix.source.label} · ${fix.date()}", color = fix.source.tint, fontSize = 14.sp)
                        vm.busy -> Text("기기 위치를 조회하고 있습니다…")
                        !vm.signedIn -> Text("설정에서 조회 서버와 계정을 연결하세요.")
                        device == null -> Text("기기 탭에서 조회할 기기를 등록하세요.")
                        data == null -> Text("새로고침을 눌러 위치를 조회하세요.")
                        else -> Text("위치 보고 없음 · 서비스 상태 보기")
                    }
                }
            }
            Text("© OpenStreetMap contributors", fontSize = 12.sp, color = Ink,
                modifier = Modifier.background(MaterialTheme.colorScheme.surface)
                    .clickable { runCatching { uri.openUri("https://www.openstreetmap.org/copyright") } }
                    .padding(horizontal = 5.dp))
        }
    }
    if (details && data != null && device != null) {
        ReportDetails(vm, device, data, focused, { details = false }) { choose(device, it) }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ReportDetails(vm: Dashboard, device: Device, data: Reports, fix: Fix?, close: () -> Unit, choose: (Fix) -> Unit) {
    ModalBottomSheet(onDismissRequest = close) {
        LazyColumn(contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item { Text("${device.name} · ${period(vm.days)}", fontWeight = FontWeight.Bold) }
            if (fix != null) item {
                Text("${fix.date()}  " + String.format(Locale.US, "%.6f, %.6f", fix.lat, fix.lon))
                if (vm.addresses) Address(fix)
            }
            items(listOf(data.apple, data.google)) { reading ->
                ReportCard(reading, reading.fix != null && reading.fix == fix,
                    data.fixes.firstOrNull() == reading.fix) { reading.fix?.let(choose) }
            }
            if (data.history.size > data.fixes.size) {
                item { Text("위치 기록  ${data.history.size}건", fontWeight = FontWeight.Bold) }
                items(data.history) { item ->
                    TextButton(onClick = { choose(item) }) {
                        Text("${item.source.label}  ${item.date()}", color = item.source.tint)
                    }
                }
            }
        }
    }
}
