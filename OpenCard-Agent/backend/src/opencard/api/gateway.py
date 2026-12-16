"""Resolve every task operation inside the authenticated user's workspace."""

import asyncio
import re
import threading
from collections.abc import Callable
from pathlib import Path

from opencard.auth import AuthError, User
from opencard.auth.storage import directory
from opencard.contracts import CardSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import ToolchainConfig
from opencard.contracts.model import ModelClient
from opencard.contracts.tasks import ModifyCommand, SubmitCommand, TaskView
from opencard.library.service import LibraryService
from opencard.mobile_preview import READING_HINT, reading_preview
from opencard.orchestration.service import LocalTaskService
from opencard.trend_preview import TREND_HINT, trend_preview

from .locking import exclusive


class UserTaskGateway:
    def __init__(
        self,
        root: Path,
        project: Path,
        client_factory: Callable[[], ModelClient],
        *,
        config: ToolchainConfig | None = None,
        enabled: bool = False,
    ):
        self.root, self.project = directory(root), project.resolve()
        self.users = directory(self.root / "users")
        self.factory, self.config, self.enabled = client_factory, config, enabled
        self._admission = threading.Lock()
        self._active: tuple[str, str] | None = None

    def service(self, user: User) -> LocalTaskService:
        if not re.fullmatch(r"usr_[0-9a-f]{32}", user.id):
            raise AuthError("UNAUTHENTICATED")
        root = directory(self.users / user.id / "tasks")
        if not root.is_relative_to(self.users):
            raise ValueError("Invalid user workspace")
        return LocalTaskService(
            root,
            profile=self.project / "backend/examples/profile-static-three-sizes.json",
            template=self.project / "examples/baseline-card",
            template_manifest=self.project / "schemas/examples/v0.1/source-manifest.json",
            client_factory=self.factory,
            config=self.config,
        )

    def submit(
        self, user: User, description: str, key: str, hint: str = READING_HINT
    ) -> tuple[TaskView, bool]:
        service = self.service(user)
        previous = service.find_submission(key)
        if not self.enabled and previous is None:
            raise AuthError("GENERATION_UNAVAILABLE", 503)
        targets = DisplayTargets.model_validate_json(
            (self.project / "backend/examples/display-targets-three-sizes.json").read_bytes()
        )
        view, created = service.submit_with_status(
            SubmitCommand(
                description=description.strip() + hint,
                idempotency_key=key,
                sizes=list(targets.sizes),
                display_targets=targets,
                max_model_calls=2,
                max_active_seconds=150,
            ),
            original_description=description,
        )
        return view, created

    def submit_card(self, user: User, description: str, key: str) -> tuple[TaskView, bool]:
        return self.submit(user, description, key, "")

    def delivery(self, user: User, request_id: str) -> dict[str, object]:
        service = self.service(user)
        task = service.get(request_id)
        if task.state != "COMPLETED":
            raise AuthError("TASK_NOT_COMPLETED", 409)
        work = self.library(user).index(request_id)
        if work is None:
            raise AuthError("WORK_RESOURCE_UNAVAILABLE", 409)
        return {"requestId": request_id, "workId": work.work_id}

    def submit_trend(self, user: User, description: str, key: str) -> tuple[TaskView, bool]:
        return self.submit(user, description, key, TREND_HINT)

    def trend_preview(self, user: User, request_id: str) -> dict[str, object]:
        service = self.service(user)
        task = service.get(request_id)
        if task.state != "COMPLETED":
            raise AuthError("TASK_NOT_COMPLETED", 409)
        card = CardSpec.model_validate_json(service.read_artifact(request_id, "card_spec"))
        value = trend_preview(card)
        if value is None:
            raise AuthError("TREND_PREVIEW_UNSUPPORTED", 422)
        return value

    def revise(self, user: User, work_id: str, description: str, key: str) -> TaskView:
        library = self.library(user)
        work = library.get(work_id)
        if not self.enabled and library.tasks.find_submission(key) is None:
            raise AuthError("GENERATION_UNAVAILABLE", 503)
        return library.tasks.modify(
            work.request_id,
            ModifyCommand(
                description=description.strip(),
                idempotency_key=key, max_model_calls=2, max_active_seconds=150,
            ),
            original_description=description,
        )

    def run(self, user: User, request_id: str) -> TaskView:
        service = self.service(user)
        view = service.get(request_id)
        if service.is_claimed(request_id) or view.state != "RECEIVED":
            self.sync_work(user, view)
            return view
        if not self.enabled:
            raise AuthError("GENERATION_UNAVAILABLE", 503)
        identity = (user.id, request_id)
        with self._admission:
            if self._active == identity:
                return service.get(request_id)
            if self._active is not None:
                raise AuthError("TASK_WORKER_BUSY", 429, 1)
            self._active = identity
        try:
            with exclusive(self.root / ".api-generation.lock"):
                result = asyncio.run(service.advance(request_id))
                self.sync_work(user, result)
                return result
        except AuthError:
            # A competing execution of this same request may now own the lock.
            if service.is_claimed(request_id):
                return service.get(request_id)
            raise
        finally:
            with self._admission:
                self._active = None

    def library(self, user: User) -> LibraryService:
        return LibraryService(self.service(user), user.id)

    def sync_work(self, user: User, view: TaskView) -> None:
        if view.state == "COMPLETED":
            try:
                self.library(user).try_index(view.request_id)
            except Exception:
                # A later library read repairs missing projections. Never rerun paid work.
                pass

    def preview(self, user: User, request_id: str) -> dict[str, str | int]:
        service = self.service(user)
        task = service.get(request_id)
        if task.state != "COMPLETED":
            raise AuthError("TASK_NOT_COMPLETED", 409)
        card = CardSpec.model_validate_json(service.read_artifact(request_id, "card_spec"))
        value = reading_preview(card)
        if value is None:
            raise AuthError("READING_PREVIEW_UNSUPPORTED", 422)
        return value
