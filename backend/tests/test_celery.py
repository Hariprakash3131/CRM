"""The worker must know every task the code enqueues (tests run eagerly and would not notice)."""

from config.celery import app

EXPECTED_TASKS = [
    "apps.platform.messaging.tasks.deliver_message",
]


def test_worker_registers_all_tasks():
    app.loader.import_default_modules()  # what `celery worker` does at start-up
    missing = [name for name in EXPECTED_TASKS if name not in app.tasks]
    assert missing == []
