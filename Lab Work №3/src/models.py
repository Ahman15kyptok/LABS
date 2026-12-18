from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, computed_field


Counts = dict[str, Annotated[int, Field(ge=0, strict=True)]]
StageStatus = Literal["passed", "failed", "skipped"]
RunState = Literal["queued", "running", "completed"]


class Event(BaseModel):
    case: str
    activity: str


class CheckRequest(BaseModel):
    plugin_version_id: int = Field(gt=0)
    control_example_id: int = Field(gt=0)


class CheckJob(CheckRequest):
    run_id: UUID
    attempt_id: UUID
    platform_version: str
    source_code: str
    events: list[Event]
    expected: Counts
    comparison_rule: str


class Difference(BaseModel):
    activity: str
    expected: int | None
    actual: int | None


class StageResult(BaseModel):
    status: StageStatus
    detail: str | None = None
    differences: list[Difference] = Field(default_factory=list)


class VerificationProtocol(BaseModel):
    connect: StageResult
    execute: StageResult
    compare: StageResult

    @computed_field
    @property
    def status(self) -> Literal["passed", "failed"]:
        stages = (self.connect, self.execute, self.compare)
        return "passed" if all(stage.status == "passed" for stage in stages) else "failed"


class ReportSubmission(BaseModel):
    attempt_id: UUID
    protocol: VerificationProtocol


class CheckView(BaseModel):
    run_id: UUID
    state: RunState
    protocol: VerificationProtocol | None = None
