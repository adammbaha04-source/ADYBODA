from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase


@override_settings(REST_FRAMEWORK={"DEFAULT_THROTTLE_RATES": {"register": "100/hour"}})
class RegisterTests(APITestCase):
    def setUp(self):
        cache.clear()

    def valid_body(self, **overrides):
        body = {
            "full_name": "Adam Mbaha",
            "business_name": "Ady Bajaj",
            "phone": "0712345678",
            "username": "adam2026",
            "password": "Strong@Pass2026",
        }
        body.update(overrides)
        return body

    def test_owner_registers_with_all_details_and_gets_token(self):
        response = self.client.post("/api/auth/register/", self.valid_body(), format="json")
        self.assertEqual(response.status_code, 201)
        self.assertIn("token", response.data)
        self.assertFalse(response.data["needs_onboarding"])

        user = get_user_model().objects.get(username="adam2026")
        self.assertTrue(user.check_password("Strong@Pass2026"))
        self.assertEqual(user.email, "")

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        profile = self.client.get("/api/me/").data
        self.assertEqual(profile["role"], "owner")
        self.assertEqual(profile["full_name"], "Adam Mbaha")
        self.assertEqual(profile["business_name"], "Ady Bajaj")
        self.assertEqual(profile["phone"], "0712345678")
        self.assertTrue(profile["onboarding_complete"])

        vehicle = self.client.post(
            "/api/vehicles/",
            {"name": "NEW1", "daily_target": 16000, "working_days_count": 6},
            format="json",
        )
        self.assertEqual(vehicle.status_code, 201)

    def test_duplicate_username_is_rejected_case_insensitively(self):
        first = self.client.post("/api/auth/register/", self.valid_body(), format="json")
        self.assertEqual(first.status_code, 201)
        duplicate = self.client.post(
            "/api/auth/register/",
            self.valid_body(username="ADAM2026", phone="0711111111"),
            format="json",
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_missing_fields_and_weak_password_are_rejected(self):
        missing = self.client.post(
            "/api/auth/register/",
            {"full_name": "Adam", "username": "adam2", "password": "Strong@Pass2026"},
            format="json",
        )
        self.assertEqual(missing.status_code, 400)

        for weak_password in ("secret123", "SECRET@123", "StrongPassword@", "Strong@"):
            response = self.client.post(
                "/api/auth/register/",
                self.valid_body(username="user" + str(len(weak_password)) + str(ord(weak_password[0])), password=weak_password),
                format="json",
            )
            self.assertEqual(response.status_code, 400)
