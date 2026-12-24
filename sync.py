import json, sys
from datetime import datetime, timezone, timedelta
import bdshare
import pandas as pd

def num(v):
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return 0.0

def analyse():
    end = datetime.now(timezone(timedelta(hours=6))).date()
    frames, start = [], end - timedelta(days=420)
    while start <= end:  # small chunks so DSE does not cut the answer
        stop = min(start + timedelta(days=13), end)
        try:
            frames.append(bdshare.get_historical_data(str(start), str(stop)).reset_index())
        except Exception as e:
            print("skipped", start, e)
        start = stop + timedelta(days=1)
    h = pd.concat(frames)
    for col in ("close", "volume", "value"):
        h[col] = h[col].map(num)
    h = h[h.close > 0].drop_duplicates(["symbol", "date"]).sort_values("date")
    signals, trades, base = {}, [], []
    for sym, g in h.groupby("symbol"):
        g = g.reset_index(drop=True)
        if len(g) < 70:
            continue
        c = g.close
        s20, s50 = c.rolling(20).mean(), c.rolling(50).mean()
        d = c.diff()
        up, down = d.clip(lower=0).rolling(14).mean(), (-d.clip(upper=0)).rolling(14).mean()
        rsi = 100 * up / (up + down)
        vol = g.volume.rolling(20).mean()
        liquid = g.value.rolling(20).mean() >= 5  # million taka per day
        tests = [c > s50, s20 > s50, rsi.between(45, 70), g.volume > vol, c > c.shift(20)]
        buy = tests[0] & tests[1] & tests[2] & tests[3] & liquid
        free = [0, 0]
        first = len(trades)
        for i in range(50, len(g) - 21):
            for k, (ok, out) in enumerate(((buy[i], trades), (liquid[i], base))):
                if ok and i >= free[k]:
                    entry = c[i + 1]  # bought the next day
                    for j in range(i + 3, i + 22):  # shares cannot be sold at once
                        if c[j] <= entry * 0.92 or c[j] >= entry * 1.16:
                            break
                    out.append((c[j] / entry - 1) * 100 - 1)  # 1% commission
                    free[k] = j
        n = len(g) - 1
        score = sum(20 for t in tests if t[n])
        if g.date.astype(str)[n] < str(end - timedelta(days=10)):
            continue
        sig = ("avoid" if not liquid[n] else "buy" if buy[n]
               else "sell" if c[n] < s50[n] and s20[n] < s50[n] else "wait")
        why = [("৫০ দিনের গড়ের ওপরে" if tests[0][n] else "৫০ দিনের গড়ের নিচে"),
               ("trend ঊর্ধ্বমুখী" if tests[1][n] else "trend দুর্বল"),
               f"RSI {rsi[n]:.0f}" if rsi[n] == rsi[n] else "RSI নেই",
               ("volume বেশি" if tests[3][n] else "volume কম")]
        own = trades[first:]
        year = c.tail(240)

        def change(days):
            return round(float(c[n] / c[n - days] - 1) * 100, 1)

        signals[str(sym).upper()] = {
            "sig": sig, "score": score, "why": ", ".join(why),
            "d": {"c": [float(x) for x in c.tail(90)],
                  "s20": round(float(s20[n]), 1), "s50": round(float(s50[n]), 1),
                  "hi": float(year.max()), "lo": float(year.min()),
                  "sup": float(c.tail(20).min()), "res": float(c.tail(20).max()),
                  "w": change(5), "m": change(21), "q": change(63),
                  "vol": round(float(g.volume[n] / vol[n]), 1) if vol[n] else 0,
                  "n": len(own), "win": sum(1 for t in own if t > 0),
                  "avg": round(float(sum(own) / len(own)), 1) if own else 0}}

    def mean(x):
        return round(sum(x) / len(x), 2) if x else 0

    stats = {"n": len(trades), "win": round(100 * mean([t > 0 for t in trades])),
             "avg": mean(trades), "gain": mean([t for t in trades if t > 0]),
             "loss": mean([t for t in trades if t <= 0]), "base": mean(base),
             "from": str(h.date.min())[:10]}
    return {"signals": signals, "stats": stats}


df = bdshare.get_current_trade_data()
prices = {}
for r in df.to_dict("records"):
    p = num(r.get("ltp")) or num(r.get("close")) or num(r.get("ycp"))
    if p > 0:
        prices[str(r["symbol"]).strip().upper()] = p

if len(prices) < 100:  # incomplete data: keep the old file
    sys.exit(f"Only {len(prices)} symbols received")

now = datetime.now(timezone(timedelta(hours=6))).strftime("%d-%m-%Y %I:%M %p")
data = {"updated": now, "prices": prices}
try:
    data.update(analyse())
    print("signals:", len(data["signals"]), data["stats"])
except Exception as e:  # prices are still saved
    print("analysis failed:", repr(e))
with open("prices.json", "w") as f:
    json.dump(data, f, ensure_ascii=False)
print(len(prices), "symbols saved")
