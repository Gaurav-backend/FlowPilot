from unittest.mock import Mock

import pytest
from celery.exceptions import Retry
from sqlalchemy.exc import SQLAlchemyError

from app.tasks import shipment_tasks


def test_webhook_task_processes_event_and_closes_session(
    monkeypatch,
):
    db = Mock()

    event = {
        "id": "evt_task_test",
        "description": "tracker.updated",
    }

    expected_result = {
        "processed": True,
        "duplicate": False,
    }

    monkeypatch.setattr(
        shipment_tasks,
        "SessionLocal",
        lambda: db,
    )

    process_mock = Mock(return_value=expected_result)

    monkeypatch.setattr(
        shipment_tasks,
        "process_easypost_webhook",
        process_mock,
    )

    result = shipment_tasks.process_easypost_webhook_task.run(event)

    assert result == expected_result

    process_mock.assert_called_once_with(
        db=db,
        event=event,
    )

    db.close.assert_called_once()


def test_webhook_task_closes_session_when_processing_fails(
    monkeypatch,
):
    db = Mock()

    event = {
        "id": "evt_failure_test",
        "description": "tracker.updated",
    }

    monkeypatch.setattr(
        shipment_tasks,
        "SessionLocal",
        lambda: db,
    )

    process_mock = Mock(side_effect=RuntimeError("Database processing failed"))

    monkeypatch.setattr(
        shipment_tasks,
        "process_easypost_webhook",
        process_mock,
    )

    with pytest.raises(
        RuntimeError,
        match="Database processing failed",
    ):
        shipment_tasks.process_easypost_webhook_task.run(event)

    db.close.assert_called_once()


def test_webhook_task_retries_on_sqlalchemy_error(
    monkeypatch,
):
    db = Mock()

    event = {
        "id": "evt_retry_test",
        "description": "tracker.updated",
    }

    monkeypatch.setattr(
        shipment_tasks,
        "SessionLocal",
        lambda: db,
    )

    database_error = SQLAlchemyError("Temporary database failure")

    process_mock = Mock(side_effect=database_error)

    monkeypatch.setattr(
        shipment_tasks,
        "process_easypost_webhook",
        process_mock,
    )

    retry_mock = Mock(side_effect=Retry())

    task = shipment_tasks.process_easypost_webhook_task

    monkeypatch.setattr(
        task,
        "retry",
        retry_mock,
    )

    with pytest.raises(Retry):
        task.run(event)

    retry_mock.assert_called_once()

    retry_kwargs = retry_mock.call_args.kwargs

    # Verify the original exception.
    assert retry_kwargs["exc"] is database_error

    # Verify retry configuration.
    assert task.max_retries == 5
    assert task.autoretry_for == (SQLAlchemyError,)
    assert task.retry_backoff is True
    assert task.retry_backoff_max == 300
    assert task.retry_jitter is True

    # Verify retry countdown.
    assert 0 <= retry_kwargs["countdown"] <= 300

    # Verify database session cleanup.
    db.close.assert_called_once()


def test_webhook_task_does_not_retry_on_unexpected_error(
    monkeypatch,
):
    db = Mock()

    event = {
        "id": "evt_no_retry_test",
        "description": "tracker.updated",
    }

    monkeypatch.setattr(
        shipment_tasks,
        "SessionLocal",
        lambda: db,
    )

    process_mock = Mock(side_effect=RuntimeError("Unexpected application error"))

    monkeypatch.setattr(
        shipment_tasks,
        "process_easypost_webhook",
        process_mock,
    )

    retry_mock = Mock()

    monkeypatch.setattr(
        shipment_tasks.process_easypost_webhook_task,
        "retry",
        retry_mock,
    )

    with pytest.raises(
        RuntimeError,
        match="Unexpected application error",
    ):
        shipment_tasks.process_easypost_webhook_task.run(event)

    retry_mock.assert_not_called()

    db.close.assert_called_once()
