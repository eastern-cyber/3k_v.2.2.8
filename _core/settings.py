# _core/settings.py
"""
Django settings for _core project.
"""

import os
import dj_database_url
from pathlib import Path
from environ import Env

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

env = Env()
env.read_env()

ENVIRONMENT = env('ENVIRONMENT', default='development')

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-your-dev-key')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = ENVIRONMENT == 'development'

# Allow all hosts initially (update with your Railway domain later)
ALLOWED_HOSTS = [
    'v223.3kok.app',
    'v226.3kok.app',
    'v227.3kok.app',
    'v228.3kok.app',
    '3k.dfi.fund',
    '3kok.dfi.fund',
    '3k-v228.dfi.fund',
    '3k-v226.up.railway.app',
    '3k-v227.up.railway.app',
    '3k-v228.up.railway.app',
    '3kok.up.railway.app',
    'kokkokkok.up.railway.app',
    'healthcheck.railway.app',
    '127.0.0.1',
    'localhost'
]

CSRF_TRUSTED_ORIGINS = [
    'https://v223.3kok.app',
    'https://v226.3kok.app',
    'https://v227.3kok.app',
    'https://v228.3kok.app',
    'https://3k.dfi.fund',
    'https://3kok.dfi.fund',
    'https://3k-v228.dfi.fund',
    'https://3k-v226.up.railway.app',
    'https://3k-v227.up.railway.app',
    'https://3k-v228.up.railway.app',
    'https://3kok.up.railway.app',
    'https://kokkokkok.up.railway.app',
    'https://127.0.0.1',
    'https://localhost'
]

# Application definition
INSTALLED_APPS = [
    'daphne',
    'channels',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'wallet_auth',
    'a_pages',
    
    # My apps
    'a_posts',
    'a_users',
    'a_network',
    'a_search',
    'a_notifications',
    'a_messages',
    'a_channels',
    
    # Third party
    'django_browser_reload',
    'django_htmx',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'allauth.socialaccount.providers.facebook',
    
    # Tailwind CSS
    'tailwind',
    'theme',
]

# Tailwind CSS settings
TAILWIND_APP_NAME = 'theme'  # <-- ADDED

# ... rest of your settings remain the same ...

# Add Site ID
SITE_ID = 1

# SOCIALACCOUNT_PROVIDERS = {
#     'google': {
#         'SCOPE': ['profile', 'email'],
#     },
#     'facebook': {
#         'SCOPE': ['public_profile', 'email'],
#     },
# }

# Facebook OAuth settings
SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'SCOPE': [
            'profile',
            'email',
        ],
        'AUTH_PARAMS': {
            'access_type': 'online',
        },
        'OAUTH_PKCE_ENABLED': True,
    },
    'facebook': {
        'METHOD': 'oauth2',
        'SCOPE': ['email', 'public_profile'],
        'AUTH_PARAMS': {'auth_type': 'reauthenticate'},
        'FIELDS': [
            'id',
            'email',
            'name',
            'first_name',
            'last_name',
            'verified',
            'locale',
            'timezone',
            'link',
            'gender',
            'updated_time',
            'picture.width(250).height(250)'
        ],
        'EXCHANGE_TOKEN': True,
        'VERIFIED_EMAIL': True,
        'VERSION': 'v18.0',  # Use the latest version
    }
}

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'django_htmx.middleware.HtmxMiddleware',
    'allauth.account.middleware.AccountMiddleware',
]

if DEBUG:
    MIDDLEWARE += ['django_browser_reload.middleware.BrowserReloadMiddleware']

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
    #'metamask_auth.backend.MetaMaskBackend',      # Add the wallet backend
    #'web3auth.backend.Web3Backend',               # <-- ADD THIS
]
# Optional: Automatically create a user record when a new wallet connects
META_MASK_AUTH_CREATE_USER = True

ROOT_URLCONF = '_core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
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

ASGI_APPLICATION = '_core.asgi.application'

# Channels - Use InMemoryChannelLayer (Redis can be added later)
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels.layers.InMemoryChannelLayer',
    }
}

# ------------------------------------------------------------------
# Databases
# ------------------------------------------------------------------
# Primary app DB (unchanged). Uses DATABASE_URL in production,
# SQLite locally.
if os.environ.get('DATABASE_URL'):
    DATABASES = {
        'default': dj_database_url.config(
            conn_max_age=600,
            ssl_require=True
        )
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# ------------------------------------------------------------------
# Secondary read-only DB (members table, e.g. Neon "neondb")
# ------------------------------------------------------------------
# Only add it when SECONDARY_DATABASE_URL is present AND differs
# from DATABASE_URL. This avoids duplicate work when both point to
# the same database.
SECONDARY_DATABASE_URL = os.environ.get("SECONDARY_DATABASE_URL")

if SECONDARY_DATABASE_URL and SECONDARY_DATABASE_URL != os.environ.get("DATABASE_URL"):
    DATABASES["secondary"] = dj_database_url.parse(
        SECONDARY_DATABASE_URL,
        conn_max_age=600,
        ssl_require=True,
    )
    
# Password validation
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

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# Media files
if ENVIRONMENT == "development":
    MEDIA_ROOT = BASE_DIR / "media"
else:
    MEDIA_ROOT = "/app/media"

MEDIA_URL = '/media/'

if ENVIRONMENT == "production":
    try:
        os.makedirs(MEDIA_ROOT, exist_ok=True)
    except OSError:
        pass

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'a_users.CustomUser'

# ============================================================================
# Email Configuration - Resend
# ============================================================================

RESEND_API_KEY = os.getenv('RESEND_API_KEY', '')

if ENVIRONMENT == 'production':
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = 'smtp.resend.com'
    EMAIL_PORT = 587
    EMAIL_USE_TLS = True
    EMAIL_HOST_USER = 'resend'  # Literally the word 'resend'
    EMAIL_HOST_PASSWORD = RESEND_API_KEY
    DEFAULT_FROM_EMAIL = 'KokKokKok <noreply@mail.3kok.app>'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
    DEFAULT_FROM_EMAIL = 'KokKokKok <noreply@mail.3kok.app>'

# AllAuth email settings
ACCOUNT_EMAIL_SUBJECT_PREFIX = ''
ACCOUNT_EMAIL_VERIFICATION = 'none'

# Authentication settings
LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/'
ACCOUNT_LOGIN_METHODS = {'username', 'email'}
ACCOUNT_FORMS = {'signup': 'a_users.forms.CustomSignupForm'}

# AllAuth social login settings
SOCIALACCOUNT_LOGIN_ON_GET = True
SOCIALACCOUNT_AUTO_SIGNUP = False
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_ADAPTER = "a_users.adapters.socialSignupAdapter"

# Security settings for Railway
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True