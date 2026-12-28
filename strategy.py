"""Sable Momentum signal: slow multi-horizon momentum, vol-scaled.

Score is annualized MPPM(gamma=10) over UTC daily splits, so the book is
sized for steady daily gains: diversified perpetuals, gross exposure in a
180-340% band scaled by signal conviction, per-name cap, and a daily
profit-lock / loss-stop handled by the bot loop (optimal stopping).
"""
import math
import statistics

BASES = ["BTC", "ETH", "SOL", "XRP", "DOGE", "NEAR", "ZEC", "AAVE"]
GROSS_MAX = 3.2
GROSS_MIN = 1.8
PER_NAME_CAP = 0.85
DAY_LOCK = 0.022
DAY_STOP = 0.022


def zscore(closes):
    """Composite 24h/72h/168h momentum z from hourly closes (oldest first)."""
    if len(closes) < 180:
        return 0.0
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    vol = statistics.pstdev(rets[-168:]) or 1e-9
    m24 = sum(rets[-24:])
    m72 = sum(rets[-72:])
    m168 = sum(rets[-168:])
    z = (0.40 * m24 / (vol * math.sqrt(24))
         + 0.35 * m72 / (vol * math.sqrt(72))
         + 0.25 * m168 / (vol * math.sqrt(168)))
    return max(-2.5, min(2.5, z))


def target_weights(closes_by_base, scale=1.0):
    """Return {base: weight_of_equity} with gross inside the design band."""
    zs = {b: zscore(closes_by_base.get(b, [])) for b in BASES}
    tot = sum(abs(z) for z in zs.values())
    if tot <= 0:
        return {b: 0.0 for b in BASES}, zs
    conviction = min(1.0, tot / 5.0)
    gross = (GROSS_MIN + (GROSS_MAX - GROSS_MIN) * conviction) * scale
    w = {b: max(-PER_NAME_CAP, min(PER_NAME_CAP, gross * zs[b] / tot)) for b in BASES}
    g = sum(abs(x) for x in w.values())
    if g > gross:
        w = {b: x * gross / g for b, x in w.items()}
    return w, zs
