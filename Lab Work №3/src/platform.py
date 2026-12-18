from pathlib import Path
from typing import Protocol

import httpx
from pydantic import TypeAdapter, ValidationError

from .models import Counts


class PlatformError(Exception):
    """Диагностика подключения или исполнения."""


class Platform(Protocol):
    def connect(self, version: str, code: Path) -> str:
        """Подключить файл к чистому экземпляру или поднять PlatformError."""
        ...

    def execute(self, handle: str, journal: Path) -> Counts:
        """Исполнить плагин один раз или поднять PlatformError."""
        ...


class HttpPlatform:
    def __init__(self, client: httpx.Client):
        self.client = client

    def connect(self, version: str, code: Path) -> str:
        payload = {"version": version, "source_code": code.read_text(encoding="utf-8")}
        return self._post("/instances", payload, TypeAdapter(str))

    def execute(self, handle: str, journal: Path) -> Counts:
        payload = {"events_json": journal.read_text(encoding="utf-8")}
        return self._post(f"/instances/{handle}/run", payload, TypeAdapter(Counts))

    def _post[T](self, path: str, payload: dict[str, str], response_type: TypeAdapter[T]) -> T:
        try:
            response = self.client.post(path, json=payload)
            response.raise_for_status()
            return response_type.validate_python(response.json())
        except httpx.HTTPStatusError as error:
            try:
                detail = error.response.json().get("detail")
            except (ValueError, AttributeError):
                detail = None
            if not isinstance(detail, str):
                detail = f"Тестовый стенд вернул HTTP {error.response.status_code}."
            raise PlatformError(detail) from error
        except httpx.RequestError as error:
            raise PlatformError("Вызов тестового стенда завершился сетевой ошибкой.") from error
        except (ValidationError, ValueError) as error:
            raise PlatformError("Тестовый стенд вернул ответ неожиданного формата.") from error
