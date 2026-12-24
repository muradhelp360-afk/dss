import json, sys
from datetime import datetime, timezone, timedelta
import bdshare

def num(v):
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return 0.0

df = bdshare.get_current_trade_data()
prices = {}
for r in df.to_dict("records"):
    p = num(r.get("ltp")) or num(r.get("close")) or num(r.get("ycp"))
    if p > 0:
        prices[str(r["symbol"]).strip().upper()] = p

if len(prices) < 100:  # incomplete data: keep the old file
    sys.exit(f"Only {len(prices)} symbols received")

now = datetime.now(timezone(timedelta(hours=6))).strftime("%d-%m-%Y %I:%M %p")
with open("prices.json", "w") as f:
    json.dump({"updated": now, "prices": prices}, f)
print(len(prices), "symbols saved")
