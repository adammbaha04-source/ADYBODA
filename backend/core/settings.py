from pathlib import Path
import os
import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from corsheaders.defaults import default_headers

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get('DJANGO_DEBUG', '0') == '1'

_secret_key = os.environ.get('DJANGO_SECRET_KEY')
if not _secret_key:
    if DEBUG:
        _secret_key = 'dev-only-insecure-key-change-me'
    else:
        raise ImproperlyConfigured('DJANGO_SECRET_KEY is not set.')
SECRET_KEY = _secret_key

ALLOWED_HOSTS = [h for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h]

# Google Sign-In: Client ID ya Web application (sawa na VITE_GOOGLE_CLIENT_ID kwenye frontend).
GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')

INSTALLED_APPS = [
    'corsheaders',
    'rest_framework',
    'rest_framework.authtoken',
    'fleet',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',  # lazima iwe juu kabisa
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

# Database
DATABASES = {
    'default': dj_database_url.config(
        default='sqlite:///' + str(BASE_DIR / 'db.sqlite3'),
        conn_max_age=0,
        conn_health_checks=True,
    )
}
DATABASES['default']['DISABLE_SERVER_SIDE_CURSORS'] = True
# Chaguo hizi ni za PostgreSQL pekee (Render). SQLite ya majaribio haizikubali.
if DATABASES['default']['ENGINE'].endswith('postgresql'):
    DATABASES['default']['OPTIONS'] = {
        'connect_timeout': 10,
        'sslmode': 'require',
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # HSTS: browser itakumbuka kutumia https pekee kwa mwaka mzima.
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SESSION_COOKIE_HTTPONLY = True

# CORS: app yako tu inaruhusiwa kuongea na API hii.
# Domain nyingine: weka CORS_EXTRA_ORIGINS kwenye Render, zitenganishe kwa koma.
CORS_ALLOWED_ORIGINS = [
    "https://adyboda.pages.dev",  # legacy frontend
    "https://usafiri360.co.tz",
    "https://www.usafiri360.co.tz",
    "http://localhost:5173",
] + [o.strip() for o in os.environ.get('CORS_EXTRA_ORIGINS', '').split(',') if o.strip()]
CORS_ALLOWED_ORIGIN_REGEXES = [r"^https://[a-z0-9-]+\.adyboda\.pages\.dev$"]
CORS_ALLOW_CREDENTIALS = False
CORS_ALLOW_HEADERS = list(default_headers) + ["cache-control", "x-device-id", "x-device-name"]

CSRF_TRUSTED_ORIGINS = [
    "https://adybajaj-api.onrender.com",
    "https://adyboda.pages.dev",  # legacy frontend
    "https://usafiri360.co.tz",
    "https://www.usafiri360.co.tz",
]


# Shared cache for DRF throttling. Configure REDIS_URL with Render Key Value's
# private URL to share rate limits across backend workers and restarts.
# Without REDIS_URL, keep the existing local-memory behavior for development.
REDIS_URL = os.environ.get("REDIS_URL", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "usafiri360",
            "TIMEOUT": 300,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "usafiri360-local-throttles",
        }
    }

REST_FRAMEWORK = {
    # Token pekee: bila cookies hakuna mlango wa CSRF kwenye API.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.authentication.ExpiringTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": None,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    # 'login' hutumika kwa IP; 'login_account' kwa username; 'register' kwa IP.
    # 'ai' inatumika na AiThrottle (fleet/ai_views.py), kwa /api/ai/insights/ na /api/ai/chart/.
    "DEFAULT_THROTTLE_RATES": {
        "anon": "30/min",
        "user": "600/min",
        "login": "10/min",
        "login_account": "10/min",
        "register": "5/hour",
        "ai": "10/hour",
        "incident_ai": "3/hour",
    },
}


# Web Push (VAPID) credentials. Push delivery stays disabled until keys are configured.
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
VAPID_SUBJECT = os.environ.get("VAPID_SUBJECT", "mailto:admin@usafiri360.co.tz").strip()
