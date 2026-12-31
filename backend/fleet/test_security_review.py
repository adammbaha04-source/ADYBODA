import hashlib
from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from unittest.mock import patch
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from fleet.models import Vehicle, Membership, DriverPeriod, AuthTokenExpiry, DeviceSession


class SecurityReviewTests(TestCase):
    def setUp(self):
        cache.clear()
        U = get_user_model()
        self.owner = U.objects.create_user("owner@x.com", password="secret123")
        self.other_owner = U.objects.create_user("other@x.com", password="secret123")
        self.vehicle = Vehicle.objects.create(owner=self.owner, name="B1", daily_target=10000)
        self.other_vehicle = Vehicle.objects.create(owner=self.other_owner, name="B2", daily_target=10000)
        self.driver = U.objects.create_user("driver1", password="secret123")
        self.drv_m = Membership.objects.create(user=self.driver, business_owner=self.owner, role="driver")
        self.drv_m.vehicles.set([self.vehicle])
        self.manager = U.objects.create_user("mgr", password="secret123")
        self.mgr_m = Membership.objects.create(user=self.manager, business_owner=self.owner, role="manager")
        self.mgr_m.vehicles.set([self.vehicle])
        DriverPeriod.objects.create(vehicle=self.vehicle, driver_name="Old Driver", from_date=date(2026, 1, 1),
                                    email="old@x.com", residence="Mtaa X", guarantor_name="Mdhamini",
                                    guarantor_phone="0712000000", phone="0755000000")
        self.tok = {u: Token.objects.create(user=u) for u in (self.owner, self.driver, self.manager)}

    def client_as(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Token {self.tok[user].key}")
        return c

    PRIVATE = ("email", "residence", "guarantor_name", "guarantor_phone")

    def test_driver_cannot_see_private_driver_fields_via_driver_periods(self):
        r = self.client_as(self.driver).get("/api/driver-periods/")
        self.assertEqual(r.status_code, 200)
        for row in r.json()["results"] if isinstance(r.json(), dict) and "results" in r.json() else r.json():
            for f in self.PRIVATE:
                self.assertNotIn(f, row)

    def test_driver_cannot_see_private_driver_fields_via_vehicles(self):
        r = self.client_as(self.driver).get("/api/vehicles/")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        rows = body["results"] if isinstance(body, dict) and "results" in body else body
        periods = rows[0]["driver_periods"]
        self.assertTrue(periods)
        for p in periods:
            for f in self.PRIVATE:
                self.assertNotIn(f, p)

    def test_owner_still_sees_full_driver_fields(self):
        r = self.client_as(self.owner).get("/api/vehicles/")
        body = r.json()
        rows = body["results"] if isinstance(body, dict) and "results" in body else body
        self.assertIn("guarantor_phone", rows[0]["driver_periods"][0])

    def test_manager_cannot_change_vehicle_owner(self):
        c = self.client_as(self.manager)
        r = c.patch(f"/api/vehicles/{self.vehicle.id}/", {"owner": self.other_owner.id, "name": "B1x"}, format="json")
        self.assertIn(r.status_code, (200, 204))
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.owner_id, self.owner.id)

    def test_report_vehicle_must_belong_to_owner(self):
        r = self.client_as(self.owner).get(f"/api/reports/?from=2026-01&to=2026-02&vehicle={self.other_vehicle.id}")
        self.assertEqual(r.status_code, 404)

    def test_bad_month_is_400_not_500(self):
        r = self.client_as(self.owner).get("/api/personal-expenses/?month=abcd-xx")
        self.assertEqual(r.status_code, 400)

    def test_logout_revokes_token(self):
        c = self.client_as(self.driver)
        self.assertEqual(c.post("/api/auth/logout/").status_code, 204)
        self.assertFalse(Token.objects.filter(user=self.driver).exists())
        self.assertEqual(self.client_as(self.driver).get("/api/me/").status_code, 401)

    def test_password_change_revokes_tokens_and_device_sessions(self):
        session = DeviceSession.objects.create(
            user=self.driver, device_id="driver-phone", device_name="Phone",
            access_token_hash=hashlib.sha256(b"driver-access").hexdigest(),
            refresh_token_hash=hashlib.sha256(b"driver-refresh").hexdigest(),
            expires_at=timezone.now() + timedelta(days=30),
            refresh_expires_at=timezone.now() + timedelta(days=90),
        )
        r = self.client_as(self.owner).patch(f"/api/team/{self.drv_m.id}/", {"password": "newpass123"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Token.objects.filter(user=self.driver).exists())
        session.refresh_from_db()
        self.assertIsNotNone(session.revoked_at)
        self.assertEqual(self.client_as(self.driver).get("/api/me/").status_code, 401)

    def test_team_creation_rejects_weak_passwords(self):
        response = self.client_as(self.owner).post(
            "/api/team/",
            {"username": "newdriver", "password": "123456", "role": "driver"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(get_user_model().objects.filter(username="newdriver").exists())

    def test_team_creation_accepts_strong_password(self):
        new_vehicle = Vehicle.objects.create(owner=self.owner, name="B3", daily_target=10000)
        response = self.client_as(self.owner).post(
            "/api/team/",
            {
                "username": "newdriver", "password": "N3w!StaffPass2026", "role": "driver",
                "phone": "0711222333", "vehicles": [new_vehicle.id],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        user = get_user_model().objects.get(username="newdriver")
        self.assertTrue(user.check_password("N3w!StaffPass2026"))

    def test_weak_staff_password_change_is_rejected_without_revoking_token(self):
        response = self.client_as(self.owner).patch(
            f"/api/team/{self.drv_m.id}/",
            {"password": "123456"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Token.objects.filter(user=self.driver).exists())
        self.assertTrue(self.driver.check_password("secret123"))

    def test_me_endpoint_works(self):
        r = self.client_as(self.driver).get("/api/me/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["role"], "driver")

    def test_configured_cache_can_store_and_retrieve_values(self):
        key = "security-review-redis-cache-smoke-test"
        cache.set(key, "connected", timeout=30)
        self.assertEqual(cache.get(key), "connected")
        cache.delete(key)

    def test_login_endpoint_throttles_repeated_attempts_from_same_ip(self):
        cache.clear()
        client = APIClient()
        responses = [
            client.post("/api/auth/token/", {"username": "unknown", "password": "wrong"}, format="json")
            for _ in range(11)
        ]
        self.assertEqual(responses[0].status_code, 400)
        self.assertEqual(responses[-1].status_code, 429)

    def test_login_endpoint_throttles_same_username_across_different_ips(self):
        cache.clear()
        responses = []
        for index in range(11):
            client = APIClient()
            responses.append(client.post(
                "/api/auth/token/",
                {"username": "TargetUser", "password": "wrong"},
                format="json",
                REMOTE_ADDR=f"198.51.100.{index + 1}",
            ))
        self.assertTrue(all(response.status_code == 400 for response in responses[:10]))
        self.assertEqual(responses[-1].status_code, 429)

    def test_account_login_throttle_normalizes_username_case(self):
        cache.clear()
        for index in range(10):
            response = APIClient().post(
                "/api/auth/token/", {"username": "targetuser", "password": "wrong"},
                format="json", REMOTE_ADDR=f"203.0.113.{index + 1}",
            )
            self.assertEqual(response.status_code, 400)
        blocked = APIClient().post(
            "/api/auth/token/", {"username": "TARGETUSER", "password": "wrong"},
            format="json", REMOTE_ADDR="203.0.113.20",
        )
        self.assertEqual(blocked.status_code, 429)

    def test_ai_chart_has_throttle(self):
        from fleet.ai_chart_views import ChartView
        from fleet.ai_views import AiThrottle
        self.assertIn(AiThrottle, ChartView.throttle_classes)


    def test_password_login_issues_token_with_30_day_expiry(self):
        cache.clear()  # isolate this login from the intentional throttle-exhaustion test
        response = APIClient().post(
            "/api/auth/token/",
            {"username": self.owner.username, "password": "secret123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        session = DeviceSession.objects.get(user=self.owner)
        remaining = session.expires_at - timezone.now()
        self.assertGreater(remaining.total_seconds(), 29 * 24 * 60 * 60)
        self.assertLessEqual(remaining.total_seconds(), 30 * 24 * 60 * 60)
        self.assertTrue(response.json().get("refresh_token"))
        refresh_remaining = session.refresh_expires_at - timezone.now()
        self.assertGreater(refresh_remaining.total_seconds(), 89 * 24 * 60 * 60)


    def test_expired_access_token_can_refresh_before_refresh_expiry(self):
        response = APIClient().post(
            "/api/auth/token/", {"username": self.owner.username, "password": "secret123"}, format="json"
        )
        credentials = response.json()
        session = DeviceSession.objects.get(user=self.owner)
        session.expires_at = timezone.now() - timedelta(seconds=1)
        session.save(update_fields=["expires_at"])
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {credentials['token']}")
        self.assertEqual(client.get("/api/me/").status_code, 401)
        renewed = APIClient().post(
            "/api/auth/refresh/", {"refresh_token": credentials["refresh_token"]}, format="json"
        )
        self.assertEqual(renewed.status_code, 200)
        session.refresh_from_db()
        self.assertIsNone(session.revoked_at)
    def test_refresh_rotates_access_and_refresh_tokens(self):
        response = APIClient().post(
            "/api/auth/token/", {"username": self.owner.username, "password": "secret123"},
            format="json", HTTP_X_DEVICE_ID="phone-a",
        )
        self.assertEqual(response.status_code, 200)
        old = response.json()
        refreshed = APIClient().post(
            "/api/auth/refresh/", {"refresh_token": old["refresh_token"]}, format="json",
            HTTP_X_DEVICE_ID="phone-a",
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertNotEqual(old["token"], refreshed.json()["token"])
        reused = APIClient().post(
            "/api/auth/refresh/", {"refresh_token": old["refresh_token"]}, format="json",
        )
        self.assertEqual(reused.status_code, 401)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {old['token']}")
        self.assertEqual(client.get("/api/me/").status_code, 401)

    def test_logout_revokes_only_current_device_session(self):
        a = APIClient().post(
            "/api/auth/token/", {"username": self.owner.username, "password": "secret123"},
            format="json", HTTP_X_DEVICE_ID="phone-a",
        ).json()
        b = APIClient().post(
            "/api/auth/token/", {"username": self.owner.username, "password": "secret123"},
            format="json", HTTP_X_DEVICE_ID="phone-b",
        ).json()
        client_a = APIClient()
        client_a.credentials(HTTP_AUTHORIZATION=f"Token {a['token']}")
        self.assertEqual(client_a.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(client_a.get("/api/me/").status_code, 401)
        client_b = APIClient()
        client_b.credentials(HTTP_AUTHORIZATION=f"Token {b['token']}")
        self.assertEqual(client_b.get("/api/me/").status_code, 200)

    def test_logout_all_revokes_every_device_session(self):
        a = APIClient().post(
            "/api/auth/token/", {"username": self.owner.username, "password": "secret123"},
            format="json", HTTP_X_DEVICE_ID="phone-a",
        ).json()
        b = APIClient().post(
            "/api/auth/token/", {"username": self.owner.username, "password": "secret123"},
            format="json", HTTP_X_DEVICE_ID="phone-b",
        ).json()
        client_a = APIClient()
        client_a.credentials(HTTP_AUTHORIZATION=f"Token {a['token']}")
        self.assertEqual(client_a.post("/api/auth/logout-all/").status_code, 204)
        for credential in (a["token"], b["token"]):
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f"Token {credential}")
            self.assertEqual(client.get("/api/me/").status_code, 401)

    def test_legacy_token_can_upgrade_without_being_revoked(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {self.tok[self.driver].key}")
        upgraded = client.post("/api/auth/upgrade/", {}, format="json", HTTP_X_DEVICE_ID="legacy-phone")
        self.assertEqual(upgraded.status_code, 200)
        self.assertTrue(upgraded.json().get("refresh_token"))
        self.assertTrue(Token.objects.filter(pk=self.tok[self.driver].pk).exists())
        new_client = APIClient()
        new_client.credentials(HTTP_AUTHORIZATION=f"Token {upgraded.json()['token']}")
        self.assertEqual(new_client.get("/api/me/").status_code, 200)

    def test_expired_token_is_rejected_and_revoked(self):
        token = self.tok[self.driver]
        AuthTokenExpiry.objects.create(token=token, expires_at=timezone.now() - timedelta(seconds=1))
        response = self.client_as(self.driver).get("/api/me/")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(Token.objects.filter(pk=token.pk).exists())

    def test_legacy_token_without_expiry_remains_valid(self):
        self.assertFalse(AuthTokenExpiry.objects.filter(token=self.tok[self.driver]).exists())
        response = self.client_as(self.driver).get("/api/me/")
        self.assertEqual(response.status_code, 200)

    def test_owner_registration_rejects_password_similar_to_username(self):
        response = APIClient().post(
            "/api/auth/register/",
            {
                "full_name": "New Owner",
                "business_name": "New Business",
                "phone": "0712345678",
                "username": "newowner",
                "password": "Newowner123!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(get_user_model().objects.filter(username="newowner").exists())

    def test_owner_registration_issues_expiring_token(self):
        response = APIClient().post(
            "/api/auth/register/",
            {
                "full_name": "New Owner",
                "business_name": "New Business",
                "phone": "0712345678",
                "username": "newowner",
                "password": "N3w!OwnerPass2026",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        user = get_user_model().objects.get(username="newowner")
        session = DeviceSession.objects.get(user=user)
        self.assertGreater(session.expires_at, timezone.now())

    @override_settings(GOOGLE_CLIENT_ID="test-google-client")
    @patch("fleet.views.verify_google_id_token")
    def test_google_owner_registration_issues_expiring_token(self, verify_google):
        verify_google.return_value = {
            "email": "google-owner@example.com",
            "sub": "google-subject-123",
            "name": "Google Owner",
            "email_verified": True,
        }
        response = APIClient().post(
            "/api/auth/google/",
            {"id_token": "mock-google-credential"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        user = get_user_model().objects.get(username="google-owner@example.com")
        session = DeviceSession.objects.get(user=user)
        self.assertGreater(session.expires_at, timezone.now())

        # A returning Google Owner receives a separate device session.
        again = APIClient().post(
            "/api/auth/google/",
            {"id_token": "mock-google-credential"},
            format="json",
            HTTP_X_DEVICE_ID="google-second-device",
        )
        self.assertEqual(again.status_code, 200)
        self.assertNotEqual(again.json()["token"], response.json()["token"])
        self.assertEqual(DeviceSession.objects.filter(user=user, revoked_at__isnull=True).count(), 2)
