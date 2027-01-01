package dev.elsaphaba.dual

import android.view.MotionEvent
import android.view.ViewGroup
import android.graphics.drawable.GradientDrawable
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.core.view.descendants
import androidx.lifecycle.ViewModelProvider
import androidx.test.platform.app.InstrumentationRegistry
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
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.Marker

class DashboardTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()

    private fun map() = (ui.activity.window.decorView as ViewGroup).descendants.filterIsInstance<MapView>().single()

    @Test fun latestAndHistoryByDevice() {
        val vm = ui.runOnIdle { ViewModelProvider(ui.activity)[Dashboard::class.java] }
        val bike = Device("one", "Bike", "apple", "google")
        val bag = Device("two", "Bag", null, "second")
        val now = System.currentTimeMillis() / 1000
        val a = Fix(Source.APPLE, now, 37.55, 126.98, 10)
        val g = a.copy(source = Source.GOOGLE, time = now - 5)
        val apple = Reading(Source.APPLE, "ok", listOf(a, a.copy(time = now - 3600, lat = 37.48)))
        val google = Reading(Source.GOOGLE, "ok", listOf(g, g.copy(time = now - 86400, lon = 127.11)))
        ui.runOnIdle {
            vm.options(range = 3)
            vm.signedIn = true
            vm.devices = listOf(bike, bag)
            vm.selected = bike
            vm.readings[bike] = Reports(apple, google)
            vm.readings[bag] = Reports(Reading(Source.APPLE, "not_linked"),
                Reading(Source.GOOGLE, "ok", listOf(g.copy(lat = 37.52))))
        }
        ui.runOnIdle {
            val markers = map().overlays.filterIsInstance<Marker>()
            assertEquals(3, markers.size)
            assertEquals(2, markers.map { (it.icon as GradientDrawable).color!!.defaultColor }.distinct().size)
        }
        ui.onNodeWithText("기기").performClick()
        ui.onNodeWithText("Bike").performClick()
        ui.onNodeWithText("최근 3일").assertExists()
        ui.runOnIdle {
            val markers = map().overlays.filterIsInstance<Marker>()
            assertEquals(4, markers.size)
            assertTrue(markers.all { it.title.startsWith("Bike") })
            assertEquals(2, markers.count { it.title.endsWith("Apple") })
            assertEquals(2, markers.count { it.title.endsWith("Google") })
        }
        ui.onNodeWithText("전체 기기").performClick()
        ui.runOnIdle { assertEquals(3, map().overlays.filterIsInstance<Marker>().size) }
    }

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
            val data = api.locate(device, 0)
            vault.put(api, id, raw)
            val reports = parseReports(data, vault.get(api, id), days = 0)
            assertEquals(listOf(Source.GOOGLE, Source.APPLE), reports.fixes.map { it.source })
            api.delete(device)
            api.logout()
            for (verb in listOf("POST", "POST", "GET", "PATCH", "GET", "DELETE", "POST")) {
                val request = requireNotNull(server.takeRequest(2, TimeUnit.SECONDS))
                assertEquals(verb, request.method)
                if (request.path!!.contains("/locations")) assertTrue(request.path!!.endsWith("?days=0"))
                if (request.path != "/api/v1/login") assertEquals("Bearer test-session", request.getHeader("Authorization"))
                if (request.path == "/api/v1/devices" && verb == "POST")
                    assertEquals(3, JSONObject(request.body.readUtf8()).length())
            }

            val second = Device(UUID.randomUUID().toString(), "Spare", null, "other")
            val other = second.body().put("id", second.id)
            val more = """{"device_id":"${second.id}","apple":{"status":"not_linked"},
                "google":{"status":"ok","reports":[{"timestamp":1700000002,"latitude":36.35,"longitude":127.38}]}}"""
            reply("""{"access_token":"ui-session"}""")
            repeat(2) {
                reply("[$row,$other]")
                reply(locations)
                reply(more)
            }
            reply("[$row]")
            server.enqueue(MockResponse().setResponseCode(401))
            val vm = ui.runOnIdle { ViewModelProvider(ui.activity)[Dashboard::class.java] }
            ui.onNodeWithText("© OpenStreetMap contributors").assertExists()
            ui.runOnIdle { assertTrue(map().overlays.isEmpty()) }
            ui.onNodeWithContentDescription("설정").performClick()
            ui.runOnIdle {
                vm.options(auto = true, range = 0)
                vm.address = api.base
                vm.username = api.user
                vm.cert = cert.certificate.encoded
            }
            ui.onNodeWithText("비밀번호").performTextInput("test-only-password")
            ui.onNodeWithText("자동 로그인").performScrollTo().performClick()
            ui.onNodeWithText("로그인").performScrollTo().performClick()
            ui.waitUntil(30000) { !vm.busy }
            assertEquals("", vm.error)
            assertFalse(ui.activity.getSharedPreferences("connection", 0).contains("password"))
            assertTrue(vm.hasKey)
            assertEquals(2, vm.readings.size)
            ui.runOnIdle {
                val view = map()
                val markers = view.overlays.filterIsInstance<Marker>()
                assertEquals(3, markers.size)
                val marker = markers.single { it.title.startsWith("Spare") }
                val p = view.projection.toPixels(marker.position, null)
                assertTrue(p.x in 0..view.width && p.y in 0..view.height)
                val tap = MotionEvent.obtain(0, 0, MotionEvent.ACTION_UP, p.x.toFloat(), p.y.toFloat(), 0)
                try { assertTrue(marker.onSingleTapConfirmed(tap, view)) } finally { tap.recycle() }
                assertEquals(second, vm.selected)
            }
            ui.onAllNodesWithText("Spare").assertCountEquals(2)
            ui.runOnIdle { assertEquals(1, map().overlays.filterIsInstance<Marker>().size) }
            ui.onNodeWithContentDescription("기기 선택").performClick()
            ui.onNodeWithText("Changed").performClick()
            ui.onNodeWithText("기기").performClick()
            ui.onAllNodesWithText("편집").assertCountEquals(2)
            ui.onNodeWithText("지도").performClick()
            val restored = ui.runOnIdle { Dashboard(ui.activity.application) }
            ui.waitUntil(15000) { !restored.busy }
            assertEquals(vm.reports, restored.reports)
            assertEquals(0, restored.days)
            ui.runOnIdle { vm.options(auto = false) }
            val manual = ui.runOnIdle { Dashboard(ui.activity.application) }
            ui.waitUntil(15000) { !manual.busy }
            assertEquals(device.id, manual.selected?.id)
            assertNull(manual.reports)
            ui.runOnIdle { vm.options(auto = true) }
            vault.remove(api, id)
            assertNull(vault.get(api, id))
            ui.onNodeWithText("Google ·", substring = true).performClick()
            ui.onNodeWithText("Apple Find My").performScrollTo().performClick()
            ui.onNodeWithText("Apple ·", substring = true).assertExists()
            ui.onNodeWithText("© OpenStreetMap contributors").assertExists()
            if (InstrumentationRegistry.getArguments().getString("gps") == "yes") {
                ui.runOnIdle { vm.options(phone = true) }
                ui.waitUntil(25000) { ui.runOnIdle { map().overlays.filterIsInstance<Marker>().any { it.title == "내 위치" } } }
                ui.onNodeWithContentDescription("내 위치").performClick()
                ui.runOnIdle { vm.options(phone = false) }
                ui.runOnIdle { assertFalse(map().overlays.filterIsInstance<Marker>().any { it.title == "내 위치" }) }
            }
            ui.onNodeWithContentDescription("새로고침").performClick()
            ui.waitUntil(15000) { !vm.signedIn }
            ui.onNodeWithText("세션이 만료됐습니다. 다시 로그인하세요.").assertExists()
            ui.onNodeWithText("로그인").assertExists()
            assertFalse(ui.runOnIdle { Dashboard(ui.activity.application).signedIn })
        }
    }

    @Test fun savedAccountAndAutomaticLogin() {
        val app = ui.activity.application
        val prefs = app.getSharedPreferences("connection", 0)
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("127.0.0.1").build()
        val tls = HandshakeCertificates.Builder().heldCertificate(cert).build()
        val vm = ui.runOnIdle { ViewModelProvider(ui.activity)[Dashboard::class.java] }
        fun restart(): Dashboard {
            val next = ui.runOnIdle { Dashboard(app) }
            ui.waitUntil(15000) { !next.busy }
            return next
        }
        MockWebServer().use { server ->
            server.useHttps(tls.sslSocketFactory(), false)
            server.start()
            fun success() {
                server.enqueue(MockResponse().setBody("""{"access_token":"fake-session"}"""))
                server.enqueue(MockResponse().setBody("[]"))
            }
            fun signOut() {
                server.enqueue(MockResponse().setResponseCode(204))
                ui.onNodeWithContentDescription("설정").performClick()
                ui.onNodeWithText("로그아웃 및 연결 변경").performClick()
                ui.waitUntil(10000) {
                    ui.onAllNodes(hasText("로그인") and isEnabled()).fetchSemanticsNodes().isNotEmpty()
                }
                ui.onNodeWithText("자동 로그인").assertIsOff()
            }
            ui.onNodeWithContentDescription("설정").performClick()
            ui.runOnIdle {
                vm.address = "https://127.0.0.1:${server.port}"
                vm.username = "demo"
                vm.cert = cert.certificate.encoded
            }
            ui.onNodeWithText("비밀번호").performTextInput("sample-password")
            ui.onNodeWithText("계정 저장").performScrollTo().performClick()
            success()
            ui.onNodeWithText("로그인").performScrollTo().performClick()
            ui.waitUntil(15000) { !vm.busy }
            assertTrue(vm.signedIn)
            assertFalse(prefs.contains("session"))
            assertFalse(prefs.all.values.contains("sample-password"))
            val manual = restart()
            assertTrue(manual.settings && !manual.signedIn)
            assertEquals("demo", manual.username)
            assertEquals(2, server.requestCount)
            signOut()
            ui.waitUntil(10000) { server.requestCount == 3 }
            ui.onNodeWithText("자동 로그인").performScrollTo().performClick()
            success()
            ui.onNodeWithText("로그인").performScrollTo().performClick()
            ui.waitUntil(15000) { !vm.busy }
            assertTrue(vm.signedIn)
            repeat(3) { server.takeRequest(2, TimeUnit.SECONDS) }
            val login = requireNotNull(server.takeRequest(2, TimeUnit.SECONDS))
            assertEquals("sample-password", JSONObject(login.body.readUtf8()).getString("password"))
            server.enqueue(MockResponse().setResponseCode(401))
            success()
            assertTrue(restart().signedIn)
            assertEquals(8, server.requestCount)
            signOut()
            assertFalse(prefs.contains("session"))
            ui.onNodeWithText("서버 주소").performTextReplacement("https://example.com")
            ui.onNodeWithText("로그인").assertIsNotEnabled()
            ui.onNodeWithText("계정 저장").performScrollTo().performClick()
            assertFalse(prefs.contains("password"))
            assertFalse(prefs.contains("user"))
        }
    }

    @Test fun httpRequiresConfirmation() {
        MockWebServer().use { server ->
            server.start()
            server.enqueue(MockResponse().setResponseCode(401))
            ui.onNodeWithContentDescription("설정").performClick()
            ui.onNodeWithText("서버 주소").performTextReplacement("http://127.0.0.1:${server.port}")
            ui.onNodeWithText("비밀번호").performTextInput("test-only-password")
            ui.onNodeWithText("로그인").performScrollTo().performClick()
            ui.onNodeWithText("HTTP로 연결할까요?").assertExists()
            assertEquals(0, server.requestCount)
            ui.onNodeWithText("확인").performClick()
            assertEquals("/api/v1/login", server.takeRequest(10, TimeUnit.SECONDS)?.path)
        }
    }
}
