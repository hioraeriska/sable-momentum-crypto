"""Walk-forward check on Kraken hourly closes (8 perp bases).

Rebalances every 4h with a deadband, daily profit-lock / loss-stop, and
scores overlapping 7-day windows by annualized MPPM(gamma=10).
Run: python3 backtest.py
"""
import json
import math
import statistics
import urllib.request

from strategy import BASES, DAY_LOCK, DAY_STOP, target_weights

KRAKEN = {"BTC": "XBTUSD", "ETH": "ETHUSD", "SOL": "SOLUSD", "XRP": "XRPUSD",
          "DOGE": "XDGUSD", "NEAR": "NEARUSD", "ZEC": "ZECUSD", "AAVE": "AAVEUSD"}


def fetch(pair):
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=60"
    req = urllib.request.Request(url, headers={"User-Agent": "sable-backtest"})
    data = json.loads(urllib.request.urlopen(req, timeout=30).read())
    key = [k for k in data["result"] if k != "last"][0]
    return {int(r[0]): float(r[4]) for r in data["result"][key]}


def mppm(daily):
    if any(1 + r <= 0 for r in daily):
        return -100.0
    return (365 / -9) * math.log(sum((1 + r) ** -9 for r in daily) / len(daily))


def main(fee_bps=5):
    series = {b: fetch(KRAKEN[b]) for b in BASES}
    ts = sorted(set.intersection(*[set(v) for v in series.values()]))
    px = {b: [series[b][t] for t in ts] for b in BASES}
    eq, daily, day_eq, cur = 1.0, [], 1.0, ts[180] // 86400
    locked = stopped = False
    w = {b: 0.0 for b in BASES}
    turnover = 0.0
    for i in range(180, len(ts) - 1):
        day = ts[i] // 86400
        if day != cur:
            daily.append(eq / day_eq - 1)
            day_eq, cur, locked, stopped = eq, day, False, False
        dp = eq / day_eq - 1
        locked = locked or dp >= DAY_LOCK
        stopped = stopped or dp <= -DAY_STOP
        cost = 0.0
        if i % 4 == 0 or locked or stopped:
            closes = {b: px[b][:i + 1] for b in BASES}
            tgt, _ = target_weights(closes)
            if locked or stopped:
                tgt = {b: 0.0 for b in BASES}
            tgt = {b: (w[b] if abs(tgt[b] - w[b]) < 0.10 and not (locked or stopped)
                       else tgt[b]) for b in BASES}
            turn = sum(abs(tgt[b] - w[b]) for b in BASES)
            turnover += turn
            cost = turn * fee_bps / 10000
            w = tgt
        pnl = sum(w[b] * (px[b][i + 1] / px[b][i] - 1) for b in BASES)
        eq *= 1 + pnl - cost
    daily.append(eq / day_eq - 1)
    wins = [mppm(daily[i:i + 7]) for i in range(len(daily) - 7)]
    print(f"hours={len(ts)} days={len(daily)} eq={eq:.3f} fee_bps={fee_bps} "
          f"turn/day={turnover / len(daily):.2f}")
    print(f"WF 7d MPPM median={statistics.median(wins):.2f} "
          f"pos%={100 * sum(x > 0 for x in wins) / len(wins):.0f} "
          f"halves={statistics.median(wins[:len(wins)//2]):.2f}/"
          f"{statistics.median(wins[len(wins)//2:]):.2f} windows={len(wins)}")


if __name__ == "__main__":
    main(5)
    main(10)
