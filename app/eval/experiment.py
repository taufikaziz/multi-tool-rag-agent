"""Experiment tracker (F16).

Abstraksi seragam untuk logging run eksperimen:
- LocalExperimentTracker : default, offline, menulis JSON ke data/experiments/.
- MLflowTracker          : dipakai otomatis bila package `mlflow` tersedia
                           dan MLFLOW_ENABLED=true (graceful jika tidak).
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)


class ExperimentTracker(ABC):
    @abstractmethod
    def log_run(self, run_name: str, params: dict, metrics: dict, artifacts: dict[str, str]) -> str: ...


class LocalExperimentTracker(ExperimentTracker):
    def __init__(self, base_dir: str | None = None) -> None:
        self._base = Path(base_dir or settings.experiment_dir)
        self._base.mkdir(parents=True, exist_ok=True)

    def log_run(self, run_name: str, params: dict, metrics: dict, artifacts: dict | None = None) -> str:
        run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        run_dir = self._base / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "params.json").write_text(json.dumps(params, indent=2, ensure_ascii=False), encoding="utf-8")
        (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
        artifact_dir = run_dir / "artifacts"
        for name, content in (artifacts or {}).items():
            artifact_dir.mkdir(exist_ok=True)
            (artifact_dir / f"{name}.txt").write_text(str(content), encoding="utf-8")
        index = self._base / "runs.jsonl"
        with index.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"run_id": run_id, "run_name": run_name, "time": time.time()}, ensure_ascii=False) + "\n")
        logger.info("experiment run logged: %s (%s)", run_name, run_id)
        return run_id

    def list_runs(self, limit: int = 10) -> list[dict]:
        index = self._base / "runs.jsonl"
        if not index.exists():
            return []
        runs = []
        for line in index.read_text(encoding="utf-8").splitlines():
            if line.strip():
                runs.append(json.loads(line))
        return runs[-limit:][::-1]


def _mlflow_tracker():
    try:
        import mlflow  # type: ignore  # noqa
    except Exception as exc:  # pragma: no cover - depends on env
        logger.warning("mlflow tidak tersedia (%s); fallback ke local tracker", exc)
        return None

    class _MLflowTracker(ExperimentTracker):
        def log_run(self, run_name, params, metrics, artifacts=None):
            from mlflow import start_run, log_params, log_metrics, log_text

            with start_run(run_name=run_name):
                log_params(params)
                log_metrics({k: float(v) for k, v in metrics.items() if v is not None})
                for name, content in (artifacts or {}).items():
                    log_text(str(content), f"{name}.txt")
            return "mlflow-run"

    return _MLflowTracker()


def build_tracker() -> ExperimentTracker:
    if settings.mlflow_enabled:
        tracker = _mlflow_tracker()
        if tracker is not None:
            return tracker()
    return LocalExperimentTracker()