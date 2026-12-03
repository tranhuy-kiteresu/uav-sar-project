"""Versioned JSON/CSV experiment artifacts, independent of the simulator."""
from __future__ import annotations

import csv
import hashlib
import json
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

SCHEMA_VERSION = 1
TELEMETRY_FIELDS = (
    "run_id", "step", "time_s", "environment_time_s", "phase", "action",
    "action_success", "x", "y", "battery_wh", "battery_ratio",
    "energy_used_wh", "distance_m", "coverage", "weighted_coverage",
    "coverage_p1", "coverage_p2", "coverage_p3", "victims_found",
    "found_victim_ids", "wind_speed_m_s", "wind_dir_deg", "temperature_c",
    "environment_risk_at_uav", "environment_risk_max",
    "risk_prediction_score", "risk_prediction_level", "active_event_ids",
    "started_event_ids", "ended_event_ids",
)
FINAL_STATUSES = {"completed", "returned_early", "failed", "not_launched", "error", "interrupted"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def source_version(root: Path) -> dict[str, str]:
    """Fingerprint source bytes, including when no Git repository exists."""
    digest = hashlib.sha256()
    paths = [*root.glob("src/**/*.py"), *root.glob("scripts/**/*.py")]
    requirements = root / "requirements.txt"
    if requirements.is_file():
        paths.append(requirements)
    for path in sorted(paths):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return {"kind": "source-sha256", "sha256": digest.hexdigest()}


def save_source_snapshot(root: Path, destination: Path) -> dict:
    """Save local source/config provenance; this is not an off-device backup."""
    paths = set()
    for directory,suffixes in {"src":{'.py'},"scripts":{'.py'},"dashboard":{'.py'},
                               "tests":{'.py'},"configs":{'.yaml','.yml'},"docs":{'.md'}}.items():
        paths.update(p for p in (root/directory).rglob('*')
                     if p.is_file() and p.suffix in suffixes and '__pycache__' not in p.parts)
    paths.update(root/name for name in ('AGENTS.md','README.md','requirements.txt','pyproject.toml','.gitignore')
                 if (root/name).is_file())
    source = source_version(root)
    with zipfile.ZipFile(destination,'x',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(paths):
            archive.write(path,path.relative_to(root).as_posix())
        archive.writestr('SOURCE_VERSION.json',json.dumps(source))
    return {"file":destination.name,"sha256":hashlib.sha256(destination.read_bytes()).hexdigest(),
            "source_version":source,"files":len(paths)}


def _write_json(path: Path, value: Any) -> None:
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text + "\n", encoding="utf-8")
    # Windows readers/antivirus can briefly deny replacement even within our own run.
    for attempt in range(8):
        try:
            temporary.replace(path)
            break
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 7:
                raise
            time.sleep(.01 * (attempt + 1))


class RunStore:
    """Create a unique run and flush telemetry after each recorded action."""

    def __init__(self, root: Path, metadata: dict, environment: dict) -> None:
        self.run_id = (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
            + "_" + uuid4().hex
        )
        self.path = Path(root) / self.run_id
        self.metadata = {
            **metadata, "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id, "created_at_utc": _utc_now(),
            "finished_at_utc": None, "status": "running",
            "termination_reason": None,
        }
        environment = {**environment, "schema_version": SCHEMA_VERSION,
                       "run_id": self.run_id}
        # Validate before creating an experiment directory.
        json.dumps(self.metadata, allow_nan=False)
        json.dumps(environment, allow_nan=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.mkdir(exist_ok=False)
        _write_json(self.path / "metadata.json", self.metadata)
        _write_json(self.path / "environment.json", environment)
        self._file = (self.path / "telemetry.csv").open(
            "x", encoding="utf-8", newline=""
        )
        self._writer = csv.DictWriter(self._file, fieldnames=TELEMETRY_FIELDS)
        self._writer.writeheader()
        self._file.flush()
        self.rows = 0
        self.last_row: dict | None = None
        self._finished = False
        self.decision_trace: list[dict] = []

    def __enter__(self) -> RunStore:
        return self

    def append(self, snapshot: dict) -> None:
        """Append one complete snapshot; None becomes an empty CSV cell."""
        if self._finished or self._file.closed:
            raise RuntimeError("Run is already closed")
        expected = set(TELEMETRY_FIELDS) - {"run_id", "step"}
        if set(snapshot) != expected:
            raise ValueError("Telemetry fields do not match schema v1")
        row = {**snapshot, "run_id": self.run_id, "step": self.rows}
        json.dumps(row, allow_nan=False)
        encoded = {
            key: json.dumps(value, ensure_ascii=False, allow_nan=False)
            if isinstance(value, (list, dict)) else value
            for key, value in row.items()
        }
        self._writer.writerow(encoded)
        self._file.flush()
        self.last_row = row
        self.rows += 1

    def trace(self, event: dict) -> None:
        """Atomically persist each decision without changing the schema-v1 CSV."""
        if self._finished:
            raise RuntimeError("Run is already finalized")
        self.decision_trace.append({"trace_index": len(self.decision_trace), **event})
        _write_json(self.path / "decision_trace.json", {
            "run_id": self.run_id, "trace_version": 1, "events": self.decision_trace})

    def finish(self, summary: dict) -> None:
        """Finalize mission status; an experiment cannot be finalized twice."""
        if self._finished:
            raise RuntimeError("Run is already finalized")
        status = summary.get("status")
        if status not in FINAL_STATUSES or not summary.get("termination_reason"):
            raise ValueError("A terminal status and termination_reason are required")
        result = {
            **summary, "schema_version": SCHEMA_VERSION, "run_id": self.run_id,
            "telemetry_rows": self.rows,
        }
        json.dumps(result, allow_nan=False)
        self._file.close()
        _write_json(self.path / "summary.json", result)
        self.metadata.update(
            status=status, termination_reason=summary["termination_reason"],
            finished_at_utc=_utc_now(),
        )
        _write_json(self.path / "metadata.json", self.metadata)
        self._finished = True

    def __exit__(self, exc_type, exc, traceback) -> bool:
        try:
            if not self._finished:
                status = "interrupted" if exc_type and not issubclass(
                    exc_type, Exception
                ) else "error"
                reason = (
                    f"{exc_type.__name__}: {exc}" if exc_type
                    else "Recording ended without an explicit mission result"
                )
                if self.decision_trace:
                    self.trace({"kind":"recording_outcome","status":status,"reason":reason,
                                "partial":True,"telemetry_step":self.rows-1})
                self.finish({
                    "status": status, "termination_reason": reason,
                    "partial": True, "last_telemetry": self.last_row,
                })
        finally:
            self._file.close()
        return False


def read_run(path: Path) -> dict[str, Any]:
    """Read saved artifacts without creating an environment or a UAV.

    CSV scalar values remain strings; empty predictions remain empty strings.
    A still-running recording can be read with summary=None.
    """
    path = Path(path)
    metadata = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
    environment = json.loads(
        (path / "environment.json").read_text(encoding="utf-8")
    )
    if metadata.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported experiment schema")
    if (environment.get("run_id") != metadata["run_id"]
            or environment.get("schema_version") != SCHEMA_VERSION):
        raise ValueError("Environment does not belong to this experiment")
    with (path / "telemetry.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(TELEMETRY_FIELDS):
            raise ValueError("Unexpected telemetry CSV header")
        telemetry = list(reader)
    for index, row in enumerate(telemetry):
        if row["run_id"] != metadata["run_id"] or row["step"] != str(index):
            raise ValueError("Invalid telemetry run_id or step sequence")
    summary_path = path / "summary.json"
    summary = None
    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        if (summary.get("run_id") != metadata["run_id"]
                or summary.get("schema_version") != SCHEMA_VERSION
                or summary.get("telemetry_rows") != len(telemetry)):
            raise ValueError("Summary does not match recorded telemetry")
    elif metadata.get("status") != "running":
        raise ValueError("Finalized experiment is missing its summary")
    return {"metadata": metadata, "environment": environment,
            "telemetry": telemetry, "summary": summary}
