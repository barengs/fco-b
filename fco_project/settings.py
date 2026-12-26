"""
Django settings for fco_project project.
"""

import os
from pathlib import Path
from corsheaders.defaults import default_headers

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/4.2/howto/deployment/checklist/

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False').lower() in ('true', '1')

# SECURITY WARNING: keep the secret key used in production secret!
_env_secret_key = os.environ.get('SECRET_KEY', '')
if not DEBUG and (not _env_secret_key or _env_secret_key.startswith('django-insecure-')):
    raise RuntimeError("SECRET_KEY yang aman wajib disetel di environment saat DEBUG=False.")
SECRET_KEY = _env_secret_key or 'django-insecure-local-dev-only-key'

raw_allowed_hosts = os.environ.get('ALLOWED_HOSTS', '')
if raw_allowed_hosts:
    ALLOWED_HOSTS = [h.strip() for h in raw_allowed_hosts.split(',') if h.strip() and h.strip() != '*']
else:
    ALLOWED_HOSTS = ['fishpro.id', 'api.fishpro.id', 'backend', 'localhost', '127.0.0.1']

CORS_PREFLIGHT_MAX_AGE = 86400
CORS_ALLOW_ALL_ORIGINS = False


# Application definition

INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'channels',
    "corsheaders",
    'rest_framework',
    'rest_framework.authtoken',  # Add this for token authentication
    'drf_spectacular',
    'admin_module',  # Add the new admin module
    'owners',
    'authentication',
    'ships',
    'fish',
    'catches',
    'regions',
    'blockchain',  # Add the blockchain module
    'iot_scales',   # Smart IoT scales module
    'notifications',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

CORS_ALLOWED_ORIGINS = [
    "https://fishpro.id",
    "https://api.fishpro.id",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

CORS_ALLOW_HEADERS = [
    *default_headers,
    "x-client-app",
]

CSRF_TRUSTED_ORIGINS = [
    "https://fishpro.id",
    "https://api.fishpro.id",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

if DEBUG:
    _dev_origins = [
        "http://localhost:8081",
        "http://localhost:5174",
        "http://localhost:3000",
        "http://localhost:32100",
        "http://127.0.0.1:8081",
        "http://127.0.0.1:3000",
    ]
    CORS_ALLOWED_ORIGINS.extend(_dev_origins)
    CSRF_TRUSTED_ORIGINS.extend(_dev_origins)

ROOT_URLCONF = 'fco_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'fco_project.wsgi.application'
ASGI_APPLICATION = 'fco_project.asgi.application'

# Channel Layers Configuration (Redis Pub/Sub with InMemory fallback)
REDIS_HOST = os.environ.get('REDIS_HOST', 'localhost')
REDIS_PORT = os.environ.get('REDIS_PORT', '6379')
REDIS_URL = os.environ.get('REDIS_URL', f'redis://{REDIS_HOST}:{REDIS_PORT}/0')

if os.environ.get('USE_REDIS', 'True').lower() in ('true', '1') and not os.environ.get('DISABLE_REDIS'):
    CHANNEL_LAYERS = {
        'default': {
            'BACKEND': 'channels_redis.core.RedisChannelLayer',
            'CONFIG': {
                'hosts': [REDIS_URL],
            },
        },
    }
else:
    CHANNEL_LAYERS = {
        'default': {
            'BACKEND': 'channels.layers.InMemoryChannelLayer',
        },
    }


# Database
# https://docs.djangoproject.com/en/4.2/ref/settings/#databases

if os.environ.get('USE_SQLITE', 'False').lower() in ('true', '1') or os.environ.get('DB_ENGINE') == 'sqlite':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    # Supports both DB_* (standard Docker) and POSTGRES_* environment variables
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('DB_NAME') or os.environ.get('POSTGRES_DB', 'fishpro'),
            'USER': os.environ.get('DB_USER') or os.environ.get('POSTGRES_USER', 'fishpro'),
            'PASSWORD': os.environ.get('DB_PASSWORD') or os.environ.get('POSTGRES_PASSWORD', 'fishpro'),
            'HOST': os.environ.get('DB_HOST') or os.environ.get('POSTGRES_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT') or os.environ.get('POSTGRES_PORT', '5432'),
            'CONN_MAX_AGE': 60,
            'CONN_HEALTH_CHECKS': True,
        }
    }


# Password validation
# https://docs.djangoproject.com/en/4.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Password hashing: Argon2id primary (fast native C + memory-hard), PBKDF2 fallback
# for seamless automatic upgrade of existing user hashes on next login.
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'django.contrib.auth.hashers.BCryptSHA256PasswordHasher',
    'django.contrib.auth.hashers.ScryptPasswordHasher',
]


# Internationalization
# https://docs.djangoproject.com/en/4.2/topics/i18n/

LANGUAGE_CODE = 'id'  # Changed to Indonesian

TIME_ZONE = 'Asia/Jakarta'  # Changed to Jakarta timezone

USE_I18N = True

USE_TZ = True

