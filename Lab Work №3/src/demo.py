from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from .api import create_app
from .comparison import ExactCounts
from .demo_platform import DemoPlatform, PLATFORM_VERSION, create_demo_platform_app, plugin_source
from .models import CheckView, VerificationProtocol
from .platform import HttpPlatform
from .plugins import count_cases, count_events, failing
from .repository import ProjectRepository
from .worker import JobHandler, PluginVerificationService, ProtocolPublisher, QueueClient


JOURNAL = [
    {"case": "A", "activity": "Проверка"},
    {"case": "A", "activity": "Оплата"},
    {"case": "A", "activity": "Проверка"},
]
EXPECTED = {"Проверка": 2, "Оплата": 1}


@contextmanager
def demo_database(database_url: str) -> Iterator[Engine]:
    schema = f"lab3_demo_{uuid4().hex}"
    admin_engine = create_engine(database_url)
    try:
        with admin_engine.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
        engine = create_engine(database_url, connect_args={"options": f"-csearch_path={schema}"})
        try:
            ddl = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
            with engine.begin() as conn:
                conn.exec_driver_sql(ddl)
            yield engine
        finally:
            engine.dispose()
            with admin_engine.begin() as conn:
                conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    finally:
        admin_engine.dispose()


def seed_demo(engine: Engine) -> tuple[dict[str, int], int]:
    plugin_sources = {
        "Совпадение": plugin_source(count_events),
        "Расхождение": plugin_source(count_cases),
        "Отказ подключения": "# Версия плагина вне каталога стенда",
        "Ошибка запуска": plugin_source(failing),
    }
    plugins = {}
    with engine.begin() as conn:
        project_id = conn.execute(text("""
            INSERT INTO project (name) VALUES ('Частоты действий') RETURNING id
        """)).scalar_one()
        platform_id = conn.execute(text("""
            INSERT INTO platform_version (platform, version)
            VALUES ('Учебный стенд', :version) RETURNING id
        """), {"version": PLATFORM_VERSION}).scalar_one()
        example_id = conn.execute(text("""
            INSERT INTO control_example (project_id, name, events, expected, comparison_rule)
            VALUES (:project, 'Заявка A', CAST(:events AS jsonb), CAST(:expected AS jsonb), 'exact_counts')
            RETURNING id
        """), {
            "project": project_id,
            "events": json.dumps(JOURNAL, ensure_ascii=False),
            "expected": json.dumps(EXPECTED, ensure_ascii=False),
        }).scalar_one()
        for revision, (label, source) in enumerate(plugin_sources.items(), start=1):
            plugin_id = conn.execute(text("""
                INSERT INTO plugin_version (project_id, platform_version_id, revision, source_code, instruction)
                VALUES (:project, :platform, :revision, :source, 'Запустить через учебный стенд.')
                RETURNING id
            """), {
                "project": project_id, "platform": platform_id, "revision": revision, "source": source
            }).scalar_one()
            conn.execute(text("""
                INSERT INTO plugin_control_example (plugin_version_id, control_example_id, project_id)
                VALUES (:plugin, :example, :project)
            """), {"plugin": plugin_id, "example": example_id, "project": project_id})
            plugins[label] = plugin_id
    return plugins, example_id


def run_demo(engine: Engine) -> dict[str, VerificationProtocol]:
    plugin_ids, example_id = seed_demo(engine)
    repository = ProjectRepository(engine)
    results = {}
    with (
        TestClient(create_app(repository)) as web,
        TestClient(create_demo_platform_app(DemoPlatform())) as stand,
    ):
        verification = PluginVerificationService(
            HttpPlatform(stand), {"exact_counts": ExactCounts()}, ProtocolPublisher(web)
        )
        worker = JobHandler(QueueClient(web), verification)
        for label, plugin_id in plugin_ids.items():
            created = web.post("/checks", json={
                "plugin_version_id": plugin_id, "control_example_id": example_id
            })
            created.raise_for_status()
            run_id = created.json()["run_id"]
            worker.run_once()
            response = web.get(f"/checks/{run_id}")
            response.raise_for_status()
            check = CheckView.model_validate(response.json())
            if check.state != "completed" or check.protocol is None:
                raise RuntimeError(f"Протокол для прогона {run_id} не сохранён.")
            results[label] = check.protocol
    return results


def main() -> None:
    database_url = os.environ.get("LAB3_DATABASE_URL")
    if database_url is None:
        raise SystemExit("Задайте LAB3_DATABASE_URL. Команды приведены в LAB_3_RUN.md.")
    status_names = {"passed": "пройдено", "failed": "ошибка", "skipped": "пропущено"}
    with demo_database(database_url) as engine:
        with engine.connect() as conn:
            version = conn.execute(text("SHOW server_version")).scalar_one()
        print(f"PostgreSQL {version}\n", flush=True)
        for label, protocol in run_demo(engine).items():
            print(f"{label} → {status_names[protocol.status]}")
            for title, stage in (
                ("Подключение", protocol.connect),
                ("Запуск", protocol.execute),
                ("Сравнение", protocol.compare),
            ):
                detail = f" ({stage.detail})" if stage.detail else ""
                print(f"  {title}: {status_names[stage.status]}{detail}")
                for difference in stage.differences:
                    print(f"    {difference.activity}: ожидалось {difference.expected}, получено {difference.actual}")
            print()


if __name__ == "__main__":
    main()
