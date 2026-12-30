package dev.elsaphaba.dual

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.lifecycle.ViewModelProvider
import java.util.UUID
import java.util.concurrent.TimeUnit
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class DashboardTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()

    @Test fun localHttpsAndMap() {
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("127.0.0.1").build()
        val tls = HandshakeCertificates.Builder().heldCertificate(cert).build()
        MockWebServer().use { server ->
            server.useHttps(tls.sslSocketFactory(), false)
            server.start()
            val api = Client("https://127.0.0.1:${server.port}", "test", cert.certificate.encoded)
            val vault = Vault(ui.activity)
            val raw = ByteArray(28).apply { this[27] = 5 }
            val id = AppleKey(raw).id
            val device = Device(UUID.randomUUID().toString(), "Test ESP32", id, "test-google")
            val row = device.body().put("id", device.id)
            fun reply(body: String) = server.enqueue(MockResponse().setBody(body))
            reply("""{"access_token":"test-session"}""")
            reply(row.toString())
            reply("[$row]")
            reply(row.put("name", "Changed").toString())
            val locations = """{"device_id":"${device.id}",
                "apple":{"status":"ok","reports":[{"timestamp":1700000000,"id":"$id",
                "payload":"KwQogAEEuDV8Omzu8ogxDhe4v+/5IAhGyowZQkl8SEQDvP8UnvpmBqa9IO99Gwa9kvaQRjnc5RdNtsxVSiZ0Y8QS/VSllFwsbDBRWrjdw3kSVVAohniGaQ=="}]},
                "google":{"status":"ok","reports":[{"timestamp":1700000001,"latitude":37.566,"longitude":126.978}]}}"""
            reply(locations)
            server.enqueue(MockResponse().setResponseCode(204))
            server.enqueue(MockResponse().setResponseCode(204))
            api.login("test-only-password")
            assertEquals(device, api.save(device.copy(id = "")))
            assertEquals(device, api.list().single())
            assertEquals("Changed", api.save(device.copy(name = "Changed")).name)
            val data = api.locate(device)
            vault.put(api, id, raw)
            val reports = parseReports(data, vault.get(api, id))
            assertEquals(listOf(Source.GOOGLE, Source.APPLE), reports.fixes.map { it.source })
            api.delete(device)
            api.logout()
            for (verb in listOf("POST", "POST", "GET", "PATCH", "GET", "DELETE", "POST")) {
                val request = requireNotNull(server.takeRequest(2, TimeUnit.SECONDS))
                assertEquals(verb, request.method)
                if (request.path != "/api/v1/login") assertEquals("Bearer test-session", request.getHeader("Authorization"))
                if (request.path == "/api/v1/devices" && verb == "POST")
                    assertEquals(3, JSONObject(request.body.readUtf8()).length())
            }

            reply("""{"access_token":"ui-session"}""")
            reply("[$row]")
            reply(locations)
            server.enqueue(MockResponse().setResponseCode(401))
            val vm = ui.runOnIdle { ViewModelProvider(ui.activity)[Dashboard::class.java] }
            ui.runOnIdle {
                vm.address = api.base
                vm.username = api.user
                vm.cert = cert.certificate.encoded
            }
            ui.onNodeWithText("비밀번호").performTextInput("test-only-password")
            ui.onNodeWithText("로그인").performScrollTo().performClick()
            ui.waitUntil(15000) { vm.reports != null || vm.error.isNotEmpty() }
            assertEquals("", vm.error)
            assertTrue(vm.hasKey)
            vault.remove(api, id)
            assertNull(vault.get(api, id))
            ui.onNodeWithText("Google 위치").assertExists()
            ui.onNodeWithText("Apple Find My").performScrollTo().performClick()
            ui.onNodeWithText("Apple 위치").assertExists()
            ui.onNodeWithText("이번 로그인 동안 지도 보기").performScrollTo().performClick()
            ui.onNodeWithText("© OpenStreetMap contributors").assertExists()
            ui.onNodeWithText("새로고침").performScrollTo().performClick()
            ui.waitUntil(15000) { !vm.signedIn }
            ui.onNodeWithText("세션이 만료됐습니다. 다시 로그인하세요.").assertExists()
            ui.onNodeWithText("로그인").assertExists()
        }
    }
}
