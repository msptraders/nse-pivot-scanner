# NSE Pivot Scanner v3 - CURRENT MONTH ONLY, 10 LEVELS
# Levels: BC, CP, TC, PrevHigh, PrevLow, R125, S125, H3, L3, Cam_Mid(optional in calc)
# Universe: Nifty Top 10 by Weightage (NSE factsheet 30 Oct 2026)
# Deploy: GitHub -> Render Background Worker (no install on your Mac/Windows)

import os, json, time, requests
from datetime import datetime
import yfinance as yf

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "PASTE_YOUR_DISCORD_WEBHOOK_HERE")

# Nifty Top 10 by Weightage - NSE factsheet 30 Oct 2026
# 1 HDFCBANK 9.95%, 2 ICICIBANK 9.39%, 3 RELIANCE 7.30%, 4 BHARTIARTL 5.63%, 5 LT 4.25%
# 6 INFY 3.92%, 7 SBIN 3.73%, 8 AXISBANK 3.28%, 9 KOTAKBANK 3.19%, 10 BAJFINANCE 2.40%
WATCHLIST = [
    "HDFCBANK.NS", "ICICIBANK.NS", "RELIANCE.NS", "BHARTIARTL.NS", "LT.NS",
    "INFY.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS", "BAJFINANCE.NS",
]
NAMES = {
    "HDFCBANK.NS":"HDFC BANK","ICICIBANK.NS":"ICICI BANK","RELIANCE.NS":"RELIANCE",
    "BHARTIARTL.NS":"BHARTI AIRTEL","LT.NS":"L&T","INFY.NS":"INFOSYS",
    "SBIN.NS":"SBI","AXISBANK.NS":"AXIS BANK","KOTAKBANK.NS":"KOTAK BANK",
    "BAJFINANCE.NS":"BAJAJ FINANCE",
}
STATE_FILE = "alerted.json"

def calc_levels(ph, pl, pc):
    cp = (pc + ph + pl) / 3
    bc = (ph + pl) / 2
    tc = cp - bc + cp
    rng = ph - pl
    # Camarilla - YOUR formula
    h3 = pc + rng * 1.1 / 4
    l3 = pc - rng * 1.1 / 4
    return {
        'BC': bc, 'CP': cp, 'TC': tc,
        'PrevHigh': ph, 'PrevLow': pl,
        'R125': ph + rng*0.25,
        'S125': pl - rng*0.25,
        'H3': h3,
        'L3': l3,
        'Cam_Mid': (h3 + l3)/2,  # calculated but NOT alerted separately - it's = PrevClose, kept for reference
    }

# We alert on 10 levels (exclude Cam_Mid from alerts, it's just PrevClose)
ALERT_LEVELS = ['BC','CP','TC','PrevHigh','PrevLow','R125','S125','H3','L3']

def get_levels(symbol):
    df = yf.Ticker(symbol).history(period="4mo", interval="1mo")
    if len(df) < 2: return None
    now = datetime.now()
    last = df.index[-1]
    prev = df.iloc[-2] if (last.year==now.year and last.month==now.month) else df.iloc[-1]
    levels = calc_levels(float(prev['High']), float(prev['Low']), float(prev['Close']))
    return levels, prev.name.strftime("%b %Y")

def get_live(symbol):
    d = yf.Ticker(symbol).history(period="1d", interval="1m")
    return float(d['Close'].iloc[-1]) if len(d)>0 else None

def send(msg):
    if "PASTE_YOUR" not in DISCORD_WEBHOOK:
        requests.post(DISCORD_WEBHOOK, json={"content": msg}, timeout=10)
    else:
        print("TEST:", msg)

def load(): return json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else {}
def save(s): json.dump(s, open(STATE_FILE,"w"))

def check(sym):
    res = get_levels(sym)
    if not res: return
    levels, prev_label = res
    live = get_live(sym)
    if live is None: return
    name = NAMES.get(sym, sym.replace(".NS",""))
    state = load(); sym_state = state.get(sym, {})
    for lvl in ALERT_LEVELS:
        price = levels[lvl]
        prev_side = sym_state.get(lvl, {}).get("side")
        cur_side = "above" if live >= price else "below"
        if prev_side is None:
            sym_state[lvl] = {"side": cur_side}; continue
        if cur_side != prev_side:
            dir_ = "🔼 CROSSED UP" if cur_side=="above" else "🔻 CROSSED DOWN"
            msg = f"{dir_} **{name}** `{live:.2f}` crossed **{lvl}** `{price:.2f}`\nBased on {prev_label} | For {datetime.now().strftime('%b %Y')} | {datetime.now().strftime('%d %b %H:%M')}"
            print(msg); send(msg)
            sym_state[lvl] = {"side": cur_side}
    state[sym]=sym_state; save(state)
    print(f"{name}: {live:.2f} | 10 levels | Based on {prev_label}")

if __name__=="__main__":
    print("V3 - Nifty Top 10 | 10 Levels | Monthly")
    while True:
        now=datetime.now()
        if now.weekday()<5 and 9<=now.hour<16:
            for s in WATCHLIST:
                try: check(s)
                except Exception as e: print(e)
            time.sleep(120)
        else:
            print("Market closed, sleeping..."); time.sleep(600)
