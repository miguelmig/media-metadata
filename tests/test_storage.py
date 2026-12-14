import csv
from datetime import UTC, datetime
from typing import ClassVar

import pytest

from content_metadata.storage import CsvRepository, RunRow, TableRow
from content_metadata.storage.csv_repo import SchemaMismatchError


class ThingRow(TableRow):
    table_name: ClassVar[str] = "things"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")
    run_id: str
    idx: int
    label: str
    score: float | None
    flag: bool


def _run(run_id: str = "r1") -> RunRow:
    now = datetime.now(UTC)
    return RunRow(
        run_id=run_id,
        content_id="c1",
        extractor="things",
        extractor_version="1",
        cache_key="k",
        status="ok",
        started_at=now,
        finished_at=now,
    )


def test_save_and_dedupe(tmp_path):
    repo = CsvRepository(tmp_path)
    rows = [ThingRow(run_id="r1", idx=i, label=f"t{i}", score=None, flag=i == 0) for i in range(3)]
    repo.save_run(_run(), rows)
    repo.save_run(_run(), rows)  # idempotent

    assert CsvRepository(tmp_path).has_run("r1")
    with (tmp_path / "things.csv").open() as fh:
        data = list(csv.DictReader(fh))
    assert len(data) == 3
    assert data[0] == {"run_id": "r1", "idx": "0", "label": "t0", "score": "", "flag": "true"}


def test_schema_mismatch(tmp_path):
    (tmp_path / "things.csv").write_text("run_id,idx\n")
    repo = CsvRepository(tmp_path)
    with pytest.raises(SchemaMismatchError):
        repo.save_run(_run(), [ThingRow(run_id="r1", idx=0, label="x", score=1.0, flag=False)])
