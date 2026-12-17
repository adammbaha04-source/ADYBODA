from unittest.mock import patch

from django.test import TestCase

from fleet.groq_usage import record_groq_error, record_groq_success
from fleet.models import AiUsageEvent


class GroqFreeTierUsageTests(TestCase):
    def test_success_records_token_metadata_without_prompt_content(self):
        record_groq_success("chat", "openai/gpt-oss-20b", {
            "usage": {"prompt_tokens": 120, "completion_tokens": 35, "total_tokens": 155},
            "choices": [{"message": {"content": "private prompt/response"}}],
        })
        event = AiUsageEvent.objects.get()
        self.assertEqual(event.status, "success")
        self.assertEqual(event.total_tokens, 155)
        self.assertFalse(hasattr(event, "prompt"))
        self.assertNotIn("private prompt", str(event.__dict__))

    def test_http_429_is_recorded_as_rate_limited(self):
        error = type("RateLimitError", (Exception,), {"code": 429})()
        record_groq_error("insights", "openai/gpt-oss-120b", error)
        event = AiUsageEvent.objects.get()
        self.assertEqual(event.status, "rate_limited")
        self.assertEqual(event.http_status, 429)

    def test_network_error_is_recorded_without_sensitive_details(self):
        record_groq_error("chat", "openai/gpt-oss-20b", TimeoutError("private request details"))
        event = AiUsageEvent.objects.get()
        self.assertEqual(event.status, "network_error")
        self.assertIsNone(event.http_status)
