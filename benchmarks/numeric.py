"""Measured numerical comparisons. Optional ONNX dependencies, offline by default."""
import argparse
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
import onnxruntime as ort

from trialgate.core import canonical, digest
from trialgate.numeric import assess
from .numeric_paths import fixtures, decimal_path, numpy_path, graph
from .validate import sha

RESULTS = Path(__file__).with_name("numeric-v1.json")
OPS = dict(hidden="affine", relu="relu", logits="logits", choices="argmax", tokens="tokens",
           probabilities="softmax", query="projection", key="projection", value="projection",
           scores="scores", attention="attention", context="context")


def array_hash(arrays):
    return digest({k: [str(v.dtype), list(v.shape), sha(v.tobytes())] for k, v in arrays.items()})


def protocol(model, artifacts, oracle, inputs, runtime):
    specs, profiles = [], {}
    for name, values in oracle.items():
        op = OPS[name]
        integer = name in ("tokens", "choices")
        spec = dict(name=name, op=op, shape=list(values.shape),
                    dtype="int64" if integer else "float32",
                    reference_dtype="int64" if integer else "decimal")
        if model == "decoder":
            spec["token_axis"] = 1
            if op in ("scores", "attention", "context"):
                mask = inputs["allow"]
                if op == "context":
                    mask = np.broadcast_to(mask.any(-1, keepdims=True), values.shape)
                spec["mask"] = "".join("1" if ok else "0" for ok in mask.flat)
        specs.append(spec)
        if not integer:
            profiles[op] = dict(op=op, hardware=runtime["hardware"], dtype="float32",
                                atol="0.000003" if op in ("attention", "softmax") else "0.00002",
                                rtol="0.00002")
    reference = dict(engine="python-decimal", version="v1", hardware="scalar",
                     driver="native", device="cpu", precision="decimal60")
    return dict(schema="numeric/v1", artifacts=artifacts, reference=reference, candidate=runtime,
                profiles=list(profiles.values()), checks=specs)


def encode(policy, outputs, side):
    tensors = []
    for check in policy["checks"]:
        x = outputs[check["name"]]
        dtype = check["dtype" if side == "candidate" else "reference_dtype"]
        if dtype == "int64":
            if x.dtype != np.int64:
                raise ValueError("Unexpected integer type")
            values = x.ravel().tolist()
        elif side == "reference":
            values = [str(v) for v in x.flat]
        else:
            if x.dtype != np.float32:
                raise ValueError("Unexpected floating type")
            values = [str(float(v)) if np.isfinite(v) else
                      ("NaN" if np.isnan(v) else "-Infinity" if v < 0 else "Infinity") for v in x.flat]
        tensors.append(dict(name=check["name"], op=check["op"], dtype=dtype,
                            shape=list(x.shape), values=values))
    return dict(schema="trace/v1", runtime=policy[side], artifacts=policy["artifacts"], tensors=tensors)


def run_graph(binary, inputs, provider):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.enable_mem_pattern = False
    options.enable_profiling = True
    with TemporaryDirectory() as directory:
        options.profile_file_prefix = str(Path(directory)/"nodes")
        session = ort.InferenceSession(binary, options, providers=[provider])
        session.disable_fallback()
        try:
            if provider not in session.get_providers():
                raise RuntimeError("Requested execution provider unavailable")
            names = [v.name for v in session.get_outputs()]
            results = [dict(zip(names, session.run(None, inputs))) for _ in range(2)]
        finally:
            path = Path(session.end_profiling())
        events = json.loads(path.read_text(encoding="utf8"))
        providers = Counter(e["args"]["provider"] for e in events
                            if e["cat"] == "Node" and e.get("args", {}).get("provider"))
        if not providers[provider]:
            raise RuntimeError("No profiled nodes on requested execution provider")
    return results, dict(providers)


