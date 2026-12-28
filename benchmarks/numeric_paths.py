"""Fixed model observations, scalar decimal oracle and independent NumPy path."""
from decimal import Decimal, localcontext

import numpy as np

from trialgate.attention import causal_mask, masked_attention
from .numeric_models import corpus, digits, softmax
from .validate import sha

WEIGHTS_SHA = "516a63d6518f0b6b660416618d0d196c18dbd9e286556df6e8eb8ab1c95f9ece"
CASES = ((0, None), (4, None), (0, 4), (4, 4))


def fixtures(folder, download=False):
    path = folder/"numeric"/"weights.npz"
    if sha(path.read_bytes()) != WEIGHTS_SHA:
        raise ValueError("Unexpected frozen model bytes")
    with np.load(path, allow_pickle=False) as f:
        weights = {name: f[name] for name in f.files}
    _, _, x, y = digits(folder, download)
    yield "digits", {k: weights[k] for k in ("w1", "b1", "w2", "b2")}, {"x": x[:32]}, y[:32], "pixels/16"
    vocab, _, suffix = corpus(folder, download)
    ids, allow, targets = [], [], []
    for i, (pad, window) in enumerate(CASES):
        start = i*100
        seq = suffix[start:start+13-pad].tolist()
        ids.append([0]*pad + seq[:-1])
        targets.append([-1]*pad + seq[1:])
        allow.append(causal_mask(12, left_pad=pad, window=window))
    inputs = dict(ids=np.array(ids, dtype="<i8"), allow=np.array(allow, dtype=bool))
    yield "decoder", {k: weights[k] for k in ("embedding", "query", "key", "value", "head")}, inputs, np.array(targets), vocab


def decimals(array):
    return [[Decimal(float(x)) for x in row] for row in array]


def linear(rows, matrix, bias=None):
    columns = list(zip(*decimals(matrix)))
    offsets = [Decimal(float(x)) for x in bias] if bias is not None else [0]*len(columns)
    return [[sum((a*b for a, b in zip(row, col)), off) for col, off in zip(columns, offsets)]
            for row in rows]


def probabilities(logits):
    out = []
    for row in logits:
        peak = max(row)
        exp = [(x-peak).exp() for x in row]
        total = sum(exp)
        out.append([x/total for x in exp])
    return out


def decimal_path(model, w, inputs):
    with localcontext() as ctx:
        ctx.prec = 60
        if model == "digits":
            hidden = linear(decimals(inputs["x"]), w["w1"], w["b1"])
            relu = [[max(Decimal(0), x) for x in row] for row in hidden]
            logits = linear(relu, w["w2"], w["b2"])
            out = dict(hidden=hidden, relu=relu, logits=logits, probabilities=probabilities(logits))
        else:
            out = {"tokens": inputs["ids"]}
            for ids, allow in zip(inputs["ids"], inputs["allow"]):
                h = decimals(w["embedding"][ids])
                parts = {k: linear(h, w[k]) for k in ("query", "key", "value")}
                parts.update(masked_attention(parts["query"], parts["key"], parts["value"], allow.tolist()))
                residual = [[a+b for a, b in zip(row, context)]
                            for row, context in zip(h, parts["context"])]
                parts["logits"] = linear(residual, w["head"])
                parts["probabilities"] = probabilities(parts["logits"])
                for name, values in parts.items():
                    out.setdefault(name, []).append(values)
        out = {name: np.asarray(v) for name, v in out.items()}
        out["choices"] = out["logits"].argmax(axis=-1).astype("int64")
        return out


def numpy_path(model, weights, inputs):
    w = {k: v.astype("float64") for k, v in weights.items()}
    if model == "digits":
        z = inputs["x"].astype("float64") @ w["w1"] + w["b1"]
        relu = np.maximum(z, 0)
        out = dict(hidden=z, relu=relu, logits=relu @ w["w2"] + w["b2"])
    else:
        x = w["embedding"][inputs["ids"]]
        q, k, v = (x @ w[name] for name in ("query", "key", "value"))
        allow = inputs["allow"]
        scores = np.where(allow, np.einsum("bid,bjd->bij", q, k)/4, -np.inf)
        attention = np.zeros_like(scores)
        active = allow.any(axis=2)
        attention[active] = softmax(scores[active])
        ctx = attention @ v
        out = dict(tokens=inputs["ids"], query=q, key=k, value=v, scores=scores,
                   attention=attention, context=ctx, logits=(x+ctx) @ w["head"])
    out["probabilities"] = softmax(out["logits"])
    out["choices"] = out["logits"].argmax(axis=-1)
    return out


def graph(model, weights, inputs, oracle):
    import onnx
    from onnx import helper as h, numpy_helper as nh, TensorProto as T

    def info(name, values):
        dtype = T.BOOL if values.dtype == bool else T.INT64 if values.dtype == np.int64 else T.FLOAT
        return h.make_tensor_value_info(name, dtype, list(values.shape))

    initial = [nh.from_array(v, k) for k, v in weights.items()]
    nodes = []

    def op(kind, name, *args, **attrs):
        nodes.append(h.make_node(kind, list(args), [name], name=name, **attrs))

    if model == "digits":
        op("Gemm", "hidden", "x", "w1", "b1")
        op("Relu", "relu", "hidden")
        op("Gemm", "logits", "relu", "w2", "b2")
    else:
        # Initializer names must be distinct from observed tensor names.
        for item in initial:
            item.name = "w_"+item.name
        for name, val in (("scale", .25), ("neg", -np.inf), ("zero", 0.)):
            initial.append(nh.from_array(np.array(val, dtype=np.float32), name))
        initial.append(nh.from_array(inputs["allow"].any(-1, keepdims=True), "active"))
        op("Identity", "tokens", "ids")
        op("Gather", "h", "w_embedding", "tokens")
        for name in ("query", "key", "value"):
            op("MatMul", name, "h", "w_"+name)
        op("Transpose", "kt", "key", perm=[0, 2, 1])
        op("MatMul", "dot", "query", "kt")
        op("Mul", "scaled", "dot", "scale")
        op("Where", "scores", "allow", "scaled", "neg")
        op("Where", "safe", "active", "scores", "zero")
        op("Softmax", "weights", "safe", axis=-1)
        op("Where", "attention", "allow", "weights", "zero")
        op("MatMul", "context", "attention", "value")
        op("Add", "residual", "h", "context")
        op("MatMul", "logits", "residual", "w_head")
    op("Softmax", "probabilities", "logits", axis=-1)
    op("ArgMax", "choices", "logits", axis=-1, keepdims=0)
    g = h.make_graph(nodes, model, [info(k, v) for k, v in inputs.items()],
                     [info(k, v) for k, v in oracle.items()], initial)
    m = h.make_model(g, ir_version=9, opset_imports=[h.make_opsetid("", 17)])
    onnx.checker.check_model(m)
    return m.SerializeToString()
