"""Production settings guards and endpoint throttling."""
import os
import subprocess
import sys
from datetime import date
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from rest_framework.throttling import ScopedRateThrottle

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.testing import client_for, incident_payload, make_member, make_org

# 1×1 transparent PNG (synthetic)
PNG = bytes.fromhex(
    '89504e470d0a1a0a0000000d4948445200000001000000010806000000'
    '1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082'
)

GOOD_ENV = {
    'SECRET_KEY': 'x' * 64,
    'ALLOWED_HOSTS': 'ohs.example.test',
    'USE_S3': 'True',
    'AWS_ACCESS_KEY_ID': 'test', 'AWS_SECRET_ACCESS_KEY': 'test', 'AWS_STORAGE_BUCKET_NAME': 'test',
    'REDIS_URL': 'redis://localhost:6379/0',
}


def load_production_settings(**overrides) -> subprocess.CompletedProcess:
    env = {**os.environ, **GOOD_ENV, **overrides, 'DJANGO_SETTINGS_MODULE': 'config.settings.production'}
    return subprocess.run(
        [sys.executable, '-c', 'import django; django.setup(); from django.conf import settings; '
                               'print(settings.DEBUG, settings.AWS_DEFAULT_ACL, settings.SESSION_COOKIE_SECURE)'],
        env=env, capture_output=True, text=True, timeout=60,
    )


class ProductionSettingsTests(SimpleTestCase):

    def test_loads_with_complete_configuration(self):
        result = load_production_settings()
        self.assertEqual(result.returncode, 0, result.stderr[-800:])
        self.assertEqual(result.stdout.split(), ['False', 'private', 'True'])

    def test_refuses_insecure_or_missing_values(self):
        for overrides, message in [
            ({'SECRET_KEY': 'django-insecure-replace-me-with-a-real-secret-key'}, 'SECRET_KEY'),
            ({'ALLOWED_HOSTS': '*'}, 'ALLOWED_HOSTS'),
            ({'USE_S3': 'False'}, 'USE_S3'),
        ]:
            with self.subTest(message):
                result = load_production_settings(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)


class ThrottleTests(TestCase):

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_public_report_submissions_are_throttled(self):
        make_org('throttled', anonymous_reporting_enabled=True)
        payload = {'title': 'x', 'description': 'd', 'date_of_incident': date.today().isoformat()}
        with mock.patch.object(ScopedRateThrottle, 'THROTTLE_RATES', {'public_report': '2/hour'}):
            codes = [self.client.post('/api/v1/public/report/throttled/', payload, content_type='application/json').status_code
                     for _ in range(3)]
            # Checking availability is never throttled.
            self.assertEqual(self.client.get('/api/v1/public/report/throttled/').status_code, 200)
        self.assertEqual(codes, [201, 201, 429])

    def test_uploads_are_throttled(self):
        user = make_member(make_org('uploads'), 'staff', 'uma-upload')
        client = client_for(user)
        incident = client.post('/api/v1/incidents/', incident_payload(), format='json').json()['id']
        url = f'/api/v1/incidents/{incident}/attachments/'
        with mock.patch.object(ScopedRateThrottle, 'THROTTLE_RATES', {'uploads': '1/hour'}):
            first = client.post(url, {'file': SimpleUploadedFile('a.png', PNG, 'image/png')}, format='multipart')
            second = client.post(url, {'file': SimpleUploadedFile('b.png', PNG, 'image/png')}, format='multipart')
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 429)
