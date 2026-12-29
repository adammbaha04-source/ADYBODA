import hashlib

from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle


class LoginThrottle(AnonRateThrottle):
    """Majaribio ya kuingia: kikomo kwa kila IP (kiwango kiko kwenye settings: 'login')."""
    scope = "login"


class AccountLoginThrottle(SimpleRateThrottle):
    """Rate-limit password attempts per normalized username, across source IPs."""
    scope = "login_account"

    def get_cache_key(self, request, view):
        username = str(request.data.get("username") or "").strip().casefold()
        if not username:
            return None
        # Hash the identifier so usernames are not stored in cache keys.
        ident = hashlib.sha256(username.encode("utf-8")).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}


class RegisterThrottle(AnonRateThrottle):
    """Usajili wa owner mpya: kikomo kwa kila IP (kiwango kiko kwenye settings: 'register')."""
    scope = "register"
