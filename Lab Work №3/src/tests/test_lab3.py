from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import text

from lab3.api import create_app
from lab3.comparison import ExactCounts
from lab3.demo import demo_database, run_demo, seed_demo
from lab3.demo_platform import DemoPlatform, PLATFORM_VERSION, create_demo_platform_app, plugin_source
from lab3.platform import HttpPlatform, PlatformError
from lab3.plugins import count_events
from lab3.repository import ProjectRepository


class ComparisonTests(unittest.TestCase):
    def test_order_is_ignored_and_missing_and_extra_activities_are_reported(self):
        rule = ExactCounts()
        self.assertEqual(rule.compare({"Оплата": 1, "Проверка": 2}, {"Проверка": 2, "Оплата": 1}), [])
        differences = rule.compare({"Новое": 1, "Проверка": 0}, {"Проверка": 0, "Оплата": 1})
        self.assertEqual(
            [(item.activity, item.expected, item.actual) for item in differences],
            [("Новое", None, 1), ("Оплата", 1, None)],
        )

    def test_both_platform_adapters_follow_same_contract(self):
        direct = DemoPlatform()
        with (
            TemporaryDirectory() as directory,
            TestClient(create_demo_platform_app(DemoPlatform())) as client,
        ):
            code = Path(directory) / "plugin.py"
            code.write_text(plugin_source(count_events), encoding="utf-8")
            journal = Path(directory) / "events.json"
            journal.write_text('[]', encoding="utf-8")
            for platform in (direct, HttpPlatform(client)):
                with self.subTest(adapter=type(platform).__name__):
                    with self.assertRaises(PlatformError):
                        platform.connect("unknown", code)
                    handle = platform.connect(PLATFORM_VERSION, code)
                    self.assertEqual(platform.execute(handle, journal), {})
                    with self.assertRaises(PlatformError):
                        platform.execute(handle, journal)


@unittest.skipUnless(os.environ.get("LAB3_DATABASE_URL"), "Задайте LAB3_DATABASE_URL для тестов PostgreSQL.")
class IntegrationTests(unittest.TestCase):
    def test_end_to_end_protocols_for_all_branches(self):
        with demo_database(os.environ["LAB3_DATABASE_URL"]) as engine:
            protocols = run_demo(engine)
        expected = {
            "Совпадение": ("passed", "passed", "passed"),
            "Расхождение": ("passed", "passed", "failed"),
            "Отказ подключения": ("failed", "skipped", "skipped"),
            "Ошибка запуска": ("passed", "failed", "skipped"),
        }
        for label, statuses in expected.items():
            protocol = protocols[label]
            self.assertEqual((protocol.connect.status, protocol.execute.status, protocol.compare.status), statuses)
        diff = protocols["Расхождение"].compare.differences
        self.assertEqual([(item.activity, item.expected, item.actual) for item in diff], [("Проверка", 2, 1)])

    def test_queue_excludes_parallel_claim_and_rejects_stale_submission(self):
        with demo_database(os.environ["LAB3_DATABASE_URL"]) as engine, TestClient(
            create_app(ProjectRepository(engine))
        ) as client:
            plugins, example = seed_demo(engine)
            request = {"plugin_version_id": plugins["Совпадение"], "control_example_id": example}
            self.assertEqual(client.post("/checks", json={**request, "control_example_id": example + 1}).status_code, 404)
            queued = client.post("/checks", json=request)
            self.assertEqual(queued.status_code, 202)
            run_id = queued.json()["run_id"]
            self.assertEqual(client.get(f"/checks/{run_id}").json()["state"], "queued")
            with ThreadPoolExecutor(max_workers=2) as pool:
                replies = list(pool.map(lambda _: client.post("/internal/checks/claim").json(), range(2)))
            self.assertEqual(sum(reply is None for reply in replies), 1)
            first = next(reply for reply in replies if reply is not None)
            self.assertEqual(client.get(f"/checks/{run_id}").json()["state"], "running")
            with engine.begin() as conn:
                conn.execute(text("UPDATE verification_run SET claimed_until = clock_timestamp()"))
            second = client.post("/internal/checks/claim").json()
            self.assertNotEqual(first["attempt_id"], second["attempt_id"])
            body = {"protocol": {stage: {"status": "passed"} for stage in ("connect", "execute", "compare")}}
            endpoint = f"/internal/checks/{run_id}/protocol"
            self.assertEqual(client.put(endpoint, json={**body, "attempt_id": first["attempt_id"]}).status_code, 409)
            current = {**body, "attempt_id": second["attempt_id"]}
            self.assertEqual(client.put(endpoint, json=current).status_code, 204)
            self.assertEqual(client.put(endpoint, json=current).status_code, 204)
            self.assertEqual(client.get(f"/checks/{run_id}").json()["state"], "completed")
