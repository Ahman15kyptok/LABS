from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, TypeAdapter, ValidationError

from .models import Counts, Event
from .platform import PlatformError
from .plugins import count_cases, count_events, failing


PLATFORM_VERSION = "lab-1"
EVENTS = TypeAdapter(list[Event])
Plugin = Callable[[list[dict[str, str]]], Counts]


def plugin_source(module) -> str:
    return Path(module.__file__).read_text(encoding="utf-8")


class DemoPlatform:
    """Стенд запускает заранее зарегистрированные учебные плагины."""

    def __init__(self):
        self.plugins = {
            plugin_source(module): module.run for module in (count_events, count_cases, failing)
        }
        self.instances: dict[str, Plugin] = {}

    def connect(self, version: str, code: Path) -> str:
        return self.connect_source(version, code.read_text(encoding="utf-8"))

    def execute(self, handle: str, journal: Path) -> Counts:
        return self.execute_events(handle, journal.read_text(encoding="utf-8"))

    def connect_source(self, version: str, source_code: str) -> str:
        if version != PLATFORM_VERSION:
            raise PlatformError(f"Версия стенда {version} недоступна.")
        plugin = self.plugins.get(source_code)
        if plugin is None:
            raise PlatformError("Стенд не распознал исходник учебного плагина.")
        handle = str(uuid4())
        self.instances[handle] = plugin
        return handle

    def execute_events(self, handle: str, events_json: str) -> Counts:
        plugin = self.instances.pop(handle, None)
        if plugin is None:
            raise PlatformError("Экземпляр прогона отсутствует или уже использован.")
        try:
            events = EVENTS.validate_json(events_json)
        except ValidationError as error:
            raise PlatformError("Некорректный формат журнала событий.") from error
        try:
            return plugin([event.model_dump() for event in events])
        except RuntimeError as error:
            raise PlatformError(str(error)) from error


class ConnectRequest(BaseModel):
    version: str
    source_code: str


class ExecuteRequest(BaseModel):
    events_json: str


def create_demo_platform_app(platform: DemoPlatform) -> FastAPI:
    app = FastAPI(title="Учебный тестовый стенд")

    @app.post("/instances")
    def connect(request: ConnectRequest) -> str:
        try:
            return platform.connect_source(request.version, request.source_code)
        except PlatformError as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/instances/{handle}/run")
    def execute(handle: str, request: ExecuteRequest) -> Counts:
        try:
            return platform.execute_events(handle, request.events_json)
        except PlatformError as error:
            raise HTTPException(422, str(error)) from error

    return app
