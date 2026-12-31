from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.models import DeviceSession

User = get_user_model()


class DeviceSessionSecurityTests(APITestCase):
    """Security regression tests for per-device credentials and revocation."""

    def setUp(self):
        self.user_a = User.objects.create_user(
            username="session_user_a", password="Strong-Test-Pass-2026!"
        )
        self.user_b = User.objects.create_user(
            username="session_user_b", password="Strong-Test-Pass-2026!"
        )

    def login(self, username, device_id):
        return self.client.post(
            "/api/auth/token/",
            {"username": username, "password": "Strong-Test-Pass-2026!"},
            format="json",
            HTTP_X_DEVICE_ID=device_id,
            HTTP_X_DEVICE_NAME="Security test device",
        )

    def test_refresh_token_is_single_use_and_rotates_credentials(self):
        login = self.login("session_user_a", "device-a")
        self.assertEqual(login.status_code, 200)
        old_refresh = login.data["refresh_token"]

        refreshed = self.client.post(
            "/api/auth/refresh/", {"refresh_token": old_refresh}, format="json"
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertNotEqual(refreshed.data["token"], login.data["token"])
        self.assertNotEqual(refreshed.data["refresh_token"], old_refresh)

        replay = self.client.post(
            "/api/auth/refresh/", {"refresh_token": old_refresh}, format="json"
        )
        self.assertEqual(replay.status_code, 401)

    def test_user_cannot_revoke_another_users_device_session(self):
        login_a = self.login("session_user_a", "device-a")
        login_b = self.login("session_user_b", "device-b")
        self.assertEqual(login_a.status_code, 200)
        self.assertEqual(login_b.status_code, 200)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {login_a.data['token']}")
        response = self.client.delete(
            "/api/auth/devices/",
            {"session_id": login_b.data["session_id"]},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            DeviceSession.objects.filter(
                session_id=login_b.data["session_id"], revoked_at__isnull=True
            ).exists()
        )

    def test_user_can_revoke_own_device_session(self):
        login = self.login("session_user_a", "device-a")
        self.assertEqual(login.status_code, 200)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {login.data['token']}")
        response = self.client.delete(
            "/api/auth/devices/",
            {"session_id": login.data["session_id"]},
            format="json",
        )
        self.assertEqual(response.status_code, 204)
        self.assertTrue(
            DeviceSession.objects.filter(
                session_id=login.data["session_id"], revoked_at__isnull=False
            ).exists()
        )

    def test_logout_all_revokes_access_and_refresh_credentials(self):
        login = self.login("session_user_a", "device-a")
        self.assertEqual(login.status_code, 200)
        access = login.data["token"]
        refresh = login.data["refresh_token"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {access}")
        response = self.client.post("/api/auth/logout-all/")
        self.assertEqual(response.status_code, 204)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {access}")
        protected = self.client.get("/api/me/")
        self.assertEqual(protected.status_code, 401)

        refresh_response = self.client.post(
            "/api/auth/refresh/", {"refresh_token": refresh}, format="json"
        )
        self.assertEqual(refresh_response.status_code, 401)
