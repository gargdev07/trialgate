"""Optional training recipes and fixed inputs for inference comparisons."""
from pathlib import Path
from urllib.request import urlopen

import numpy as np

from .validate import load, partition, sha

CORPUS = "86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed"
URL = "https://raw.githubusercontent.com/karpathy/char-rnn/master/data/tinyshakespeare/input.txt"



def digits(folder, download=False):
    rows = load(folder / "validation", "digits.csv.gz", download)
    split = partition(rows, 60)
    x = np.asarray([row for row, _ in rows], dtype=np.float32)/16
    y = np.asarray([int(label) for _, label in rows])
    train = np.array(split) == "train"
    return x[train], y[train], x[~train], y[~train]


def corpus(folder, download=False):
    path = folder/"numeric"/"input.txt"
    if download and not path.exists():
        with urlopen(URL, timeout=30) as response:
            raw = response.read(2_000_000)
        if sha(raw) != CORPUS:
            raise ValueError("Corpus download drift")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    raw = path.read_bytes()
    if sha(raw) != CORPUS:
        raise ValueError("Corpus checksum mismatch")
    text = raw.decode("utf8")
    vocab = "".join(sorted(set(text)))
    ids = {c: i for i, c in enumerate(vocab)}
    tokens = np.array([ids[c] for c in text], dtype=np.int64)
    cut = 9*len(tokens)//10
    return vocab, tokens[:cut], tokens[cut:]


def softmax(x):
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


def language_model(text, size):
    """Single-head autoregressive decoder trained end-to-end with Adam."""
    rng = np.random.default_rng(600)
    shapes = {"embedding": (size, 16), "query": (16, 16), "key": (16, 16),
              "value": (16, 16), "head": (16, size)}
    weights = {k: rng.normal(0, .25, shape) for k, shape in shapes.items()}
    first = {k: 0 for k in weights}
    second = first.copy()
    mask = np.tri(12, dtype=bool)
    for step in range(1, 401):
        starts = rng.integers(len(text)-12, size=(32, 1))
        batch = text[starts + np.arange(13)]
        ids = batch[:, :-1]
        h = weights["embedding"][ids]
        q, k, v = [h @ weights[name] for name in ("query", "key", "value")]
        a = softmax(np.where(mask, q @ k.transpose(0, 2, 1)/4, -np.inf))
        residual = h + a @ v
        dlogits = softmax(residual @ weights["head"])
        dlogits.reshape(-1, size)[np.arange(ids.size), batch[:, 1:].ravel()] -= 1
        dlogits /= ids.size
        dr = dlogits @ weights["head"].T
        da = dr @ v.transpose(0, 2, 1)
        ds = a*(da-(a*da).sum(axis=-1, keepdims=True))/4
        grad = {"head": residual.reshape(-1, 16).T @ dlogits.reshape(-1, size)}
        dh = dr.copy()
        for name, d in (("query", ds @ k), ("key", ds.transpose(0, 2, 1) @ q),
                        ("value", a.transpose(0, 2, 1) @ dr)):
            grad[name] = h.reshape(-1, 16).T @ d.reshape(-1, 16)
            dh += d @ weights[name].T
        grad["embedding"] = np.zeros_like(weights["embedding"])
        np.add.at(grad["embedding"], ids, dh)
        for name, g in grad.items():
            first[name] = .9*first[name]+.1*g
            second[name] = .999*second[name]+.001*g*g
            weights[name] -= .01*(first[name]/(1-.9**step))/(np.sqrt(second[name]/(1-.999**step))+1e-8)
    return weights


def train(folder, destination, download=False):
    from sklearn.neural_network import MLPClassifier

    x, y, _, _ = digits(folder, download)
    model = MLPClassifier(hidden_layer_sizes=(24,), random_state=600, batch_size=64,
                          max_iter=60, tol=0).fit(x, y)
    weights = dict(w1=model.coefs_[0], b1=model.intercepts_[0],
                   w2=model.coefs_[1], b2=model.intercepts_[1])
    vocab, text, _ = corpus(folder, download)
    weights.update(language_model(text, len(vocab)))
    with destination.open("xb") as stream:
        np.savez(stream, **{k: v.astype("<f4") for k, v in weights.items()})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    train(Path("runs"), args.output, args.download)
