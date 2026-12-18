from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

import httpx

from .comparison import ComparisonRule
from .models import CheckJob, ReportSubmission, StageResult, VerificationProtocol
from .platform import Platform, PlatformError
from .working_files import working_files


class ClaimSource(Protocol):
    def claim_next(self) -> CheckJob | None: ...


class ProtocolSink(Protocol):
    def publish(self, run_id: UUID, submission: ReportSubmission) -> None: ...


class QueueClient:
    def __init__(self, client: httpx.Client):
        self.client = client

    def claim_next(self) -> CheckJob | None:
        response = self.client.post("/internal/checks/claim")
        response.raise_for_status()
        payload = response.json()
        return CheckJob.model_validate(payload) if payload is not None else None


class ProtocolPublisher:
    def __init__(self, client: httpx.Client):
        self.client = client

    def publish(self, run_id: UUID, submission: ReportSubmission) -> None:
        response = self.client.put(
            f"/internal/checks/{run_id}/protocol", json=submission.model_dump(mode="json")
        )
        response.raise_for_status()


class PluginVerificationService:
    def __init__(
        self,
        platform: Platform,
        rules: Mapping[str, ComparisonRule],
        publisher: ProtocolSink,
    ):
        self.platform = platform
        self.rules = rules
        self.publisher = publisher

    def verify(self, job: CheckJob) -> VerificationProtocol:
        protocol = self._run(job)
        self.publisher.publish(
            job.run_id, ReportSubmission(attempt_id=job.attempt_id, protocol=protocol)
        )
        return protocol

    def _run(self, job: CheckJob) -> VerificationProtocol:
        passed = StageResult(status="passed")
        skipped = StageResult(status="skipped")
        try:
            with working_files(job) as files:
                try:
                    handle = self.platform.connect(job.platform_version, files.code)
                except PlatformError as error:
                    return VerificationProtocol(
                        connect=StageResult(status="failed", detail=str(error)),
                        execute=skipped, compare=skipped,
                    )
                try:
                    actual = self.platform.execute(handle, files.journal)
                except PlatformError as error:
                    return VerificationProtocol(
                        connect=passed, execute=StageResult(status="failed", detail=str(error)),
                        compare=skipped,
                    )
        except OSError:
            return VerificationProtocol(
                connect=StageResult(status="failed", detail="Ошибка подготовки рабочих файлов."),
                execute=skipped, compare=skipped,
            )

        rule = self.rules.get(job.comparison_rule)
        if rule is None:
            compare = StageResult(status="failed", detail="Правило сравнения не поддерживается.")
        else:
            differences = rule.compare(actual, job.expected)
            compare = StageResult(
                status="failed" if differences else "passed", differences=differences
            )
        return VerificationProtocol(connect=passed, execute=passed, compare=compare)


class JobHandler:
    def __init__(self, queue: ClaimSource, service: PluginVerificationService):
        self.queue = queue
        self.service = service

    def run_once(self) -> VerificationProtocol | None:
        job = self.queue.claim_next()
        return self.service.verify(job) if job is not None else None
