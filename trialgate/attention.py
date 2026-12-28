"""Small dense scaled-dot-product reference. True means the key is readable."""
from decimal import Decimal, localcontext

from .core import require


def causal_mask(length, *, left_pad=0, window=None):
    require(type(length) is int and 1 <= length <= 512 and type(left_pad) is int
            and 0 <= left_pad <= length, "Invalid sequence or padding")
    require(window is None or (type(window) is int and window >= 1), "Invalid window")
    return [[left_pad <= j <= i and (window is None or i-j < window)
             for j in range(length)] for i in range(length)]


def matrix(rows):
    require(isinstance(rows, list) and 1 <= len(rows) <= 512 and
            all(isinstance(row, list) and 1 <= len(row) <= 512 and len(row) == len(rows[0])
                for row in rows), "Invalid reference matrix")
    result = []
    for row in rows:
        require(all(type(x) in (int, float, Decimal) for x in row), "Expected numeric elements")
        converted = [Decimal(x) for x in row]
        require(all(x.is_finite() and abs(x) <= Decimal("1e100") for x in converted),
                "Nonfinite or oversized reference input")
        result.append(converted)
    return result


def masked_attention(query, key, value, allow):
    """Return decimal matrices. Use small probes, not full model inference."""
    with localcontext() as ctx:
        ctx.prec = 60
        q, k, v = map(matrix, (query, key, value))
        width = len(q[0])
        require(width == len(k[0]) and len(k) == len(v), "Incompatible attention shapes")
        require(len(q)*len(k)*(width+len(v[0])) <= 2_000_000, "Reference work limit")
        require(type(allow) is list and len(allow) == len(q) and all(
            type(row) is list and len(row) == len(k) and all(type(x) is bool for x in row)
            for row in allow), "Invalid attention mask")
        scale = Decimal(width).sqrt()
        scores, probabilities, context = [], [], []
        for row, mask in zip(q, allow):
            logits = [sum(a*b for a, b in zip(row, key_row))/scale if ok else Decimal("-Infinity")
                      for key_row, ok in zip(k, mask)]
            if any(mask):
                peak = max(logits)
                weights = [(score-peak).exp() if ok else Decimal(0) for score, ok in zip(logits, mask)]
                denom = sum(weights)
                probs = [w/denom for w in weights]
            else:
                probs = [Decimal(0)]*len(k)
            scores.append(logits)
            probabilities.append(probs)
            context.append([sum(p*x for p, x in zip(probs, col)) for col in zip(*v)])
        return dict(scores=scores, attention=probabilities, context=context)
