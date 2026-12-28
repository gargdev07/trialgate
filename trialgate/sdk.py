"""Public in-memory integration API. Inputs are JSON objects or text, never paths."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from functools import wraps
from typing import Any, Callable, ParamSpec, TypeVar

from . import calibration as _calibration
from . import core, diagnostics
from . import forecast as _forecast
from . import numeric as _numeric
from . import outcomes
from .rescore import rescore

Document = dict[str, Any] | str
P = ParamSpec("P")
T = TypeVar("T")
MAX_BYTES = 16_000_000


class InputError(ValueError):
    """A contract, trust anchor or evidence file is invalid."""


class GateError(RuntimeError):
    """An audit did not authorize the requested gate."""


def _validated(function: Callable[P, T]) -> Callable[P, T]:
    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return function(*args, **kwargs)
        except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, csv.Error, RecursionError) as error:
            raise InputError(str(error)) from error
    return call


def _text(value: str) -> str:
    core.require(isinstance(value, str) and len(value.encode()) <= MAX_BYTES, "Expected text up to 16 MB")
    return value.removeprefix("\ufeff")


def _document(value: Document) -> str:
    return _text(value if isinstance(value, str) else core.canonical(value))


def _object(value: Document) -> dict[str, Any]:
    obj = core.parse(_document(value))
    core.require(type(obj) is dict, "Expected a JSON object")
    return obj


@_validated
def fingerprint(document: Document) -> str:
    """Canonical JSON digest. For a target-bound protocol use paired_pin instead."""
    return core.digest(_object(document))


@_validated
def paired_pin(policy: Document, targets: str | None = None) -> str:
    return core.lock(_object(policy), None if targets is None else _text(targets))["sha256"]


@dataclass(frozen=True)
class Result:
    """An immutable snapshot. Only PASS meets a pinned check's declared scope."""
    kind: str
    status: str
    gate: str
    sha256: str
    _snapshot: str = field(repr=False)

    def __bool__(self) -> bool:
        raise TypeError("Use result.gate or result.require_pass()")

    @property
    def report(self) -> dict[str, Any]:
        """A fresh copy of the full native report, potentially sensitive."""
        return core.parse(self._snapshot)

    def require_pass(self) -> None:
        if self.gate != "PASS":
            raise GateError(f"{self.kind} {self.status} ({self.gate})")

    def summary(self) -> dict[str, str]:
        return dict(kind=self.kind, status=self.status, gate=self.gate, sha256=self.sha256)


def _result(kind: str, report: dict[str, Any], pinned: bool = True) -> Result:
    if kind in ("paired", "replay", "stream"):
        status = report["decision"]["status"]
        if report["mode"] in ("explore", "amend"):
            gate = "ADVISORY"
        elif status == "FAILED":
            gate = "FAIL"
        else:
            gate = "PASS" if pinned and report["decision"]["eligible"] else "UNKNOWN"
    else:
        status = report["status"]
        if kind == "inspect":
            gate = "ADVISORY"
        elif status in ("FAILED", "REFUTED", "ERRORS"):
            gate = "FAIL"
        elif pinned and status in ("MET", "MATCH", "CONFIRMED") and report.get("eligible", True):
            gate = "PASS"
        else:
            gate = "UNKNOWN"
    return Result(kind, status, gate, report["sha256"], _text(core.canonical(report)))


@_validated
def paired(policy: Document, scores: str | None = None, *, targets: str | None = None,
           predictions: str | None = None, manifest: Document | None = None,
           expect_policy: str | None = None) -> Result:
    """Verify an exported score file or reconstruct it against an independent inventory."""
    core.require((targets is None) == (predictions is None), "Supply targets and predictions together")
    targets = _text(targets) if targets is not None else None
    locked = core.lock(_object(policy), targets)
    core.require(expect_policy is None or expect_policy == locked["sha256"], "Policy digest mismatch")
    observations = None
    if targets is not None and predictions is not None:
        observations = dict(targets=targets, predictions=_text(predictions))
        if scores is None:
            scores = rescore(locked, observations["predictions"], targets)
    if scores is None:
        raise InputError("Supply scores or target-bound predictions")
    evidence = _object(manifest) if manifest is not None else None
    report = core.assess(locked, _text(scores), manifest=evidence, observations=observations)
    return _result("paired", report, expect_policy is not None)


@_validated
def replay(bundle: Document, *, expect_bundle: str | None = None) -> Result:
    return _result("replay", core.replay(_object(bundle), expect_bundle), expect_bundle is not None)


@_validated
def inspect(policy: Document, inventory: str, predictions: str, *, expect_policy: str | None = None,
            **options: Any) -> Result:
    """Additional keyword arguments follow diagnostics.inspect_splits."""
    text = _document(policy)
    core.require(expect_policy is None or expect_policy == fingerprint(text), "Policy digest mismatch")
    report = diagnostics.inspect_splits(_text(inventory), _text(predictions), text, **options)
    return _result("inspect", report)


@_validated
def numeric(policy: Document, reference: Document, candidate: Document, *,
            expect_policy: str | None = None) -> Result:
    report = _numeric.assess(_document(policy), _document(reference), _document(candidate),
                             expect_policy=expect_policy)
    return _result("numeric", report, expect_policy is not None)


@_validated
def forecast(policy: Document, actuals: Document, predictions: Document, *,
             expect_policy: str | None = None, receipt: Document | None = None,
             expect_receipt: str | None = None) -> Result:
    report = _forecast.assess(_document(policy), _document(actuals), _document(predictions),
                              expect_policy=expect_policy, expect_receipt=expect_receipt,
                              receipt=None if receipt is None else _document(receipt))
    return _result("forecast", report, expect_policy is not None)


@_validated
def outcome(policy: Document, executions: Document, checks: Document, *,
            expect_policy: str | None = None, expect_checks: str | None = None,
            as_of: str | None = None) -> Result:
    report = outcomes.assess(_document(policy), _document(executions), _document(checks),
                             expect_policy=expect_policy, expect_checks=expect_checks, as_of=as_of)
    return _result("outcome", report)


@_validated
def calibrate(suite: Document, runs: Document, *, expect_suite: str, expect_runs: str) -> Result:
    return _result("calibrate", _calibration.assess(_document(suite), _document(runs),
                                                   expect_suite=expect_suite, expect_runs=expect_runs))
