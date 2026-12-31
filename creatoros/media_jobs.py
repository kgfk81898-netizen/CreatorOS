"""Provider-neutral asynchronous media job lifecycle.

This module models task submission and completion independently from any vendor
SDK. Provider adapters should persist the returned task ID immediately, map
vendor statuses to these states, and reconcile ambiguous submissions before
attempting any fallback.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class MediaJobState(str, Enum):
    CREATED = "created"
    SUBMITTED = "submitted"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    OUTCOME_UNKNOWN = "outcome_unknown"
    ARCHIVED = "archived"


class InvalidMediaJobTransition(ValueError):
    """Raised when a job attempts an illegal lifecycle transition."""


_ALLOWED = {
    MediaJobState.CREATED: {
        MediaJobState.SUBMITTED,
        MediaJobState.FAILED,
        MediaJobState.OUTCOME_UNKNOWN,
    },
    MediaJobState.SUBMITTED: {
        MediaJobState.RUNNING,
        MediaJobState.SUCCEEDED,
        MediaJobState.FAILED,
        MediaJobState.OUTCOME_UNKNOWN,
    },
    MediaJobState.RUNNING: {
        MediaJobState.SUCCEEDED,
        MediaJobState.FAILED,
        MediaJobState.OUTCOME_UNKNOWN,
    },
    # A reconciled unknown request may be found running, completed, or failed.
    # It cannot transition to SUBMITTED with a new ID: that could represent a
    # second paid request. Reconciliation must recover the original task ID.
    MediaJobState.OUTCOME_UNKNOWN: {
        MediaJobState.RUNNING,
        MediaJobState.SUCCEEDED,
        MediaJobState.FAILED,
    },
    MediaJobState.SUCCEEDED: {MediaJobState.ARCHIVED},
    MediaJobState.FAILED: set(),
    MediaJobState.ARCHIVED: set(),
}


@dataclass
class MediaJob:
    job_id: str
    provider: str
    idempotency_key: str
    state: MediaJobState = MediaJobState.CREATED
    provider_task_id: Optional[str] = None
    media_url: Optional[str] = None
    failure_code: Optional[str] = None
    failure_message: Optional[str] = None

    def transition(
        self,
        state: MediaJobState,
        *,
        provider_task_id: Optional[str] = None,
        media_url: Optional[str] = None,
        failure_code: Optional[str] = None,
        failure_message: Optional[str] = None,
    ) -> "MediaJob":
        # Replayed webhook/poll events are idempotent when they repeat the
        # current state. They must not erase already persisted task/output data.
        if state == self.state:
            return self

        if state not in _ALLOWED[self.state]:
            raise InvalidMediaJobTransition(
                f"Cannot move media job from {self.state.value} to {state.value}"
            )

        task_id = provider_task_id or self.provider_task_id
        if state in {
            MediaJobState.SUBMITTED,
            MediaJobState.RUNNING,
            MediaJobState.SUCCEEDED,
        } and not task_id:
            raise InvalidMediaJobTransition(
                f"{state.value} requires a persisted provider_task_id"
            )

        if state in {MediaJobState.SUCCEEDED, MediaJobState.ARCHIVED} and not (
            media_url or self.media_url
        ):
            raise InvalidMediaJobTransition(
                f"{state.value} requires a media_url"
            )

        # Once an ambiguous submit is reconciled, only the original provider ID
        # may be attached; replacing an already-known ID is always rejected.
        if self.provider_task_id and task_id and self.provider_task_id != task_id:
            raise InvalidMediaJobTransition("provider_task_id cannot be replaced")

        self.state = state
        self.provider_task_id = task_id
        self.media_url = media_url or self.media_url
        self.failure_code = failure_code
        self.failure_message = failure_message
        return self

    @property
    def may_submit_to_another_provider(self) -> bool:
        """Only a definite terminal failure permits router-level fallback."""
        return self.state == MediaJobState.FAILED
