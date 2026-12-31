package dev.elsaphaba.dual

import java.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class ReportsTest {
    // Synthetic Python cryptography fixture, private scalars 5 and 17.
    private val id = "nzyq0mXarmBau5vRa9lw8LnK2o8XjfdrR+9G7+e5HBQ="
    private val export = """[{"privateKey":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABQ==","additionalKeys":[]}]"""
    private val payload = "KwQogAEEuDV8Omzu8ogxDhe4v+/5IAhGyowZQkl8SEQDvP8UnvpmBqa9IO99Gwa9kvaQRjnc5RdNtsxVSiZ0Y8QS/VSllFwsbDBRWrjdw3kSVVAohniGaQ=="
    private val now = 1700000010L
    private fun apple() = JSONObject().put("id", id).put("timestamp", now - 10).put("payload", payload)
    private fun google(time: Long) = JSONObject().put("timestamp", time).put("latitude", 35).put("longitude", -10)
    private fun group(vararg rows: JSONObject) = JSONObject().put("status", "ok").put("reports", JSONArray(rows.toList()))
    private fun response() = JSONObject().put("apple", group(apple())).put("google", group(google(now)))

    @Test fun exportedKeyDecryptsBothLengthsAndChecksIdentityAndTag() {
        val key = AppleKey(matchingKey(export, id))
        val expected = Fix(Source.APPLE, now - 10, 37.5663, 126.9779, 12)
        assertEquals(expected, key.decrypt(apple()))
        val raw = Base64.getDecoder().decode(payload)
        val longer = raw.copyOfRange(0, 4) + byteArrayOf(0) + raw.copyOfRange(4, raw.size)
        assertEquals(expected, key.decrypt(apple().put("payload", Base64.getEncoder().encodeToString(longer))))
        assertThrows(IllegalArgumentException::class.java) { matchingKey(export, "other") }
        assertThrows(IllegalArgumentException::class.java) { key.decrypt(apple().put("id", "other")) }
        raw[raw.lastIndex] = raw.last().inc()
        val damaged = apple().put("payload", Base64.getEncoder().encodeToString(raw))
        val result = parseReports(response().put("apple", group(damaged)), key, now)
        assertEquals("decrypt_failed", result.apple.status)
        assertEquals(Source.GOOGLE, result.fixes.single().source)
    }

    @Test fun latestValidReportWinsRegardlessOfOrder() {
        val key = AppleKey(matchingKey(export, id))
        val rows = listOf(google(now - 12), google(now + 1), google(now - 11), google(now).put("latitude", 91))
        for (order in listOf(rows, rows.reversed())) {
            val data = JSONObject().put("google", group(*order.toTypedArray())).put("apple", group(apple()))
            assertEquals(listOf(now - 10, now - 11), parseReports(data, key, now).fixes.map { it.time })
        }
        assertEquals(Source.GOOGLE, parseReports(response(), key, now).fixes.first().source)
    }

    @Test fun independentServiceStates() {
        assertEquals("missing_key", parseReports(response(), null, now).apple.status)
        for (status in listOf("timeout", "reauth_required", "no_reports", "not_linked")) {
            val result = parseReports(response().put("apple", group().put("status", status)), null, now)
            assertEquals(status, result.apple.status)
            assertEquals(Source.GOOGLE, result.fixes.single().source)
        }
        assertEquals("no_reports", parseReports(response().put("google", group()), null, now).google.status)
    }

    @Test fun periodBoundariesAndLatestOnly() {
        val data = response().put("google", group(google(now - 86401), google(now), google(now - 86400)))
        assertEquals(listOf(now, now - 86400), parseReports(data, null, now, 1).google.history.map { it.time })
        assertEquals(now, parseReports(data, null, now, 0).google.history.single().time)
        assertEquals("no_reports", parseReports(data, null, now + 86401, 1).google.status)
        assertThrows(IllegalArgumentException::class.java) { parseReports(data, null, now, 8) }
    }

    @Test fun deviceRoundTripAndExplicitSchemes() {
        val device = Device("", "test", id, null)
        assertEquals(device, parseDevice(device.body()))
        assertEquals("https://127.0.0.1:18443", origin("https://127.0.0.1:18443/"))
        assertEquals("http://example.com", origin("http://example.com"))
        for (url in listOf("ftp://example.com", "example.com", "https://a@b", "https://a/path", "https://a?token")) {
            assertThrows(IllegalArgumentException::class.java) { origin(url) }
        }
    }
}
