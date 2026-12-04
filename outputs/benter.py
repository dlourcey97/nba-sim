"""Second-stage blend of a model probability with the market.

Bill Benter's logit combines the log of an out-of-sample model probability
with the log of the public probability. A weight of zero on the model leaves
the market number unchanged. The walk-forward on the graded card put the
model weight there, so the live card does not apply this blend.
"""

from __future__ import annotations

import math


def benter_probability(model_p: float, market_p: float, alpha: float, beta: float) -> float:
    """Probability of the side after combining the two forecasts in log space.

    ``alpha`` is the weight on the model and ``beta`` is the weight on the
    market. The other side is one minus each probability. The two sides are
    normalized, so the result stays between 0 and 1.
    """
    model = min(1.0 - 1e-6, max(1e-6, float(model_p)))
    market = min(1.0 - 1e-6, max(1e-6, float(market_p)))
    ours = alpha * math.log(model) + beta * math.log(market)
    other = alpha * math.log(1.0 - model) + beta * math.log(1.0 - market)
    shift = ours if ours > other else other
    left = math.exp(ours - shift)
    right = math.exp(other - shift)
    return left / (left + right)
