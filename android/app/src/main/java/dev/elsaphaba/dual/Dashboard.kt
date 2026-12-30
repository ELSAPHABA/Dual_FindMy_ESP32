package dev.elsaphaba.dual

import android.app.Application
import android.net.Uri
import androidx.compose.runtime.*
import androidx.core.content.edit
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.*
import java.net.SocketTimeoutException
import java.util.Base64
import javax.net.ssl.SSLException
import org.json.JSONObject

class Dashboard(app: Application) : AndroidViewModel(app) {
    private val prefs = app.getSharedPreferences("connection", 0)
    private val vault = Vault(app)
    private var client: Client? = null
    private var task: Job? = null
    var address by mutableStateOf(prefs.getString("url", "https://127.0.0.1:18443")!!)
    var username by mutableStateOf(prefs.getString("user", "operator")!!)
    var cert by mutableStateOf(prefs.getString("cert", null)?.let { Base64.getDecoder().decode(it) })
    var signedIn by mutableStateOf(false)
    var busy by mutableStateOf(false)
    var error by mutableStateOf("")
    var devices by mutableStateOf(emptyList<Device>())
    var selected by mutableStateOf<Device?>(null)
    var reports by mutableStateOf<Reports?>(null)
    var hasKey by mutableStateOf(false)
    var draft by mutableStateOf<Device?>(null)
    var maps by mutableStateOf(false)

    private fun clearSession() {
        client = null
        signedIn = false
        devices = emptyList()
        selected = null
        draft = null
        reports = null
        maps = false
        hasKey = false
    }

    private fun perform(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        error = ""
        task = viewModelScope.launch {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                error = when (e) {
                    is HttpError -> when (e.code) {
                        401 -> if (signedIn) {
                            clearSession()
                            "세션이 만료됐습니다. 다시 로그인하세요."
                        } else "아이디와 비밀번호를 확인하세요."
                        403 -> "위치 조회 권한이 없는 계정입니다."
                        404 -> "기기를 찾을 수 없습니다. 목록을 새로고침하세요."
                        409 -> "이미 등록된 조회 ID입니다."
                        422 -> "입력한 값의 형식과 길이를 확인하세요."
                        429 -> "로그인 시도가 많습니다. 1분 후 다시 시도하세요."
                        else -> "서버 오류 (HTTP ${e.code})"
                    }
                    is SSLException -> "서버 인증서와 주소가 일치하는지 확인하세요."
                    is SocketTimeoutException -> "응답 시간이 초과됐습니다."
                    is java.io.IOException -> "서버 연결 또는 파일 읽기에 실패했습니다."
                    is IllegalArgumentException -> "주소 또는 파일 형식이 올바르지 않습니다."
                    else -> "처리하지 못했습니다. 파일과 서버 응답을 확인하세요."
                }
            } finally {
                if (isActive) busy = false
            }
        }
    }

    private suspend fun <T> io(block: () -> T) = withContext(Dispatchers.IO) { block() }

    fun login(password: String) = perform {
        val url = origin(address)
        val name = username.trim()
        val connection = io { Client(url, name, cert).also { it.login(password) } }
        client = connection
        signedIn = true
        prefs.edit {
            putString("url", url)
            putString("user", name)
            putString("cert", cert?.let { Base64.getEncoder().encodeToString(it) })
        }
        loadList(null)
    }

    fun logout() {
        task?.cancel()
        val old = client
        clearSession()
        error = ""
        busy = false
        viewModelScope.launch {
            runCatching { io { old?.logout() } }.onFailure {
                if (!signedIn) error = "앱에서 로그아웃했습니다. 서버 세션 종료는 확인하지 못했습니다."
            }
        }
    }

    private suspend fun loadList(preferred: String?) {
        val api = requireNotNull(client)
        devices = io { api.list() }
        load(devices.find { it.id == preferred } ?: devices.firstOrNull())
    }

    private suspend fun load(device: Device?) {
        reports = null
        selected = device
        hasKey = false
        if (device == null) return
        val api = requireNotNull(client)
        val key = device.apple?.let { io { runCatching { vault.get(api, it) }.getOrNull() } }
        hasKey = key != null
        reports = io { parseReports(api.locate(device), key) }
    }

    fun refresh() = perform { loadList(selected?.id) }
    fun select(device: Device) = perform { load(device) }
    fun save(device: Device) = perform {
        val api = requireNotNull(client)
        val saved = io { api.save(device) }
        draft = null
        loadList(saved.id)
    }
    fun delete(device: Device) = perform {
        val api = requireNotNull(client)
        io { api.delete(device) }
        draft = null
        selected = null
        reports = null
        loadList(null)
    }

    private fun bytes(uri: Uri): ByteArray {
        require(uri.scheme == "content")
        val stream = requireNotNull(getApplication<Application>().contentResolver.openInputStream(uri))
        return stream.use {
            val buffer = ByteArray(65537)
            var count = 0
            while (count < buffer.size) {
                val n = it.read(buffer, count, buffer.size - count)
                if (n <= 0) break
                count += n
            }
            require(count in 1..65536)
            buffer.copyOf(count)
        }
    }

    fun certificate(uri: Uri) = perform {
        cert = io { parseCertificate(bytes(uri)).encoded }
    }

    fun registration(uri: Uri) = perform {
        draft = io {
            val data = JSONObject(bytes(uri).decodeToString())
            require(data.keys().asSequence().all { it in setOf("name", "apple_id", "google_id") })
            parseDevice(data).copy(id = "")
        }
    }

    fun changeKey(uri: Uri?) = perform {
        val api = requireNotNull(client)
        val device = requireNotNull(selected)
        val id = requireNotNull(device.apple)
        if (uri == null) io { vault.remove(api, id) }
        else {
            val raw = io { runCatching { matchingKey(bytes(uri).decodeToString(), id) }.getOrNull() }
            if (raw == null) {
                error = "이 기기에 맞는 Apple 개인키가 없습니다. *_devices.json을 확인하세요."
                return@perform
            }
            try {
                io { vault.put(api, id, raw) }
            } finally {
                raw.fill(0)
            }
        }
        load(device)
    }
}
