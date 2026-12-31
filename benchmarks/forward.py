"""One-step offline research harness. No external model or dataset is included."""
from hashlib import sha256
from math import fsum, isfinite, sqrt, tanh
from random import Random
from struct import Struct

from trialgate.core import digest, require


class EchoState:
    """Sparse ESN with signed cyclic recurrence and a fixed contraction factor."""

    def __init__(self, seed, width=128, radius=0.9, scale=0.5):
        require(type(width) is int and width > 0 and 0 < radius < 1 and scale > 0,
                "Invalid reservoir settings")
        rng = Random(seed)
        self.inputs = [rng.uniform(-scale, scale) for _ in range(width)]
        self.edges = [rng.choice((-radius, radius)) for _ in range(width)]
        self.state = [0.0]*width

    def __call__(self, value):
        prev = self.state
        self.state = [tanh(w*value + self.edges[i]*prev[i-1]) for i, w in enumerate(self.inputs)]
        return tuple(self.state)


class SparseESN:
    """Random fixed fan-in, signed weights and bounded recurrent row norm."""

    def __init__(self, seed, width=128, fan_in=8, gain=0.9, scale=0.5, leak=1.0):
        require(type(width) is int and type(fan_in) is int and 1 <= fan_in <= width
                and 0 < gain < 1 and 0 < leak <= 1 and isfinite(scale) and scale > 0,
                "Invalid sparse ESN settings")
        rng = Random(seed)
        self.leak = leak
        self.inputs = [rng.uniform(-scale, scale) for _ in range(width)]
        self.edges = [[(i, rng.choice((-gain, gain))/fan_in)
                       for i in rng.sample(range(width), fan_in)] for _ in range(width)]
        self.state = [0.0]*width

    def __call__(self, value):
        prior = self.state
        self.state = [(1-self.leak)*old + self.leak*tanh(w*value + fsum(
            a*prior[i] for i, a in row)) for old, w, row in zip(prior, self.inputs, self.edges)]
        return tuple(self.state)


def _ridge(history, order, penalty):
    """Solve lag regression with a free intercept on the development prefix."""
    design = [[1.0, *history[i-order:i], history[i]] for i in range(order, len(history))]
    matrix = [[fsum(row[i]*row[j] for row in design) + (penalty if i == j and i else 0)
               for j in range(order+2)] for i in range(order+1)]
    for i in range(order+1):
        pivot = max(range(i, order+1), key=lambda j: abs(matrix[j][i]))
        matrix[i], matrix[pivot] = matrix[pivot], matrix[i]
        require(abs(matrix[i][i]) > 1e-12, "Singular regression")
        matrix[i] = [v/matrix[i][i] for v in matrix[i]]
        for j in range(order+1):
            if j != i:
                matrix[j] = [a-matrix[j][i]*b for a, b in zip(matrix[j], matrix[i])]
    return [row[-1] for row in matrix]


def _checkpoint_encoder(width, encoding):
    """Return a study-local encoder. Legacy JSON remains byte-for-byte compatible."""
    if encoding == "json-v1":
        return lambda features, readouts: digest(dict(features=features, readouts=readouts))
    require(encoding == "binary64-v1", "Unknown checkpoint encoding")
    prefix = b"trialgate/forward/binary64-v1\0" + width.to_bytes(4, "big")
    pack = Struct(f">{4*width+2}d").pack

    def encode(features, readouts):
        # Both reservoir states precede both readouts. Each readout includes its bias.
        require(all(map(isfinite, readouts["candidate"])) and all(map(isfinite, readouts["esn"])),
                "Nonfinite readout")
        state = pack(*features["candidate"], *features["esn"],
                     *readouts["candidate"], *readouts["esn"])
        return sha256(prefix + state).hexdigest()
    return encode


def run(series, *, start, season, candidate_factory, seed, mode, width=128, washout=24,
        reference_factory=None, capture=False, encoding="json-v1"):
    """Freeze preprocessing on a prefix, predict all arms, then update both readouts."""
    require(mode in ("cold", "persistent") and type(start) is int and type(season) is int
            and type(washout) is int and washout >= 0 and season >= 1 and
            max(8, season) <= start and start+washout < len(series), "Invalid forward split")
    require(all(type(v) in (int, float) and isfinite(v) for v in series), "Invalid target")
    require(type(width) is int and width > 0, "Invalid reservoir width")
    require(capture or encoding == "json-v1", "Binary encoding needs capture")
    checkpoint = _checkpoint_encoder(width, encoding) if capture else None
    prefix = series[:start]
    center = fsum(prefix)/start
    sd = sqrt(fsum((v-center)**2 for v in prefix)/start)
    require(sd > 0, "Constant development prefix")
    history = [(v-center)/sd for v in prefix]
    order = min(24, start//2)
    regressions = {"ar1": _ridge(history, 1, 0), "ridge": _ridge(history, order, 1.0)}
    reference = EchoState(seed, width) if reference_factory is None else reference_factory(seed)
    models = {"candidate": candidate_factory(seed), "esn": reference}
    require(models["candidate"] is not reference, "Cannot share a stateful reservoir")
    weights = {name: [0.0]*(width+1) for name in models}
    output = {k: [] for k in [*models, *regressions, "lag", "seasonal"]}
    before = None
    checkpoints = []
    last_features = {name: [0.0]*width for name in models}
    for i in range(1 if mode == "persistent" else start, len(series)):
        if capture and i >= start:
            checkpoints.append(checkpoint(last_features, weights))
        if i == start:
            before = digest(weights)
        current = (series[i-1]-center)/sd
        states, estimates = {}, {}
        for name, model in models.items():
            state = [*model(current), 1.0]
            require(len(state) == width+1 and all(map(isfinite, state)), "Invalid state")
            if capture and i >= start-1:
                if encoding == "binary64-v1":
                    require(set(map(type, state)) == {float}, "Binary capture requires float states")
                last_features[name] = state[:-1]
            states[name] = state
            estimates[name] = fsum(v*w for v, w in zip(state, weights[name]))
        if i >= start+washout:
            output["lag"].append(series[i-1])
            output["seasonal"].append(series[i-season])
            for name, coeff in regressions.items():
                values = [(v-center)/sd for v in series[i-len(coeff)+1:i]]
                output[name].append(center+sd*(coeff[0]+fsum(x*w for x, w in zip(values, coeff[1:]))))
            for name, value in estimates.items():
                output[name].append(center+sd*value)
        target = (series[i]-center)/sd
        for name, state in states.items():
            delta = 0.5*(target-estimates[name])/(1+fsum(v*v for v in state))
            weights[name] = [w+delta*v for w, v in zip(weights[name], state)]
    result = dict(first=start+washout, predictions=output, initial_readout_sha256=before,
                  final_readout_sha256=digest(weights), prefix_sha256=digest(prefix))
    if capture:
        checkpoints.append(checkpoint(last_features, weights))
        if encoding != "json-v1":
            result["checkpoint_encoding"] = encoding
        result.update(boundary_sha256=checkpoints[0], scoring_states=checkpoints[washout:])
    return result
