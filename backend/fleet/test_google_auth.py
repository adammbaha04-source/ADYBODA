from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from fleet.models import GoogleIdentity, UserProfile

User = get_user_model()


@override_settings(GOOGLE_CLIENT_ID="test-google-client-id")
class GoogleOwnerAuthenticationTests(APITestCase):
    url = "/api/auth/google/"
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "test-google-client-id",
        "sub": "google-subject-123",
        "email": "owner@example.com",
        "email_verified": True,
        "name": "Test Owner",
    }

    @patch("fleet.views.verify_google_id_token")
    def test_new_google_owner_completes_onboarding_and_receives_token(self, verify):
        verify.return_value = self.claims

        first = self.client.post(self.url, {"id_token": "valid-google-token"}, format="json")
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.data["needs_onboarding"])
        self.assertEqual(first.data["email"], "owner@example.com")
        self.assertFalse(User.objects.filter(email="owner@example.com").exists())

        completed = self.client.post(
            self.url,
            {
                "id_token": "valid-google-token",
                "business_name": "Ady Bajaj Transport",
                "phone": "0712345678",
            },
            format="json",
        )
        self.assertEqual(completed.status_code, 201)
        self.assertIn("token", completed.data)

        user = User.objects.get(email="owner@example.com")
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.username, "owner@example.com")
        self.assertEqual(user.profile.full_name, "Test Owner")
        self.assertEqual(user.profile.business_name, "Ady Bajaj Transport")
        self.assertEqual(user.profile.phone, "0712345678")
        self.assertEqual(user.google_identity.google_sub, "google-subject-123")
        self.assertFalse(user.groups.exists())

    @patch("fleet.views.verify_google_id_token")
    def test_existing_google_identity_signs_in_without_creating_duplicate(self, verify):
        verify.return_value = self.claims
        user = User.objects.create_user("owner@example.com", email="owner@example.com")
        GoogleIdentity.objects.create(
            user=user, google_sub="google-subject-123", email="owner@example.com"
        )

        response = self.client.post(self.url, {"id_token": "valid-google-token"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.data)
        self.assertEqual(User.objects.filter(email="owner@example.com").count(), 1)

    @patch("fleet.views.verify_google_id_token")
    def test_email_collision_is_not_linked_automatically(self, verify):
        verify.return_value = self.claims
        User.objects.create_user("owner@example.com", email="owner@example.com", password="secret123")

        response = self.client.post(self.url, {"id_token": "valid-google-token"}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(User.objects.filter(email="owner@example.com").count(), 1)
        self.assertFalse(GoogleIdentity.objects.exists())

    @patch("fleet.views.verify_google_id_token")
    def test_unverified_google_email_is_rejected(self, verify):
        verify.return_value = {**self.claims, "email_verified": False}

        response = self.client.post(self.url, {"id_token": "valid-google-token"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.exists())

    @patch("fleet.views.verify_google_id_token", side_effect=ValueError("bad token"))
    def test_invalid_google_token_is_rejected(self, verify):
        response = self.client.post(self.url, {"id_token": "invalid"}, format="json")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(User.objects.exists())

    @patch("fleet.views.verify_google_id_token")
    def test_google_identity_attached_to_team_member_cannot_sign_in_as_owner(self, verify):
        from fleet.models import Membership

        verify.return_value = self.claims
        owner = User.objects.create_user("business-owner", password="secret123")
        staff = User.objects.create_user("owner@example.com", email="owner@example.com")
        Membership.objects.create(user=staff, business_owner=owner, role="manager")
        GoogleIdentity.objects.create(
            user=staff, google_sub="google-subject-123", email="owner@example.com"
        )

        response = self.client.post(self.url, {"id_token": "valid-google-token"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("token", response.data)
