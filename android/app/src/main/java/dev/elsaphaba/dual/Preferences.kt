package dev.elsaphaba.dual

import android.Manifest.permission.ACCESS_COARSE_LOCATION
import android.Manifest.permission.ACCESS_FINE_LOCATION
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.location.Geocoder
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

fun period(days: Int) = if (days == 0) "최신 위치만" else "최근 ${days}일"

@Composable
private fun Option(label: String, value: Boolean, change: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().toggleable(value, role = Role.Switch, onValueChange = change),
        verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(checked = value, onCheckedChange = null)
    }
}

@Composable
fun Preferences(vm: Dashboard) {
    val context = LocalContext.current
    var denied by remember { mutableStateOf(false) }
    val permissions = rememberLauncherForActivityResult(RequestMultiplePermissions()) {
        val allowed = context.checkSelfPermission(ACCESS_COARSE_LOCATION) == PERMISSION_GRANTED
        denied = !allowed
        vm.options(phone = allowed)
    }
    Text("위치 조회", fontWeight = FontWeight.Bold, color = Accent)
    Option("시작 시 자동 조회", vm.autoFetch) { vm.options(auto = it) }
    Option("이 기기의 위치 표시", vm.showPhone) {
        denied = false
        if (it) permissions.launch(arrayOf(ACCESS_COARSE_LOCATION, ACCESS_FINE_LOCATION))
        else vm.options(phone = false)
    }
    if (denied) Text("휴대전화 위치를 표시하려면 앱에 위치 권한을 허용하세요.", color = Muted)
    Option("위치를 주소로 표시", vm.addresses) { vm.options(geocode = it) }
    Text("주소 변환을 켜면 선택한 보고의 좌표가 Android 주소 검색 서비스로 전달될 수 있습니다.", color = Muted)
    var expanded by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text("기기 위치 조회 기간", Modifier.weight(1f))
        Box {
            OutlinedButton(onClick = { expanded = true }, enabled = !vm.busy) { Text(period(vm.days) + "  ▾") }
            DropdownMenu(expanded, onDismissRequest = { expanded = false }) {
                for (day in 0..7) DropdownMenuItem(text = { Text(period(day)) }, onClick = {
                    expanded = false
                    vm.options(range = day)
                })
            }
        }
    }
}

@Composable
fun phoneLocation(): Location? {
    val context = LocalContext.current
    var position by remember { mutableStateOf<Location?>(null) }
    LifecycleResumeEffect(context) {
        val manager = context.getSystemService(LocationManager::class.java)
        val listener = object : LocationListener {
            override fun onLocationChanged(location: Location) { position = location }
            override fun onProviderDisabled(provider: String) { position = null }
            override fun onProviderEnabled(provider: String) {}
            @Deprecated("Legacy Android")
            override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
        }
        if (context.checkSelfPermission(ACCESS_COARSE_LOCATION) == PERMISSION_GRANTED) {
            val providers = manager.getProviders(true)
            for (provider in listOf(LocationManager.NETWORK_PROVIDER, LocationManager.GPS_PROVIDER)) {
                if (provider in providers) try {
                    manager.requestLocationUpdates(provider, 5000L, 5f, listener)
                } catch (_: SecurityException) {
                    // The precise location permission can be revoked independently.
                }
            }
        }
        onPauseOrDispose {
            manager.removeUpdates(listener)
            position = null
        }
    }
    return position
}

@Composable
@Suppress("DEPRECATION")
fun Address(fix: Fix) {
    val context = LocalContext.current
    var address by remember(fix) { mutableStateOf("주소 확인 중…") }
    LaunchedEffect(fix) {
        address = withContext(Dispatchers.IO) {
            runCatching { Geocoder(context).getFromLocation(fix.lat, fix.lon, 1)?.firstOrNull()?.getAddressLine(0) }
                .getOrNull() ?: "주소를 확인할 수 없습니다"
        }
    }
    Text(address, color = Muted)
}
