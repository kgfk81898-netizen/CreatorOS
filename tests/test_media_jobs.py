import pytest

from creatoros.media_jobs import (
    InvalidMediaJobTransition,
    MediaJob,
    MediaJobState,
)


def make_job():
    return MediaJob(
        job_id="shot-001",
        provider="example",
        idempotency_key="project-1-shot-001-attempt-1",
    )


def test_submission_persists_provider_task_id():
    job = make_job().transition(
        MediaJobState.SUBMITTED, provider_task_id="vendor-task-123"
    )
    assert job.state == MediaJobState.SUBMITTED
    assert job.provider_task_id == "vendor-task-123"
    assert not job.may_submit_to_another_provider


def test_unknown_submission_cannot_fallback_until_reconciled():
    job = make_job().transition(MediaJobState.OUTCOME_UNKNOWN)
    assert not job.may_submit_to_another_provider
    with pytest.raises(InvalidMediaJobTransition):
        job.transition(MediaJobState.SUBMITTED, provider_task_id="second-task")


def test_reconcile_unknown_to_running_then_success():
    job = make_job().transition(MediaJobState.OUTCOME_UNKNOWN)
    job.transition(MediaJobState.RUNNING, provider_task_id="original-task")
    job.transition(
        MediaJobState.SUCCEEDED,
        media_url="https://media.example/output.mp4",
    )
    assert job.state == MediaJobState.SUCCEEDED
    assert job.provider_task_id == "original-task"


def test_success_requires_task_id_and_media_url():
    with pytest.raises(InvalidMediaJobTransition):
        make_job().transition(MediaJobState.SUCCEEDED)


def test_failed_terminal_job_allows_fallback():
    job = make_job().transition(
        MediaJobState.FAILED,
        failure_code="quota_exhausted",
        failure_message="Provider rejected before accepting the task",
    )
    assert job.may_submit_to_another_provider
    with pytest.raises(InvalidMediaJobTransition):
        job.transition(MediaJobState.RUNNING, provider_task_id="late-task")


def test_replayed_webhook_is_idempotent():
    job = make_job().transition(
        MediaJobState.SUBMITTED, provider_task_id="vendor-task-123"
    )
    job.transition(MediaJobState.RUNNING)
    job.transition(MediaJobState.RUNNING)
    assert job.provider_task_id == "vendor-task-123"


def test_archive_requires_completed_media():
    job = make_job().transition(
        MediaJobState.SUBMITTED, provider_task_id="vendor-task-123"
    )
    job.transition(
        MediaJobState.SUCCEEDED,
        media_url="https://media.example/output.mp4",
    )
    job.transition(MediaJobState.ARCHIVED)
    assert job.state == MediaJobState.ARCHIVED
    with pytest.raises(InvalidMediaJobTransition):
        job.transition(MediaJobState.RUNNING)
