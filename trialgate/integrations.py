"""Opt-in bridges for caller-owned estimators and experiment trackers."""
from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Protocol

from .core import ident, require
from .rescore import signed
from .sdk import GateError, InputError, Result, _text, _validated


class Regressor(Protocol):
    def predict(self, X: Any) -> Iterable[Any]: ...


class Tracker(Protocol):
    def set_tag(self, run_id: str, key: str, value: str) -> Any: ...


class ReadableTracker(Tracker, Protocol):
    def get_run(self, run_id: str) -> Any: ...


def _decimal(value: Any) -> str:
    try:
        decimal = Decimal(str(value))
    except InvalidOperation as error:
        raise InputError("Expected one scalar prediction per sample") from error
    exponent = decimal.as_tuple().exponent
    require(isinstance(exponent, int) and decimal.adjusted() < 20 and exponent >= -20,
            "Nonfinite or out-of-range prediction")
    text = format(decimal, "f")
    signed(text)
    return text


@_validated
def sklearn_predictions(targets: str, keys: Iterable[tuple[str, str, str]], features: Any,
                        baseline: Regressor, candidate: Regressor) -> str:
    """Call two fitted regressors and join their predictions to an independent answer key."""
    reader = csv.reader(io.StringIO(_text(targets), newline=""), strict=True)
    require(next(reader, None) == ["task", "unit", "sample", "target"], "Expected target CSV")
    answers = {}
    for row in reader:
        require(len(row) == 4 and all(ident(v) for v in row[:3]), "Malformed target row")
        key = tuple(row[:3])
        require(key not in answers, "Duplicate target ID")
        signed(row[3])
        answers[key] = row[3]
    order = list(keys)
    require(answers and len(order) == len(answers) and set(order) == answers.keys(),
            "Feature keys must cover the target inventory exactly once")
    left, right = baseline.predict(features), candidate.predict(features)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["task", "unit", "sample", "target", "baseline", "candidate"])
    for key, a, b in zip(order, left, right, strict=True):
        writer.writerow([*key, answers[key], _decimal(a), _decimal(b)])
    return _text(stream.getvalue())


def tracker_tags(result: Result) -> dict[str, str]:
    """Portable string metadata without raw predictions, claims or observations."""
    return {f"trialgate.{result.kind}.{k}": v for k, v in result.summary().items()}


def log_mlflow(result: Result, *, client: Tracker, run_id: str) -> None:
    """Write summary tags only. The caller owns the tracking URI and run lifecycle."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("Supply a run ID")
    for key, value in tracker_tags(result).items():
        client.set_tag(run_id, key, value)


def log_mlflow_verified(result: Result, *, client: ReadableTracker, run_id: str) -> None:
    """Require an empty or identical audit namespace and verify persisted tags.

    Assign a distinct run to each writer. Readback cannot provide transactional
    isolation between clients racing on a shared run.
    """
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("Supply a run ID")
    expected = tracker_tags(result)

    def read() -> dict[str, str]:
        run = client.get_run(run_id)
        if run.info.run_id != run_id:
            raise GateError("Tracking run mismatch")
        return {k: v for k, v in run.data.tags.items() if k.startswith("trialgate.")}

    existing = read()
    if existing == expected:
        return
    if existing:
        raise GateError("Run already contains conflicting or incomplete audit tags")
    log_mlflow(result, client=client, run_id=run_id)
    if read() != expected:
        raise GateError("Tracking readback mismatch")
