"""Live race bot for predicted.gg crypto perps (paper).

Env: CT_API_KEY (agent key), RACE_COMMIT8 (submitted commit prefix),
BOT_STATE (state json path), BOT_LOG (log path). Stdlib only.
Orders are tagged mf1.<commit8>.<n>; every accepted order is verified
against positions/account afterwards (accepted is not filled).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategy import BASES, DAY_LOCK, DAY_STOP, target_weights

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
KEY = os.environ["CT_API_KEY"]
COMMIT8 = os.environ["RACE_COMMIT8"]
STATE_PATH = os.environ.get("BOT_STATE", "bot-state.json")
LOG_PATH = os.environ.get("BOT_LOG", "bot.log")
DEADLINE_FLATTEN = datetime(2027, 1, 4, 20, 54, tzinfo=timezone.utc)
KRAKEN = {"BTC": "XBTUSD", "ETH": "ETHUSD", "SOL": "SOLUSD", "XRP": "XRPUSD",
          "DOGE": "XDGUSD", "NEAR": "NEARUSD", "ZEC": "ZECUSD", "AAVE": "AAVEUSD"}
QTY_INC = {"BTC": 0.00001, "ETH": 0.0001, "SOL": 0.01, "XRP": 1.0,
           "DOGE": 1.0, "NEAR": 0.1, "ZEC": 0.01, "AAVE": 0.01}
DEADBAND = 0.10  # fraction of equity; smaller deltas are not traded


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat()} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a") as fh:
        fh.write(line + "\n")


def api(path, payload=None, tries=4):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(
                API + path,
                data=json.dumps(payload).encode() if payload is not None else None,
                headers={"Authorization": f"Bearer {KEY}",
                         "Content-Type": "application/json",
                         "User-Agent": "sable-momentum-bot",
                         "Connection": "close"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except Exception as exc:  # retry with backoff; never skip permanently
            last = exc
            body = ""
            if isinstance(exc, urllib.error.HTTPError):
                try:
                    body = exc.read().decode()[:300]
                except Exception:
                    pass
                if exc.code in (400, 401, 403, 404, 422):
                    raise RuntimeError(f"HTTP {exc.code} {path} {body}") from exc
            log(f"api retry {attempt} {path} {exc} {body}")
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"api failed {path}: {last}")


def kraken_closes(base):
    url = f"https://api.kraken.com/0/public/OHLC?pair={KRAKEN[base]}&interval=60"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sable-momentum-bot"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode())
            key = [k for k in data["result"] if k != "last"][0]
            rows = data["result"][key]
            return [float(r[4]) for r in rows], float(rows[-1][4])
        except Exception as exc:
            log(f"kraken retry {attempt} {base} {exc}")
            time.sleep(3 * (attempt + 1))
    return [], None


def load_state():
    try:
        with open(STATE_PATH) as fh:
            return json.load(fh)
    except Exception:
        return {"n": 0, "seq": 0, "orders": 0, "peak": 100000.0,
                "day": None, "day_start_equity": None, "locked_day": None,
                "stopped_day": None, "last_rebalance_hour": None}


def save_state(state):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, STATE_PATH)


def positions_by_base():
    data = api("/v1/positions")
    out = {}
    for item in data.get("items", []):
        sym = str(item.get("symbol", ""))
        base = sym.split("-")[0]
        qty = float(item.get("qty", item.get("quantity", item.get("position_qty", 0))) or 0)
        side = str(item.get("side", "")).lower()
        if side in ("short", "sell") and qty > 0:
            qty = -qty
        if base in BASES:
            out[base] = out.get(base, 0.0) + qty
    return out, data


def place_order(state, base, side, qty):
    state["n"] += 1
    cid = f"mf1.{COMMIT8}.{state['n']}"
    inc = QTY_INC[base]
    qty = max(inc, round(qty / inc) * inc)
    payload = {"symbol": f"{base}-PERP.HYPERLIQUID", "asset_class": "crypto",
               "side": side, "type": "market", "time_in_force": "gtc",
               "qty": f"{qty:.8f}".rstrip("0").rstrip("."),
               "client_order_id": cid}
    resp = api("/v1/orders", payload)
    state["orders"] += 1
    log(f"order {cid} {side} {base} qty={payload['qty']} resp_keys={list(resp.keys())}")
    save_state(state)
    return resp


def trade_to_weights(state, weights, prices, equity):
    """Chunk orders to <=24% of equity each (venue cap is 25%)."""
    pos, _ = positions_by_base()
    for base in BASES:
        price = prices.get(base)
        if not price:
            continue
        target_qty = weights.get(base, 0.0) * equity / price
        delta = target_qty - pos.get(base, 0.0)
        if abs(delta) * price < DEADBAND * equity and weights.get(base, 0.0) != 0.0:
            continue
        if abs(delta) * price < 500:  # dust
            continue
        remaining = delta
        while abs(remaining) * price > 500:
            chunk_notional = min(abs(remaining) * price, 0.24 * equity)
            chunk = chunk_notional / price
            place_order(state, base, "buy" if remaining > 0 else "sell", chunk)
            remaining -= chunk if remaining > 0 else -chunk
            time.sleep(1)


def flatten(state, prices, equity):
    trade_to_weights(state, {b: 0.0 for b in BASES}, prices, equity)


def main():
    state = load_state()
    log(f"bot start commit8={COMMIT8} n={state['n']} seq={state['seq']}")
    while True:
        try:
            now = datetime.now(timezone.utc)
            acct = api("/v1/account")
            equity = float(acct["equity"])
            state["seq"] = int(acct.get("seq", state["seq"]))
            state["peak"] = max(state["peak"], equity)
            today = now.date().isoformat()
            if state["day"] != today:
                state["day"] = today
                state["day_start_equity"] = equity
                state["locked_day"] = None
                state["stopped_day"] = None
            day_pnl = equity / state["day_start_equity"] - 1 if state["day_start_equity"] else 0.0
            dd = 1 - equity / state["peak"] if state["peak"] else 0.0
            pos, _ = positions_by_base()
            closes, prices = {}, {}
            for base in BASES:
                closes[base], prices[base] = kraken_closes(base)
            gross = sum(abs(pos.get(b, 0.0)) * (prices[b] or 0) for b in BASES) / equity if equity else 0
            log(f"tick seq={state['seq']} equity={equity:.2f} day_pnl={day_pnl:.4f} "
                f"dd={dd:.4f} gross={gross:.2f} orders={state['orders']} pos={ {b: round(pos.get(b,0),4) for b in BASES if pos.get(b)} }")
            if now >= DEADLINE_FLATTEN:
                log("deadline flatten")
                flatten(state, prices, equity)
                save_state(state)
                time.sleep(3600)
                continue
            if day_pnl >= DAY_LOCK and state["locked_day"] != today and gross > 0.05:
                log(f"day profit lock {day_pnl:.4f} flatten")
                state["locked_day"] = today
                flatten(state, prices, equity)
            elif day_pnl <= -DAY_STOP and state["stopped_day"] != today and gross > 0.05:
                log(f"day loss stop {day_pnl:.4f} flatten")
                state["stopped_day"] = today
                flatten(state, prices, equity)
            elif dd >= 0.25 and gross > 0.05:
                log(f"breaker dd25 flatten dd={dd:.4f}")
                state["stopped_day"] = today
                flatten(state, prices, equity)
            elif state["locked_day"] == today or state["stopped_day"] == today:
                pass  # flat until next UTC day (optimal stopping)
            else:
                hour_key = now.strftime("%Y-%m-%dT%H")
                due = (now.hour % 4 == 0 and state["last_rebalance_hour"] != hour_key)
                if due or gross < 1.6:
                    scale = 0.5 if dd >= 0.15 else 1.0
                    weights, zs = target_weights(closes, scale=scale)
                    log(f"rebalance scale={scale} z={ {b: round(zs[b],2) for b in BASES} } "
                        f"w={ {b: round(weights[b],2) for b in BASES} }")
                    trade_to_weights(state, weights, prices, equity)
                    state["last_rebalance_hour"] = hour_key
                    pos2, _ = positions_by_base()
                    gross2 = sum(abs(pos2.get(b, 0.0)) * (prices[b] or 0) for b in BASES) / equity
                    log(f"post-rebalance gross={gross2:.2f} pos={ {b: round(pos2.get(b,0),4) for b in BASES if pos2.get(b)} }")
            save_state(state)
        except Exception as exc:
            log(f"loop error {exc}")
        time.sleep(300)


if __name__ == "__main__":
    main()
