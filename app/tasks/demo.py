from app.tasks.celery_app import celery_app


@celery_app.task(name="flowpilot.tasks.add_numbers")
def add_numbers(a: int, b: int) -> int:
    """A simple task to test Celery."""
    return a + b
