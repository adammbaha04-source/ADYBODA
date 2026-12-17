from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from fleet.incident_ai import _safe_incident, _fingerprint, analyze_incident
from fleet.models import AiUsageEvent


class IncidentInputTests(TestCase):
    def test_accepts_only_persistent_failure_and_allowlisted_fields(self):
        out = _safe_incident({
            "service": "API + database",
            "classification": "persistent_failure",
            "attempts": [
                {"result": "failure", "error": "HTTP 503"},
                {"result": "failure", "error": "HTTP 503"},
            ],
            "raw_logs": "must never pass through",
        })
        self.assertEqual(out["service"], "API + database")
        self.assertNotIn("raw_logs", out)
        self.assertEqual(out["attempt_count"], 2)

    def test_rejects_healthy_and_unknown_service(self):
        with self.assertRaises(ValueError):
            _safe_incident({"classification": "healthy"})
        with self.assertRaises(ValueError):
            _safe_incident({
                "service": "Database dump",
                "classification": "persistent_failure",
                "attempts": [{"error": "failed"}],
            })

    def test_fingerprint_is_bounded_for_usage_feature_field(self):
        incident = {
            "service": "Frontend",
            "classification": "persistent_failure",
            "http_status": 503,
            "error": "HTTP 503",
            "attempt_count": 3,
        }
        self.assertLessEqual(len(_fingerprint(incident)), 32)


class IncidentAnalysisBudgetTests(TestCase):
    def setUp(self):
        self.incident = {
            "service": "Frontend",
            "classification": "persistent_failure",
            "http_status": 503,
            "error": "HTTP 503",
            "attempt_count": 3,
        }

    def test_recent_same_incident_is_suppressed_without_groq_call(self):
        AiUsageEvent.objects.create(
            feature=_fingerprint(self.incident),
            model="openai/gpt-oss-20b",
            status="success",
        )
        with patch("fleet.incident_ai.urllib.request.urlopen") as groq:
            result = analyze_incident(self.incident)
        self.assertEqual(result["status"], "duplicate_suppressed")
        groq.assert_not_called()

    def test_daily_limit_blocks_third_distinct_incident(self):
        for index in range(2):
            AiUsageEvent.objects.create(
                feature=f"incident-test-{index}",
                model="openai/gpt-oss-20b",
                status="success",
            )
        with patch("fleet.incident_ai.urllib.request.urlopen") as groq:
            result = analyze_incident(self.incident)
        self.assertEqual(result["status"], "daily_limit")
        groq.assert_not_called()

    def test_missing_key_does_not_call_groq(self):
        with patch.dict("os.environ", {"GROQ_API_KEY": ""}), \
             patch("fleet.incident_ai.urllib.request.urlopen") as groq:
            result = analyze_incident(self.incident)
        self.assertEqual(result["status"], "unavailable")
        groq.assert_not_called()


class IncidentEndpointAuthTests(TestCase):
    def test_valid_monitor_identity_can_request_bounded_analysis(self):
        client = APIClient()
        with patch("fleet.incident_ai_views.verify_github_oidc", return_value={"repository": "adammbaha04-source/ADYBODA"}), \\
             patch("fleet.incident_ai_views.analyze_incident", return_value={
                 "status": "analyzed",
                 "cause": "HTTP 503",
                 "impact": "Huduma haipatikani.",
                 "confidence": "medium",
                 "recommended_actions": ["Kagua logs."],
                 "model": "openai/gpt-oss-20b",
             }):
            response = client.post(
                "/api/monitoring/ai-diagnosis/",
                {
                    "service": "API + database",
                    "classification": "persistent_failure",
                    "attempts": [{"result": "failure", "http_status": 503}],
                },
                format="json",
                HTTP_AUTHORIZATION="Bearer valid-test-token",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "analyzed")

    def test_endpoint_rejects_invalid_oidc(self):
        client = APIClient()
        with patch("fleet.incident_ai_views.verify_github_oidc", side_effect=ValueError("bad token")):
            response = client.post(
                "/api/monitoring/ai-diagnosis/",
                {"classification": "persistent_failure"},
                format="json",
                HTTP_AUTHORIZATION="Bearer invalid",
            )
        self.assertEqual(response.status_code, 403)