def controls(policy, reference):
    # Build clean rounded candidate observations independently of the engine.
    arrays = {}
    for row in reference["tensors"]:
        dtype = "int64" if row["dtype"] == "int64" else "float32"
        arrays[row["name"]] = np.array(row["values"], dtype=dtype).reshape(row["shape"])
    baseline = encode(policy, arrays, "candidate")
    results = {}

    def observe(key, expected, candidate, p=policy):
        report = assess(canonical(p), canonical(reference), canonical(candidate))
        first = report["first_mismatch"]
        results[key] = [report["status"], first["name"] if first else None,
                        first["index"] if first else None]
        if results[key] != expected:
            raise ValueError(f"Control {key} drifted: {results[key]}")

    observe("rounded", ["MATCH", None, None], baseline)
    for label, key, change in (("integer", "choices", lambda x: x+1),
                               ("nonfinite", "logits", lambda x: "NaN"),
                               ("local", "logits", lambda x: str(float(x)+.01))):
        c = deepcopy(baseline)
        row = next(t for t in c["tensors"] if t["name"] == key)
        row["values"][0] = change(row["values"][0])
        observe(label, ["FAILED", key, [0]*len(row["shape"])], c)
    c = deepcopy(baseline)
    c["tensors"].pop()
    observe("incomplete", ["UNKNOWN", None, None], c)
    p = deepcopy(policy)
    p["profiles"].pop()
    observe("missing_profile", ["UNKNOWN", None, None], baseline, p)
    c = deepcopy(baseline)
    c["artifacts"] = dict(c["artifacts"], weights="0"*64)
    observe("wrong_weights", ["UNKNOWN", None, None], c)
    if "context" in arrays:
        c = deepcopy(baseline)
        row = next(t for t in c["tensors"] if t["name"] == "context")
        start = (12+4)*16
        row["values"][start:start+16] = ["0"]*16
        observe("early_mask", ["FAILED", "context", [1, 4, 0]], c)
    else:
        c = deepcopy(baseline)
        c["tensors"][0]["values"][0] = "100"
        observe("hidden", ["FAILED", "hidden", [0, 0]], c)
    return results


def study(folder, download, save, cpu, gpu, driver):
    results = {}
    for model, w, inputs, y, tokenizer in fixtures(folder, download):
        print("Checking", model, file=sys.stderr)
        oracle = decimal_path(model, w, inputs)
        other = numpy_path(model, w, inputs)
        for name, x in oracle.items():
            if name in ("tokens", "choices"):
                np.testing.assert_array_equal(x, other[name])
            else:
                np.testing.assert_allclose(x.astype(float), other[name], atol=1e-12, rtol=1e-12,
                                           equal_nan=False)
        binary = graph(model, w, inputs, oracle)
        artifacts = dict(inputs=array_hash(inputs), weights=array_hash(w),
                         tokenizer=sha(tokenizer.encode()))
        result = results[model] = dict(artifacts=artifacts, graph=sha(binary),
                                      observed_targets=int((y >= 0).sum()),
                                      correct=int((oracle["choices"] == y).sum()))
        for provider, hardware in (("CPUExecutionProvider", cpu), ("DmlExecutionProvider", gpu)):
            if hardware is None:
                continue
            device = "cpu" if provider == "CPUExecutionProvider" else "dml0"
            runtime = dict(engine="onnxruntime", version=ort.__version__, device=device,
                           hardware=hardware, driver="native" if device == "cpu" else driver,
                           precision="float32")
            policy = protocol(model, artifacts, oracle, inputs, runtime)
            pin = digest(policy)
            ref = encode(policy, oracle, "reference")
            directory = save/model/device if save else None
            if directory:
                directory.mkdir(parents=True, exist_ok=False)
                (directory/"policy.json").write_text(canonical(policy))
                (directory/"reference.json").write_text(canonical(ref))
            runs, providers = run_graph(binary, inputs, provider)
            traces = [encode(policy, outputs, "candidate") for outputs in runs]
            if traces[0] != traces[1]:
                raise RuntimeError("Repeated inference mismatch")
            report = assess(canonical(policy), canonical(ref), canonical(traces[0]), expect_policy=pin)
            if directory:
                (directory/"candidate.json").write_text(canonical(traces[0]))
                (directory/"report.json").write_text(canonical(report))
            result[device] = dict(runtime=runtime, providers=providers, policy=pin,
                                  report=report["sha256"], status=report["status"],
                                  compared=report["compared"], mismatches=report["mismatches"],
                                  first=report["first_mismatch"],
                                  correct=int((runs[0]["choices"] == y).sum()),
                                  max_absolute={r["name"]: float(Fraction(r["max_absolute"]))
                                                for r in report["checks"]})
            if device == "cpu":
                result["controls"] = controls(policy, ref)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("runs"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--save", type=Path, help="Fresh directory for full traces")
    parser.add_argument("--cpu", required=True, help="Declared CPU hardware identifier")
    parser.add_argument("--dml", help="Declared DirectML adapter 0 identifier")
    parser.add_argument("--driver", help="Graphics driver version")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.dml and not args.driver:
        parser.error("--dml requires --driver")
    if args.save:
        args.save.mkdir(parents=True, exist_ok=False)
    results = study(args.data, args.download, args.save, args.cpu, args.dml, args.driver)
    if args.check:
        expected = json.loads(RESULTS.read_text())
        if not args.dml:
            for entry in expected.values():
                del entry["dml0"]
        if results != expected:
            raise SystemExit("Numerical study drift. Check environment and per-operation differences.")
        print("Matched numerical study")
    else:
        print(json.dumps(results, sort_keys=True, indent=2))
