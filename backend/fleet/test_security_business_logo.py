import base64
from io import BytesIO

from PIL import Image

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from fleet.models import Membership, UserProfile


class BusinessLogoUploadSecurityTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user("logo-owner", password="StrongPass123!")
        self.manager = User.objects.create_user("logo-manager", password="StrongPass123!")
        Membership.objects.create(
            user=self.manager,
            business_owner=self.owner,
            role="manager",
        )
        self.owner_token = Token.objects.create(user=self.owner)
        self.manager_token = Token.objects.create(user=self.manager)
        self.profile = UserProfile.objects.create(
            user=self.owner,
            full_name="Logo Owner",
            business_name="Usafiri Test",
            phone="0712345678",
        )

    def client_with(self, token):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return client

    @staticmethod
    def image_data(image_format="PNG", size=(32, 32), color="green"):
        output = BytesIO()
        Image.new("RGB", size, color).save(output, format=image_format)
        mime = "image/jpeg" if image_format == "JPEG" else f"image/{image_format.lower()}"
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        return f"data:{mime};base64,{encoded}"

    def test_owner_logo_upload_is_reencoded_as_safe_image(self):
        response = self.client_with(self.owner_token).patch(
            "/api/me/",
            {"business_logo": self.image_data("PNG")},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.business_logo.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")))

    def test_rejects_svg_even_when_claimed_as_image(self):
        payload = "data:image/png;base64," + base64.b64encode(
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        ).decode("ascii")
        response = self.client_with(self.owner_token).patch(
            "/api/me/", {"business_logo": payload}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_rejects_corrupted_image_bytes(self):
        payload = "data:image/png;base64," + base64.b64encode(b"not-an-image").decode("ascii")
        response = self.client_with(self.owner_token).patch(
            "/api/me/", {"business_logo": payload}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_rejects_animated_gif(self):
        frames = [Image.new("RGB", (8, 8), color) for color in ("red", "blue")]
        output = BytesIO()
        frames[0].save(output, format="GIF", save_all=True, append_images=frames[1:])
        payload = "data:image/gif;base64," + base64.b64encode(output.getvalue()).decode("ascii")
        response = self.client_with(self.owner_token).patch(
            "/api/me/", {"business_logo": payload}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_rejects_image_with_excessive_dimensions(self):
        payload = self.image_data("PNG", size=(2049, 1))
        response = self.client_with(self.owner_token).patch(
            "/api/me/", {"business_logo": payload}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_rejects_oversized_encoded_logo(self):
        payload = "data:image/png;base64," + ("A" * 180_000)
        response = self.client_with(self.owner_token).patch(
            "/api/me/", {"business_logo": payload}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_manager_cannot_replace_business_logo(self):
        response = self.client_with(self.manager_token).patch(
            "/api/me/",
            {"business_logo": self.image_data("PNG")},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.business_logo, "")

    def test_jpeg_with_appended_script_like_payload_is_reencoded_without_payload(self):
        output = BytesIO()
        Image.new("RGB", (32, 32), "green").save(output, format="JPEG")
        harmless_test_marker = b"<script>TEST_ONLY_DO_NOT_EXECUTE</script>"
        crafted_bytes = output.getvalue() + harmless_test_marker
        payload = "data:image/jpeg;base64," + base64.b64encode(crafted_bytes).decode("ascii")

        response = self.client_with(self.owner_token).patch(
            "/api/me/", {"business_logo": payload}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.profile.refresh_from_db()
        stored_bytes = base64.b64decode(self.profile.business_logo.split(",", 1)[1])
        self.assertNotIn(harmless_test_marker, stored_bytes)
        self.assertTrue(self.profile.business_logo.startswith("data:image/jpeg;base64,"))
        with Image.open(BytesIO(stored_bytes)) as stored_image:
            self.assertEqual(stored_image.format, "JPEG")
            self.assertEqual(stored_image.size, (32, 32))
