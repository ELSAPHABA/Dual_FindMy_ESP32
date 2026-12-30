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
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

val Ink = Color(0xff123b46)
val Mint = Color(0xff00765f)
val Blue = Color(0xff325ccb)
val Muted = Color(0xff536777)
val Paper = Color(0xfff3f6f8)
val Source.tint get() = if (this == Source.APPLE) Mint else Blue
val Rounded = RoundedCornerShape(18.dp)

class MainActivity : ComponentActivity() {
    private val model by viewModels<Dashboard>()
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(
                primary = Mint, onPrimary = Color.White, background = Paper, surface = Color.White,
                onSurface = Ink, onBackground = Ink, outline = Color(0xff8296a1)
            )) {
                Surface(Modifier.fillMaxSize(), color = Paper) {
                    Column(Modifier.safeDrawingPadding().imePadding()) {
                        Header(model)
                        if (model.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                        if (model.error.isNotBlank() && model.draft == null) {
                            Text(model.error, Modifier.padding(horizontal = 22.dp, vertical = 8.dp),
                                color = MaterialTheme.colorScheme.error)
                        }
                        if (!model.signedIn) Login(model)
                        else if (model.draft != null) Editor(model)
                        else Home(model)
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
        Icon(painterResource(R.drawable.radar), null,
            Modifier.size(36.dp).clip(RoundedCornerShape(11.dp)), tint = Color.Unspecified)
        Spacer(Modifier.width(10.dp))
        Text("Dual FindMy", fontWeight = FontWeight.ExtraBold, fontSize = 21.sp, color = Ink,
            modifier = Modifier.weight(1f))
        if (vm.signedIn) TextButton(onClick = vm::logout) { Text("로그아웃") }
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
private fun Login(vm: Dashboard) {
    var password by remember { mutableStateOf("") }
    val pick = filePicker(vm::certificate)
    Page {
        Spacer(Modifier.height(18.dp))
        Title("내 기기 찾기")
        Text("Apple과 Google의 마지막 위치를 한곳에서 확인하세요.", color = Muted)
        Surface(shape = Rounded, color = Color.White) {
            Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("조회 서버 로그인", fontWeight = FontWeight.Bold, fontSize = 18.sp)
                OutlinedTextField(vm.address, { vm.address = it; vm.cert = null },
                    label = { Text("서버 주소 · HTTPS") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                    modifier = Modifier.fillMaxWidth(), enabled = !vm.busy)
                OutlinedTextField(vm.username, { vm.username = it }, label = { Text("아이디") },
                    singleLine = true, modifier = Modifier.fillMaxWidth(), enabled = !vm.busy)
                OutlinedTextField(password, { password = it }, label = { Text("비밀번호") },
                    singleLine = true, modifier = Modifier.fillMaxWidth(), enabled = !vm.busy,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
                Button(onClick = { vm.login(password); password = "" },
                    enabled = !vm.busy && vm.username.isNotBlank() && password.isNotBlank(),
                    modifier = Modifier.fillMaxWidth().height(52.dp), shape = RoundedCornerShape(13.dp)) {
                    Text(if (vm.busy) "연결 중…" else "로그인", fontWeight = FontWeight.Bold)
                }
            }
        }
        Text("서버 인증서", fontWeight = FontWeight.Bold)
        Text("자체 서명 서버는 신뢰하는 PC에서 받은 cert.pem을 선택하세요. 일반 HTTPS 서버는 시스템 인증서를 사용합니다.", color = Muted, fontSize = 14.sp)
        vm.cert?.let { Text("선택됨 · SHA-256  " + hash(it).take(16), color = Mint) }
        Row {
            OutlinedButton(onClick = pick, enabled = !vm.busy) { Text("인증서 선택") }
            if (vm.cert != null) TextButton(onClick = { vm.cert = null }, enabled = !vm.busy) {
                Text("선택 해제")
            }
        }
    }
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
    var menu by remember { mutableStateOf(false) }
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
        if (selected != null) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.weight(1f)) {
                    Text(selected.name + "  ▾", fontSize = 24.sp, fontWeight = FontWeight.Bold,
                        maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.clickable(enabled = !vm.busy) { menu = true }.padding(vertical = 6.dp))
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        vm.devices.forEach { device ->
                            DropdownMenuItem(text = { Text(device.name) }, onClick = { menu = false; vm.select(device) })
                        }
                    }
                }
                OutlinedButton(onClick = { vm.error = ""; vm.draft = selected }, enabled = !vm.busy) { Text("편집") }
            }
            vm.reports?.let { data ->
                key(selected.id, data) {
                    var focused by remember { mutableStateOf(data.fixes.firstOrNull()) }
                    val fix = focused
                    if (fix != null) {
                        MapPanel(data.fixes, fix, vm.maps) { vm.maps = true }
                    } else {
                        Text("표시할 위치가 없습니다. 아래에서 연결 상태를 확인하세요.", color = Muted)
                    }
                    listOf(data.apple, data.google).forEach {
                        ReportCard(it, it.fix != null && it.fix == fix, data.fixes.firstOrNull() == it.fix) {
                            focused = it.fix
                        }
                    }
                }
            }
            if (vm.busy) Text("서버에서 기기 정보를 확인하고 있습니다…", color = Muted)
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

@Composable
private fun ReportCard(reading: Reading, focused: Boolean, latest: Boolean, onTap: () -> Unit) {
    val fix = reading.fix
    val tint = reading.source.tint
    Surface(Modifier.fillMaxWidth().clip(Rounded).clickable(enabled = fix != null, onClick = onTap),
        shape = Rounded, color = if (focused) tint.copy(alpha = 0.09f) else Color.White) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(10.dp).background(tint, RoundedCornerShape(50)))
                Spacer(Modifier.width(8.dp))
                Text(reading.source.label + " Find My", fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                if (latest && fix != null) Text("최신 보고", fontWeight = FontWeight.Bold, color = tint, fontSize = 13.sp)
            }
            if (fix == null) Text(explain(reading.status), color = Muted)
            else {
                val time = Instant.ofEpochSecond(fix.time).atZone(ZoneId.systemDefault())
                Text(time.format(DateTimeFormatter.ofPattern("yyyy.MM.dd  HH:mm:ss  z")), color = Ink)
                Text(String.format(Locale.US, "%.6f, %.6f", fix.lat, fix.lon) +
                    if (fix.accuracy > 0) "   ±${fix.accuracy} m" else "", color = Muted, fontSize = 13.sp)
            }
        }
    }
}
