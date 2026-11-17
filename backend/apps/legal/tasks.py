from celery import shared_task

from .models import AiRequest


@shared_task
def run_ai_request(request_id: str) -> None:
    """Answer one AI question or update request (see ai.py); the page polls for the result."""
    from .ai import run
    req = AiRequest.objects.filter(pk=request_id, status='pending').first()
    if req is not None:
        run(req)
