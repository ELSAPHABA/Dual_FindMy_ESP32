package dev.elsaphaba.dual

import java.math.BigInteger
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import org.bouncycastle.crypto.agreement.ECDHBasicAgreement
import org.bouncycastle.crypto.ec.CustomNamedCurves
import org.bouncycastle.crypto.params.ECDomainParameters
import org.bouncycastle.crypto.params.ECPrivateKeyParameters
import org.bouncycastle.crypto.params.ECPublicKeyParameters
import org.json.JSONArray
import org.json.JSONObject

data class Device(val id: String, val name: String, val apple: String?, val google: String?) {
    fun body() = JSONObject().put("name", name).put("apple_id", apple ?: JSONObject.NULL)
        .put("google_id", google ?: JSONObject.NULL)
}

fun JSONObject.optional(key: String) = (opt(key) as? String)?.trim()?.ifEmpty { null }

fun parseDevice(json: JSONObject) = Device(json.optString("id"), json.getString("name"),
    json.optional("apple_id"), json.optional("google_id"))

enum class Source(val label: String) { APPLE("Apple"), GOOGLE("Google") }

data class Fix(val source: Source, val time: Long, val lat: Double, val lon: Double, val accuracy: Int) {
    init {
        require(time > 0 && lat in -90.0..90.0 && lon in -180.0..180.0)
    }
}

data class Reading(val source: Source, val status: String, val history: List<Fix> = emptyList()) {
    val fix get() = history.firstOrNull()
}
data class Reports(val apple: Reading, val google: Reading) {
    val fixes get() = listOfNotNull(apple.fix, google.fix).sortedByDescending { it.time }
    val history by lazy { (apple.history + google.history).sortedByDescending { it.time } }
}

// The server stores the hash of the 28-byte public X coordinate, never the scalar.
class AppleKey(private val bytes: ByteArray) {
    private val curve = ECDomainParameters(CustomNamedCurves.getByName("secp224r1"))
    private val privateKey = ECPrivateKeyParameters(BigInteger(1, bytes), curve)
    private val agreement = ECDHBasicAgreement().apply { init(privateKey) }
    val id: String

    init {
        require(bytes.size == 28)
        val x = curve.g.multiply(privateKey.d).normalize().affineXCoord.encoded
        id = Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-256").digest(x))
    }

    fun decrypt(report: JSONObject): Fix {
        require(report.getString("id") == id)
        val raw = Base64.getDecoder().decode(report.getString("payload"))
        require(raw.size == 88 || raw.size == 89)
        val start = raw.size - 83
        require(raw[start].toInt() == 4)
        val point = raw.copyOfRange(start, start + 57)
        val publicKey = ECPublicKeyParameters(curve.curve.decodePoint(point), curve)
        val secret = org.bouncycastle.util.BigIntegers.asUnsignedByteArray(28, agreement.calculateAgreement(publicKey))
        val key = MessageDigest.getInstance("SHA-256").digest(secret + byteArrayOf(0, 0, 0, 1) + point)
        val aes = Cipher.getInstance("AES/GCM/NoPadding")
        aes.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, 0, 16, "AES"), GCMParameterSpec(128, key, 16, 16))
        val plain = ByteBuffer.wrap(aes.doFinal(raw, start + 57, 26))
        val time = (ByteBuffer.wrap(raw).int.toLong() and 0xffffffffL) + 978307200L
        require(time == report.getLong("timestamp"))
        return Fix(Source.APPLE, time, plain.int / 1e7, plain.int / 1e7, plain.get().toInt() and 255)
    }
}

fun matchingKey(input: String, id: String): ByteArray {
    val entries = JSONArray(input)
    for (i in 0 until entries.length()) {
        val entry = entries.getJSONObject(i)
        val keys = entry.optJSONArray("additionalKeys") ?: JSONArray()
        keys.put(entry.getString("privateKey"))
        for (j in 0 until keys.length()) {
            val bytes = Base64.getDecoder().decode(keys.getString(j))
            if (AppleKey(bytes).id == id) return bytes
        }
    }
    throw IllegalArgumentException("No matching key")
}

fun parseReports(json: JSONObject, key: AppleKey?, now: Long = System.currentTimeMillis() / 1000, days: Int = 7): Reports {
    require(days in 0..7)
    fun read(source: Source): Reading {
        val group = json.optJSONObject(source.name.lowercase()) ?: return Reading(source, "invalid_response")
        val status = group.optString("status")
        if (status != "ok") return Reading(source, status)
        if (source == Source.APPLE && key == null) return Reading(source, "missing_key")
        val rows = group.optJSONArray("reports") ?: return Reading(source, "invalid_response")
        val history = mutableListOf<Fix>()
        var expired = false
        for (i in 0 until rows.length()) {
            val fix = runCatching {
                val row = rows.getJSONObject(i)
                if (source == Source.APPLE) requireNotNull(key).decrypt(row)
                else Fix(source, row.getLong("timestamp"), row.getDouble("latitude"),
                    row.getDouble("longitude"), row.optInt("accuracy", -1))
            }.getOrNull() ?: continue
            if (fix.time > now) continue
            if (days > 0 && fix.time < now - days * 86400L) expired = true else history.add(fix)
        }
        val result = when {
            history.isNotEmpty() -> "ok"
            expired || rows.length() == 0 -> "no_reports"
            source == Source.APPLE -> "decrypt_failed"
            else -> "invalid_response"
        }
        history.sortByDescending { it.time }
        return Reading(source, result, if (days == 0) history.take(1) else history)
    }
    return Reports(read(Source.APPLE), read(Source.GOOGLE))
}
