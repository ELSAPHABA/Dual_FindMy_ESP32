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
    var rememberAccount by mutableStateOf(prefs.contains("password"))
        private set
    var autoLogin by mutableStateOf(prefs.contains("session"))
    var cert by mutableStateOf(prefs.getString("cert", null)?.let { Base64.getDecoder().decode(it) })
    var signedIn by mutableStateOf(false)
    var busy by mutableStateOf(false)
    var error by mutableStateOf("")
    var devices by mutableStateOf(emptyList<Device>())
    var selected by mutableStateOf<Device?>(null)
    val readings = mutableStateMapOf<Device, Reports>()
    val reports get() = readings[selected]
    private val keys = mutableStateMapOf<Device, Boolean>()
    val hasKey get() = keys[selected] == true
    var camera: Camera? = null
    var overview by mutableIntStateOf(0)
        private set
    var draft by mutableStateOf<Device?>(null)
    var settings by mutableStateOf(rememberAccount && !autoLogin)
    var deviceTab by mutableStateOf(false)
    var historyMode by mutableStateOf(false)
        private set
    var autoFetch by mutableStateOf(prefs.getBoolean("autoFetch", true))
        private set
    var showPhone by mutableStateOf(prefs.getBoolean("showPhone", false))
        private set
    var addresses by mutableStateOf(prefs.getBoolean("addresses", false))
        private set
    var days by mutableIntStateOf(prefs.getInt("days", 7).coerceIn(0, 7))
        private set

    fun options(auto: Boolean = autoFetch, phone: Boolean = showPhone, geocode: Boolean = addresses, range: Int = days) {
        require(range in 0..7)
        val changed = range != days
        autoFetch = auto
        showPhone = phone
        addresses = geocode
        days = range
        prefs.edit {
            putBoolean("autoFetch", auto)
            putBoolean("showPhone", phone)
            putBoolean("addresses", geocode)
            putInt("days", range)
        }
        if (changed && signedIn) {
            readings.clear()
            refresh()
        }
    }

    private fun binding(kind: String, url: String, user: String) =
        "$kind\u0000$url\u0000$user\u0000" + (cert?.let { hash(it) } ?: "")

    fun rememberAccount(enabled: Boolean) {
        rememberAccount = enabled
        if (!enabled) prefs.edit { remove("password"); remove("user") }
    }

    suspend fun savedPassword(): String? {
        if (!rememberAccount || address != prefs.getString("url", null) ||
            username != prefs.getString("user", null) ||
            cert?.let { Base64.getEncoder().encodeToString(it) } != prefs.getString("cert", null)) return null
        val saved = prefs.getString("password", null) ?: return null
        val slot = binding("password", address, username)
        return io { runCatching { vault.open(slot, saved).decodeToString() }.getOrNull() }
    }

    init {
        prefs.getString("session", null)?.let { saved ->
            perform {
                val preferred = prefs.getString("selected", null)
                try {
                    val slot = binding("session", address, username)
                    client = io { Client(address, username, cert, vault.open(slot, saved).decodeToString()) }
                    signedIn = true
                    loadList(preferred, autoFetch)
                } catch (e: HttpError) {
                    if (e.code != 401 || !address.startsWith("https://")) throw e
                    val password = savedPassword() ?: throw e
                    clearSession()
                    autoLogin = true
                    connect(password, preferred)
                }
            }
        }
    }

    private fun clearSession() {
        autoLogin = false
        prefs.edit {
            remove("session")
            remove("selected")
            if (!rememberAccount) remove("user")
        }
        settings = true
        deviceTab = false
        client = null
        signedIn = false
        devices = emptyList()
        selected = null
        draft = null
        readings.clear()
        keys.clear()
        camera = null
        historyMode = false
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

    fun login(password: String) = perform { connect(password, null) }

    private suspend fun connect(password: String, preferred: String?) {
        val url = origin(address)
        val name = username.trim()
        val connection = io { Client(url, name, cert) }
        val token = io { connection.login(password) }
        val session = if (autoLogin) io { vault.seal(binding("session", url, name), token.toByteArray()) } else null
        val saved = if (rememberAccount) io { vault.seal(binding("password", url, name), password.toByteArray()) } else null
        client = connection
        signedIn = true
        settings = false
        deviceTab = false
        address = url
        username = name
        prefs.edit {
            putString("session", session)
            putString("password", saved)
            putString("url", url)
            putString("user", if (rememberAccount || autoLogin) name else null)
            putString("cert", cert?.let { Base64.getEncoder().encodeToString(it) })
        }
        loadList(preferred, autoFetch)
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

    private suspend fun loadList(preferred: String?, fetch: Boolean = true) {
        val api = requireNotNull(client)
        devices = io { api.list() }
        readings.keys.retainAll(devices.toSet())
        keys.keys.retainAll(devices.toSet())
        val first = devices.find { it.id == preferred } ?: devices.firstOrNull()
        choose(first)
        if (first == null) return
        if (!fetch) {
            load(first, false)
            return
        }
        // The Google provider takes an exclusive lock during each lookup.
        for (device in devices.sortedBy { it != first }) {
            try {
                load(device)
            } catch (e: Exception) {
                if (e is CancellationException || e is HttpError && e.code in listOf(401, 403)) throw e
                val status = if (e is SocketTimeoutException) "timeout" else "unavailable"
                readings[device] = Reports(Reading(Source.APPLE, status), Reading(Source.GOOGLE, status))
            }
        }
        overview++
    }

    private fun choose(device: Device?) {
        if (device?.id != selected?.id) historyMode = false
        selected = device
        prefs.edit { putString("selected", device?.id) }
    }

    private suspend fun load(device: Device, fetch: Boolean = true) {
        val api = requireNotNull(client)
        val key = device.apple?.let { io { runCatching { vault.get(api, it) }.getOrNull() } }
        keys[device] = key != null
        if (fetch) readings[device] = io { parseReports(api.locate(device, days), key, days = days) }
    }

    fun refresh() = perform { loadList(selected?.id) }
    fun showHistory(device: Device) {
        choose(device)
        historyMode = true
        deviceTab = false
        camera = null
        if (!readings.containsKey(device)) perform { load(device) }
    }

    fun showLatest() {
        historyMode = false
    }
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
        readings.remove(device)
        keys.remove(device)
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
        readings.remove(device)
        load(device)
    }
}
