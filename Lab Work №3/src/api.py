from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException

from .models import CheckJob, CheckRequest, CheckView, ReportSubmission
from .repository import ProjectRepository


class CheckJobPublisher:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    def publish(self, request: CheckRequest) -> CheckView | None:
        run_id = uuid4()
        if self.repository.enqueue(run_id, request):
            return CheckView(run_id=run_id, state="queued")
        return None


def create_app(repository: ProjectRepository, lease_seconds: int = 60) -> FastAPI:
    app = FastAPI(title="Проверка плагина")
    publisher = CheckJobPublisher(repository)

    @app.post("/checks", status_code=202)
    def start_check(request: CheckRequest) -> CheckView:
        queued = publisher.publish(request)
        if queued is None:
            raise HTTPException(404, "Контрольный пример не назначен этой версии плагина.")
        return queued

    @app.get("/checks/{run_id}")
    def get_check(run_id: UUID) -> CheckView:
        result = repository.get_check(run_id)
        if result is None:
            raise HTTPException(404, "Прогон не найден.")
        return result

    @app.post("/internal/checks/claim")
    def claim_next() -> CheckJob | None:
        return repository.claim_next(lease_seconds)

    @app.put("/internal/checks/{run_id}/protocol", status_code=204)
    def submit_protocol(run_id: UUID, submission: ReportSubmission) -> None:
        if not repository.save_protocol(run_id, submission):
            raise HTTPException(409, "Попытка устарела или протокол уже сохранён с другим содержимым.")

    return app