# Add locale paths for translations
import os
LOCALE_PATHS = [
    os.path.join(BASE_DIR, 'locale'),
]


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/4.2/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedStaticFilesStorage'

# Default primary key field type
# https://docs.djangoproject.com/en/4.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Custom User Model
AUTH_USER_MODEL = 'owners.CustomUser'

# Django REST Framework settings
REST_FRAMEWORK = {
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '30/minute',
        'user': '300/minute',
        'auth_login': '5/minute',
        'auth_otp': '5/minute',
        'ship_check': '15/minute',
        'predict_quota': '20/minute',
    },
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
}

# Explicit encoding settings
DEFAULT_CHARSET = 'utf-8'

# Authentication backends
AUTHENTICATION_BACKENDS = [
    'owners.authentication.ShipNumberOrUsernameBackend',
    'django.contrib.auth.backends.ModelBackend',  # Default backend as fallback
]

# drf-spectacular settings
SPECTACULAR_SETTINGS = {
    'TITLE': 'FCO Fish Catch Management API',
    'DESCRIPTION': '''API Django REST untuk mengelola laporan tangkapan ikan dari pemilik kapal.

Sistem ini menyediakan endpoint untuk manajemen lengkap data penangkapan ikan, kapal, pemilik, dan spesies.

Semua endpoint API memerlukan otentikasi kecuali untuk endpoint pendaftaran dan login.

Cara Penggunaan:
1. Daftar akun baru melalui endpoint registrasi
2. Login untuk mendapatkan token otentikasi
3. Gunakan token dalam header Authorization: Token <token_anda>
4. Akses endpoint sesuai dengan peran dan hak akses Anda

Endpoint penting:
- POST /api/auth/register/ - Pendaftaran pengguna baru
- POST /api/auth/login/ - Login pengguna
- POST /api/auth/refresh/ - Refresh token otentikasi
- GET /api/ships/check/ - Memeriksa registrasi kapal
- GET /api/ships/ai-recommendations/ - Mendapatkan rekomendasi kapal dengan penangkapan ikan terbaik berdasarkan AI
''',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'LANGUAGES': [
        ('id', 'Indonesian'),
        ('en', 'English'),
    ],
    'SCHEMA_PATH_PREFIX': '/api/',
    'TAGS': [
        {
            'name': 'Authentication', 
            'description': 'Endpoint untuk otentikasi pengguna (login, registrasi, refresh token)'
        },
        {
            'name': 'Dashboard',
            'description': 'Endpoint ringkasan metrik dan analitik agregat per peran pengguna (Admin, Regulator, Owner, Captain)'
        },
        {
            'name': 'Admin', 
            'description': 'Endpoint untuk manajemen sistem administrasi (peran, hak akses, menu)'
        },
        {
            'name': 'Owners', 
            'description': 'Endpoint untuk manajemen pemilik kapal (perorangan atau perusahaan)'
        },
        {
            'name': 'Captains', 
            'description': 'Endpoint untuk manajemen nahkoda (informasi lisensi dan pengalaman)'
        },
        {
            'name': 'Ships', 
            'description': '''Endpoint untuk manajemen kapal (registrasi, spesifikasi, laporan tangkapan)

Termasuk fitur AI untuk rekomendasi kapal dan prediksi kuota berkelanjutan'''
        },
        {
            'name': 'Fish Species', 
            'description': 'Endpoint untuk manajemen spesies ikan (katalog dan informasi detail)'
        },
        {
            'name': 'Fish Catches', 
            'description': 'Endpoint untuk manajemen laporan tangkapan ikan (pelaporan dan detail)'
        },
        {
            'name': 'PNBP Predictions',
            'description': 'Endpoint peramalan dan analitik PNBP masa depan berbasis 4 metode ensemble AI'
        },
        {
            'name': 'Fishing Areas', 
            'description': 'Endpoint untuk manajemen wilayah penangkapan ikan (lokasi dan koordinat WPP)'
        },
        {
            'name': 'IoT Smart Scale', 
            'description': 'Endpoint integrasi timbangan pintar IoT di pelabuhan (penerimaan data berat, streaming realtime SSE ke frontend, dan penyimpanan tangkapan)'
        },
        {
            'name': 'Blockchain',
            'description': 'Endpoint audit kriptografis dan imutabilitas buku besar transaksi perikanan'
        },
        {
            'name': 'Notifications',
            'description': 'Endpoint pusat notifikasi per peran pengguna dengan ringkasan status terkini'
        },
    ],
}

# Update the templates directory configuration to include our custom templates
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            BASE_DIR / 'fco_project' / 'templates',
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

# Localization settings
USE_L10N = True

# Email settings (uses SMTP when EMAIL_HOST is configured, falls back to console in dev)
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() in ('true', '1')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'FishPro <noreply@fishpro.id>')
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.smtp.EmailBackend'
    if EMAIL_HOST
    else 'django.core.mail.backends.console.EmailBackend',
)

# Production HTTPS, HSTS & Cookie Security
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True').lower() in ('true', '1')
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_HTTPONLY = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

# Structured Security & Application Logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            'format': '{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}'
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'json',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'security.audit': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}