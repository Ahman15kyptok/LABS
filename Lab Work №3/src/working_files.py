from collections.abc import Iterator
from contextlib import contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from .models import CheckJob


class RunFiles(NamedTuple):
    code: Path
    journal: Path


@contextmanager
def working_files(job: CheckJob) -> Iterator[RunFiles]:
    with TemporaryDirectory(prefix=f"lab3-{job.attempt_id}-") as directory:
        root = Path(directory)
        files = RunFiles(code=root / "plugin.py", journal=root / "events.json")
        files.code.write_text(job.source_code, encoding="utf-8")
        events = [event.model_dump() for event in job.events]
        files.journal.write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")
        yield files
