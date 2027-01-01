package dev.elsaphaba.dual

import android.net.Uri
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.OpenDocument
import androidx.activity.viewModels
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

val Ink @Composable get() = MaterialTheme.colorScheme.onSurface
val Accent @Composable get() = MaterialTheme.colorScheme.primary
val Muted @Composable get() = MaterialTheme.colorScheme.onSurfaceVariant
val Source.tint @Composable get() = if (this == Source.APPLE) Accent else MaterialTheme.colorScheme.tertiary
val Rounded = RoundedCornerShape(18.dp)

class MainActivity : ComponentActivity() {
    private val model by viewModels<Dashboard>()
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        setContent {
            val scheme = if (isSystemInDarkTheme()) darkColorScheme(
                primary = Color(0xff9ec2ff), onPrimary = Color(0xff002e69), tertiary = Color(0xffff99cc),
                primaryContainer = Color(0xff174583), onPrimaryContainer = Color(0xffdeebff),
                secondary = Color(0xffb5cdff), onSecondary = Color(0xff092d60),
                secondaryContainer = Color(0xff223e6c), onSecondaryContainer = Color(0xffdbe8ff),
                surface = Color(0xff151e30), background = Color(0xff0b1220),
                onBackground = Color(0xffedf3ff), onSurface = Color(0xffedf3ff),
                onSurfaceVariant = Color(0xffb4c4df), surfaceTint = Color(0xff9ec2ff)
            ) else lightColorScheme(
                primary = Color(0xff1658ce), onPrimary = Color.White, tertiary = Color(0xffb11569),
                primaryContainer = Color(0xffdbe8ff), onPrimaryContainer = Color(0xff063a86),
                secondary = Color(0xff2459a2), onSecondary = Color.White,
                secondaryContainer = Color(0xffdae8ff), onSecondaryContainer = Color(0xff103b7c),
                surface = Color.White, background = Color(0xfff3f6fc), onSurface = Color(0xff122440),
                onBackground = Color(0xff122440), onSurfaceVariant = Color(0xff506381),
                surfaceTint = Color(0xff1658ce), outline = Color(0xff8092b1)
            )
            MaterialTheme(colorScheme = scheme) {
                Scaffold(containerColor = scheme.background, bottomBar = {
                    if (!model.settings && model.draft == null) NavigationBar(containerColor = scheme.surface) {
                        NavigationBarItem(!model.deviceTab, { model.deviceTab = false },
                            icon = { Icon(Icons.Default.LocationOn, null) }, label = { Text("지도") })
                        NavigationBarItem(model.deviceTab, { model.deviceTab = true },
                            icon = { Icon(Icons.AutoMirrored.Filled.List, null) }, label = { Text("기기") })
                    }
                }) { inset ->
                    Column(Modifier.padding(inset).consumeWindowInsets(inset).imePadding()) {
                        if (model.settings || model.deviceTab || model.draft != null) Header(model)
                        if (model.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                        if (model.error.isNotBlank() && model.draft == null) {
                            Text(model.error, Modifier.padding(horizontal = 22.dp, vertical = 8.dp),
                                color = MaterialTheme.colorScheme.error)
                        }
                        when {
                            model.settings -> Settings(model)
                            model.draft != null -> Editor(model)
                            !model.deviceTab -> MapPanel(model)
                            !model.signedIn -> Page {
                                Title("내 기기")
                                Text("설정에서 조회 서버와 계정을 연결하세요.", color = Muted)
                                Button(onClick = { model.settings = true }) { Text("연결 설정") }
                            }
                            else -> Home(model)
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun filePicker(callback: (Uri) -> Unit): () -> Unit {
    val launcher = rememberLauncherForActivityResult(OpenDocument()) { it?.let(callback) }
    return { launcher.launch(arrayOf("*/*")) }
}

@Composable
private fun Header(vm: Dashboard) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (vm.settings) IconButton(onClick = { vm.settings = false }) {
            Icon(Icons.AutoMirrored.Filled.ArrowBack, "뒤로")
        } else Icon(painterResource(R.drawable.radar), null,
            Modifier.size(36.dp).clip(RoundedCornerShape(11.dp)), tint = Color.Unspecified)
        Spacer(Modifier.width(10.dp))
        Text(if (vm.settings) "설정" else "Dual FindMy", fontWeight = FontWeight.ExtraBold, fontSize = 21.sp, color = Ink,
            modifier = Modifier.weight(1f))
        if (!vm.settings && vm.draft == null) IconButton(onClick = { vm.settings = true }) {
            Icon(Icons.Default.Settings, "설정")
        }
    }
}

@Composable
private fun Page(content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp), content = content)
}

@Composable
private fun Title(text: String) {
    Text(text, color = Ink, fontSize = 26.sp, fontWeight = FontWeight.Bold)
}

@Composable
private fun LoginOption(label: String, checked: Boolean, enabled: Boolean, change: (Boolean) -> Unit) {
    Row(Modifier.toggleable(checked, enabled = enabled, role = Role.Checkbox, onValueChange = change)
        .heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
        Checkbox(checked, onCheckedChange = null, enabled = enabled)
        Text(label, Modifier.padding(start = 8.dp))
    }
}

@Composable
private fun Settings(vm: Dashboard) {
    val pick = filePicker(vm::certificate)
    var password by remember(vm.address, vm.username, vm.cert) { mutableStateOf("") }
    var confirmHttp by remember { mutableStateOf(false) }
    val http = vm.address.trim().startsWith("http://")
    val connect = { vm.login(password) }
    BackHandler { vm.settings = false }
    Page {
        Text("엔드포인트", fontWeight = FontWeight.Bold, color = Accent)
        if (vm.signedIn) {
            Text(vm.address)
            if (http) Text("HTTP · 암호화되지 않은 연결", color = MaterialTheme.colorScheme.error)
            Text("계정", fontWeight = FontWeight.Bold, color = Accent)
            Text(vm.username)
            OutlinedButton(onClick = vm::logout) { Text("로그아웃 및 연결 변경") }
        } else {
            LaunchedEffect(vm.address, vm.username, vm.cert, vm.rememberAccount) {
                val saved = vm.savedPassword()
                if (password.isEmpty() && saved != null) password = saved
            }
            OutlinedTextField(vm.address, { vm.address = it; vm.cert = null },
                label = { Text("서버 주소") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(), enabled = !vm.busy)
            if (http) {
                Text("HTTP는 비밀번호, 세션, 위치 정보를 평문으로 전송합니다.", color = MaterialTheme.colorScheme.error)
            } else {
                Text("HTTPS 권장 · 자체 서명 서버는 신뢰하는 PC의 cert.pem을 선택하세요.", color = Muted)
                vm.cert?.let { Text("SHA-256  " + hash(it).take(16), color = Accent) }
                Row {
                    OutlinedButton(onClick = pick, enabled = !vm.busy) { Text("인증서 선택") }
                    if (vm.cert != null) TextButton(onClick = { vm.cert = null }, enabled = !vm.busy) {
                        Text("선택 해제")
                    }
                }
            }
            HorizontalDivider()
            Text("계정", fontWeight = FontWeight.Bold, color = Accent)
            OutlinedTextField(vm.username, { vm.username = it }, label = { Text("아이디") },
                singleLine = true, modifier = Modifier.fillMaxWidth(), enabled = !vm.busy)
            OutlinedTextField(password, { password = it }, label = { Text("비밀번호") },
                singleLine = true, modifier = Modifier.fillMaxWidth(), enabled = !vm.busy,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(24.dp)) {
                LoginOption("계정 저장", vm.rememberAccount, !vm.busy) { vm.rememberAccount(it) }
                LoginOption("자동 로그인", vm.autoLogin, !vm.busy) { vm.autoLogin = it }
            }
            if (vm.rememberAccount) {
                Text("이 기기에 아이디와 암호화된 비밀번호를 저장합니다.", color = Muted)
            }
            Button(onClick = { if (http) confirmHttp = true else connect() },
                enabled = !vm.busy && vm.username.isNotBlank() && password.isNotBlank(),
                modifier = Modifier.fillMaxWidth().height(52.dp), shape = RoundedCornerShape(13.dp)) {
                Text("로그인", fontWeight = FontWeight.Bold)
            }
        }
        HorizontalDivider()
        Preferences(vm)
    }
    if (confirmHttp) Confirm("HTTP로 연결할까요?", "${vm.address}로 계정과 위치가 암호화 없이 전송됩니다. 신뢰하는 시험망에서만 사용하세요.",
        { confirmHttp = false }, { confirmHttp = false; connect() })
}

@Composable
private fun Editor(vm: Dashboard) {
    val d = vm.draft ?: return
    val new = d.id.isEmpty()
    var removing by remember { mutableStateOf(false) }
    val cancel = { vm.draft = null; vm.error = "" }
    BackHandler { if (!vm.busy) cancel() }
    Page {
        Title(if (new) "기기 추가" else "기기 편집")
        Text("조회할 네트워크의 ID를 하나 이상 입력하세요. 개인키는 기기 등록 후 따로 가져옵니다.", color = Muted)
        OutlinedTextField(d.name, { vm.draft = d.copy(name = it) }, label = { Text("기기 이름") },
            singleLine = true, enabled = !vm.busy, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(d.apple.orEmpty(), { vm.draft = d.copy(apple = it) },
            label = { Text("Apple 조회 ID") }, singleLine = true, enabled = !vm.busy, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(d.google.orEmpty(), { vm.draft = d.copy(google = it) },
            label = { Text("Google 등록 ID") }, singleLine = true, enabled = !vm.busy, modifier = Modifier.fillMaxWidth())
        if (vm.error.isNotEmpty()) Text(vm.error, color = MaterialTheme.colorScheme.error)
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedButton(onClick = cancel, enabled = !vm.busy) { Text("취소") }
            Button(onClick = {
                vm.save(d.copy(name = d.name.trim(), apple = d.apple?.trim()?.ifEmpty { null },
                    google = d.google?.trim()?.ifEmpty { null }))
            }, enabled = !vm.busy && d.name.isNotBlank() && (!d.apple.isNullOrBlank() || !d.google.isNullOrBlank()),
                modifier = Modifier.weight(1f)) { Text("저장") }
        }
        if (!new) TextButton(onClick = { removing = true }, enabled = !vm.busy) {
            Text("기기 등록 해제", color = MaterialTheme.colorScheme.error)
        }
    }
    if (removing) Confirm("기기 등록 해제", "조회 서버에서만 삭제됩니다. 외부 계정 등록, 앱에 저장한 키와 ESP32 송신은 유지됩니다.",
        { removing = false }, { removing = false; vm.delete(d) })
}

@Composable
private fun Confirm(title: String, detail: String, close: () -> Unit, confirm: () -> Unit) {
    AlertDialog(onDismissRequest = close, title = { Text(title) }, text = { Text(detail) },
        confirmButton = { TextButton(onClick = confirm) { Text("확인") } },
        dismissButton = { TextButton(onClick = close) { Text("취소") } })
}

@Composable
private fun Home(vm: Dashboard) {
    val registration = filePicker(vm::registration)
    val pick = filePicker(vm::changeKey)
    var remove by remember { mutableStateOf(false) }
    val selected = vm.selected
    Page {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("내 기기  ${vm.devices.size}", color = Muted, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton(onClick = vm::refresh, enabled = !vm.busy) { Text("새로고침") }
        }
        if (selected == null && !vm.busy) {
            Title("기기를 등록하세요")
            Text("PC에서 만든 device.json을 가져오거나 조회 ID를 직접 입력하세요.", color = Muted)
        }
        vm.devices.forEach { device ->
            Surface(color = if (selected == device) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.surface,
                shape = Rounded, modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f).clickable(enabled = !vm.busy) { vm.showHistory(device) }.padding(vertical = 6.dp)) {
                        Text(device.name, fontWeight = FontWeight.Bold)
                        Text(listOfNotNull(device.apple?.let { "Apple" }, device.google?.let { "Google" }).joinToString(" · "), color = Muted)
                    }
                    OutlinedButton(onClick = { vm.error = ""; vm.draft = device }, enabled = !vm.busy) { Text("편집") }
                }
            }
        }
        if (selected != null) {
            TextButton(onClick = { vm.showHistory(selected) }) { Text("${selected.name} 지도에서 보기") }
            if (selected.apple != null) {
                Text(if (vm.hasKey) "Apple 개인키가 이 휴대전화에 저장되어 있습니다."
                    else "Apple 위치를 보려면 이 기기의 *_devices.json을 가져오세요.",
                    color = Muted, fontSize = 14.sp)
                Row {
                    OutlinedButton(onClick = pick, enabled = !vm.busy) { Text("Apple 개인키 가져오기") }
                    if (vm.hasKey) TextButton(onClick = { remove = true }, enabled = !vm.busy) { Text("키 삭제") }
                }
            }
        }
        HorizontalDivider()
        Row {
            TextButton(onClick = { vm.error = ""; vm.draft = Device("", "", null, null) }, enabled = !vm.busy) { Text("+ 직접 등록") }
            TextButton(onClick = registration, enabled = !vm.busy) { Text("device.json 가져오기") }
        }
    }
    if (remove) Confirm("Apple 개인키 삭제", "이 휴대전화에서 키를 지웁니다. 다시 조회하려면 원본 파일이 필요합니다.",
        { remove = false }, { remove = false; vm.changeKey(null) })
}

private fun explain(status: String) = when (status) {
    "no_reports" -> "아직 위치 보고가 없습니다"
    "not_linked" -> "연결되지 않은 네트워크"
    "missing_key" -> "앱에 개인키를 가져오세요"
    "missing_credentials" -> "서버 계정 설정이 필요합니다"
    "invalid_credentials", "reauth_required" -> "서버 계정 재인증이 필요합니다"
    "setup_required" -> "서버 초기 설정이 필요합니다"
    "timeout" -> "조회 시간 초과"
    "busy" -> "다른 작업 중입니다. 다시 시도하세요"
    "decrypt_failed" -> "복호화 실패 · 개인키를 확인하세요"
    "invalid_response" -> "위치 응답 형식 오류"
    else -> "서비스에 연결할 수 없습니다"
}

fun Fix.date() = Instant.ofEpochSecond(time).atZone(ZoneId.systemDefault())
    .format(DateTimeFormatter.ofPattern("yyyy.MM.dd  HH:mm:ss  z"))

@Composable
fun ReportCard(reading: Reading, focused: Boolean, latest: Boolean, onTap: () -> Unit) {
    val fix = reading.fix
    val tint = reading.source.tint
    Surface(Modifier.fillMaxWidth().clip(Rounded).clickable(enabled = fix != null, onClick = onTap),
        shape = Rounded, color = if (focused) tint.copy(alpha = 0.13f) else MaterialTheme.colorScheme.surface) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(10.dp).background(tint, RoundedCornerShape(50)))
                Spacer(Modifier.width(8.dp))
                Text(reading.source.label + " Find My", fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                if (latest && fix != null) Text("최신 보고", fontWeight = FontWeight.Bold, color = tint, fontSize = 13.sp)
            }
            if (fix == null) Text(explain(reading.status), color = Muted)
            else {
                Text(fix.date(), color = Ink)
                Text(String.format(Locale.US, "%.6f, %.6f", fix.lat, fix.lon) +
                    if (fix.accuracy > 0) "   ±${fix.accuracy} m" else "", color = Muted, fontSize = 13.sp)
            }
        }
    }
}
