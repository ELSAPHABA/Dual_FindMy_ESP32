package dev.elsaphaba.dual

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.net.URI
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.Base64
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import org.json.JSONArray
import org.json.JSONObject

class HttpError(val code: Int) : Exception()

fun origin(raw: String): String {
    val uri = URI(raw.trim())
    require(uri.scheme in listOf("https", "http") && !uri.host.isNullOrBlank() && uri.rawUserInfo == null &&
        uri.rawQuery == null && uri.rawFragment == null && uri.path in listOf("", "/") &&
        (uri.port == -1 || uri.port in 1..65535))
    return uri.scheme + "://" + uri.rawAuthority
}

fun parseCertificate(bytes: ByteArray): X509Certificate {
    require(!bytes.decodeToString().contains("PRIVATE KEY"))
    return (CertificateFactory.getInstance("X.509")
        .generateCertificate(bytes.inputStream()) as X509Certificate).apply { checkValidity() }
}

fun hash(data: ByteArray) = Base64.getUrlEncoder().withoutPadding()
    .encodeToString(MessageDigest.getInstance("SHA-256").digest(data))

class Client(val base: String, val user: String, certificate: ByteArray?, session: String? = null) {
    init {
        require(origin(base) == base && (certificate == null || base.startsWith("https://")))
    }
    private val factory = certificate?.let {
        val store = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setCertificateEntry("server", parseCertificate(it))
        }
        val trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
        trust.init(store)
        SSLContext.getInstance("TLS").apply { init(null, trust.trustManagers, null) }.socketFactory
    }
    private var token = session

    private fun request(path: String, verb: String = "GET", data: JSONObject? = null): String {
        val conn = URL("$base/api/v1/$path").openConnection() as HttpURLConnection
        try {
            factory?.let { (conn as HttpsURLConnection).sslSocketFactory = it }
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.connectTimeout = 8000
            conn.readTimeout = if (path.contains("/locations")) 42000 else 12000
            conn.requestMethod = verb
            token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
            if (data != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.use { it.write(data.toString().toByteArray()) }
            }
            val status = conn.responseCode
            if (status !in 200..299) throw HttpError(status)
            return if (status == 204) "" else conn.inputStream.bufferedReader().use { it.readText() }
        } finally {
            conn.disconnect()
        }
    }

    fun login(password: String): String {
        val body = JSONObject().put("username", user).put("password", password)
        return JSONObject(request("login", "POST", body)).getString("access_token").also { token = it }
    }

    fun logout() = request("logout", "POST")
    fun list(): List<Device> {
        val rows = JSONArray(request("devices"))
        return List(rows.length()) { parseDevice(rows.getJSONObject(it)) }
    }

    private fun path(id: String) = "devices/" + UUID.fromString(id)
    fun save(device: Device): Device {
        val response = if (device.id.isEmpty()) request("devices", "POST", device.body())
            else request(path(device.id), "PATCH", device.body())
        return parseDevice(JSONObject(response))
    }

    fun delete(device: Device) = request(path(device.id), "DELETE")
    fun locate(device: Device, days: Int = 7): JSONObject {
        require(days in 0..7)
        val json = JSONObject(request(path(device.id) + "/locations?days=$days"))
        require(json.getString("device_id") == device.id)
        return json
    }
}

// The Keystore wraps local Apple keys. The server and account are part of the binding.
class Vault(context: Context) {
    private val prefs = context.getSharedPreferences("apple", Context.MODE_PRIVATE)
    private val alias = "DualFindMy.apple.v1"
    private fun entry(client: Client, id: String) =
        hash(listOf(client.base, client.user, id).joinToString("\u0000").toByteArray())

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias, null) as? SecretKey)?.let { return it }
        val builder = KeyGenParameterSpec.Builder(alias,
            KeyProperties.PURPOSE_DECRYPT or KeyProperties.PURPOSE_ENCRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
        return KeyGenerator.getInstance("AES", "AndroidKeyStore").run {
            init(builder.build())
            generateKey()
        }
    }

    fun seal(slot: String, raw: ByteArray): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        cipher.updateAAD(slot.toByteArray())
        return Base64.getEncoder().encodeToString(cipher.iv + cipher.doFinal(raw))
    }

    fun put(client: Client, id: String, raw: ByteArray) {
        val slot = entry(client, id)
        val blob = seal(slot, raw)
        check(prefs.edit().putString(slot, blob).commit())
    }

    fun remove(client: Client, id: String) {
        check(prefs.edit().remove(entry(client, id)).commit())
    }

    fun get(client: Client, id: String): AppleKey? {
        val slot = entry(client, id)
        val value = prefs.getString(slot, null) ?: return null
        return AppleKey(open(slot, value)).also { require(it.id == id) }
    }

    fun open(slot: String, value: String): ByteArray {
        val blob = Base64.getDecoder().decode(value)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, blob, 0, 12))
        cipher.updateAAD(slot.toByteArray())
        return cipher.doFinal(blob, 12, blob.size - 12)
    }
}
