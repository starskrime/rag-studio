from app.worker import celery_app


def test_worker_replies_to_ping_and_ping_task_returns_pong():
    """Wiring T07 builds on: ping task registered and a live worker answers."""
    assert "app.ping" in celery_app.tasks
    assert celery_app.tasks["app.ping"]() == "pong"
    assert celery_app.control.ping(timeout=2.0)
    assert celery_app.control.inspect(timeout=2.0).ping()
