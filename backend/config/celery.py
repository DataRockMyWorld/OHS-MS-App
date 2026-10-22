"""
Celery application for background work (report PDF generation, notification
delivery, etc.). docker-compose starts a worker with `celery -A config.celery`.

Settings are read from Django settings using the CELERY_ namespace, so broker
and serializer configuration live in config/settings/base.py.
"""
import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')

app = Celery('config')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
