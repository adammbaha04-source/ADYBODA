"""Groq Free Tier usage accounting (metadata only)."""
from fleet.models import AiUsageEvent


def record_groq_success(feature, model, response_data):
    usage = response_data.get("usage") or {}
    prompt = usage.get("prompt_tokens") or 0
    completion = usage.get("completion_tokens") or 0
    total = usage.get("total_tokens") or (prompt + completion)
    AiUsageEvent.objects.create(
        feature=feature,
        model=model,
        status="success",
        prompt_tokens=max(0, int(prompt)),
        completion_tokens=max(0, int(completion)),
        total_tokens=max(0, int(total)),
    )


def record_groq_error(feature, model, error):
    code = getattr(error, "code", None)
    status = "rate_limited" if code == 429 else ("http_error" if code else "network_error")
    AiUsageEvent.objects.create(
        feature=feature,
        model=model,
        status=status,
        http_status=code if isinstance(code, int) and 100 <= code <= 599 else None,
    )
