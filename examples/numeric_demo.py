"""A masked prefix can hide readable keys from a faulty tiled implementation."""
import math
from pathlib import Path
import sys

from trialgate.attention import causal_mask, masked_attention
from trialgate.core import canonical, digest


def tiled(q, keys, values, mask, early_exit):
    # Deliberately reproduce a wrong early exit when the first tile is empty.
    visible = []
    for start in range(0, len(keys), 2):
        tile = [i for i in range(start, min(start+2, len(keys))) if mask[i]]
        if early_exit and not tile:
            break
        visible.extend(tile)
    if not visible:
        return [0., 0.]
    logits = [sum(x*y for x, y in zip(q, keys[i]))/math.sqrt(len(q)) for i in visible]
    weights = [math.exp(v-max(logits)) for v in logits]
    return [sum(w*values[i][j] for i, w in zip(visible, weights))/sum(weights) for j in range(2)]


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    q = [[1, 0], [0, 1], [1, 1], [2, 1], [1, 2], [1, 0]]
    k = list(reversed(q))
    v = [[0, 0], [0, 0], [1, 2], [1, 3], [2, 4], [2, 5]]
    allow = causal_mask(len(q), left_pad=2, window=3)
    artifacts = dict(weights=digest({"residual": [8, 0]}), tokenizer=digest("precomputed-qkv"),
                     inputs=digest([q, k, v, allow]))
    reference = dict(engine="dense", version="1", hardware="scalar", device="cpu",
                     driver="native", precision="decimal60")
    candidate = dict(reference, engine="tiled", precision="float64")
    policy = dict(schema="numeric/v1", artifacts=artifacts, reference=reference, candidate=candidate,
                  profiles=[dict(op="context", hardware="scalar", dtype="float64",
                                 atol="1e-12", rtol="1e-12")],
                  checks=[dict(name="head0", op="context", shape=[6, 2], token_axis=0,
                               mask="".join("11" if any(row) else "00" for row in allow),
                               reference_dtype="decimal", dtype="float64"),
                          dict(name="choice", op="argmax", shape=[6], token_axis=0,
                               reference_dtype="int64", dtype="int64")])

    def write(name, value):
        (folder/(name+".json")).write_text(canonical(value), encoding="utf8", newline="\n")

    write("policy", policy)
    for name in ("reference", "correct", "faulty"):
        if name == "reference":
            context = masked_attention(q, k, v, allow)["context"]
            runtime, dtype = reference, "decimal"
        else:
            context = [tiled(row, k, v, mask, name == "faulty") for row, mask in zip(q, allow)]
            runtime, dtype = candidate, "float64"
        choices = [int(y > 8+x) for x, y in context]
        tensors = [dict(name="head0", op="context", shape=[6, 2], dtype=dtype,
                        values=[str(x) for row in context for x in row]),
                   dict(name="choice", op="argmax", shape=[6], dtype="int64", values=choices)]
        write(name, dict(schema="trace/v1", runtime=runtime, artifacts=artifacts, tensors=tensors))
    return digest(policy)


if __name__ == "__main__":
    print("Demo policy", generate(Path(sys.argv[1])))
