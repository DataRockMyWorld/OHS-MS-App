"""
Settings for the automated test suite:

    python manage.py test --settings=config.settings.test

Uses the same PostgreSQL server as development (Django creates and drops a
separate test_<DB_NAME> database), so constraint and transaction behaviour
matches production. Uploaded files go to a throwaway directory.
"""
import tempfile

from .base import *  # noqa

DEBUG = False

ALLOWED_HOSTS = ['testserver', 'localhost']

PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
MEDIA_ROOT = tempfile.mkdtemp(prefix='ohsms-test-media-')
STATIC_ROOT = tempfile.mkdtemp(prefix='ohsms-test-static-')

# Throttles are exercised by their own test with override_settings.
REST_FRAMEWORK = {**REST_FRAMEWORK, 'DEFAULT_THROTTLE_RATES': {  # noqa: F405
    'public_report': '10000/hour', 'uploads': '10000/hour', 'password_link': '10000/hour',
}}

# Run Celery tasks inline; tests must never need a broker.
CELERY_TASK_ALWAYS_EAGER = True

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'null': {'class': 'logging.NullHandler'}},
    'root': {'handlers': ['null']},
}
