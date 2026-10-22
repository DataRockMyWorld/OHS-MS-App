"""
Production settings (config/wsgi.py defaults to this module).

Refuses to start without a real SECRET_KEY, explicit ALLOWED_HOSTS and private
S3-compatible media storage: uploaded evidence (incident photos, documents)
must never be served from a public path. Throttle counters live in Redis so
every worker process shares them.
"""
from django.core.exceptions import ImproperlyConfigured
from decouple import config, Csv

from .base import *  # noqa

DEBUG = False

SECRET_KEY = config('SECRET_KEY', default='')
if not SECRET_KEY or SECRET_KEY.startswith('django-insecure') or len(SECRET_KEY) < 50:
    raise ImproperlyConfigured('Set a random SECRET_KEY of at least 50 characters for production.')

ALLOWED_HOSTS = config('ALLOWED_HOSTS', cast=Csv())
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('Set ALLOWED_HOSTS to the real host names for production.')

CSRF_TRUSTED_ORIGINS = config('CSRF_TRUSTED_ORIGINS', default='', cast=Csv())

# ── Media: private object storage only ────────────────────────────────────────
if not USE_S3:  # noqa: F405
    raise ImproperlyConfigured(
        'Production requires USE_S3=True: media is stored privately and served by short-lived signed URLs.'
    )
AWS_DEFAULT_ACL = 'private'
AWS_QUERYSTRING_AUTH = True
# Signed links to evidence expire quickly; the page fetches a fresh one when needed.
AWS_QUERYSTRING_EXPIRE = config('AWS_QUERYSTRING_EXPIRE', default=300, cast=int)

# ── HTTPS and cookies (TLS terminates at the proxy) ───────────────────────────
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=True, cast=bool)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
# Start small; raise to 31536000 once HTTPS is confirmed on every host.
SECURE_HSTS_SECONDS = config('SECURE_HSTS_SECONDS', default=3600, cast=int)
SECURE_HSTS_INCLUDE_SUBDOMAINS = config('SECURE_HSTS_INCLUDE_SUBDOMAINS', default=False, cast=bool)

# ── Shared cache for throttling ───────────────────────────────────────────────
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': config('REDIS_URL'),
    },
}
