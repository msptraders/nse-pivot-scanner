
# NSE Pivot Scanner - GitHub Actions version (runs ONCE per trigger, no infinite loop)
# Same formulas: BC,CP,TC,PrevHigh,PrevLow,R125,S125,H3,L3 from Prev Month
import os, json, requests
from datetime import datetime
import yfinance as yf

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")
WATCHLIST = ["HDFCBANK.NS","ICICIBANK.NS","RELIANCE.NS","BHARTIARTL.NS","LT.NS","INFY.NS","SBIN.NS","AXISBANK.NS","KOTAKBANK.NS","BAJFINANCE.NS"]
NAMES = {"HDFCBANK.NS":"HDFC BANK","ICICIBANK.NS":"ICICI BANK","RELIANCE.NS":"RELIANCE","BHARTIARTL.NS":"BHARTI AIRTEL","LT.NS":"L&T","INFY.NS":"INFOSYS","SBIN.NS":"SBI","AXISBANK.NS":"AXIS BANK","KOTAKBANK.NS":"KOTAK BANK","BAJFINANCE.NS":"BAJAJ FINANCE"}
ALERT_LEVELS = ['BC','CP','TC','PrevHigh','PrevLow','R125','S125','H3','L3']
STATE_FILE = "alerted.json"

def calc(ph, pl, pc):
    cp=(pc+ph+pl)/3; bc=(ph+pl)/2; tc=cp-bc+cp; rng=ph-pl
    h3=pc+rng*1.1/4; l3=pc-rng*1.1/4
    return {'BC':bc,'CP':cp,'TC':tc,'PrevHigh':ph,'PrevLow':pl,'R125':ph+rng*0.25,'S125':pl-rng*0.25,'H3':h3,'L3':l3}

def get_levels(sym):
    df=yf.Ticker(sym).history(period="4mo", interval="1mo")
    now=datetime.now(); last=df.index[-1]
    prev=df.iloc[-2] if (last.year==now.year and last.month==now.month) else df.iloc[-1]
    return calc(float(prev['High']),float(prev['Low']),float(prev['Close'])), prev.name.strftime("%b %Y")

def get_live(sym):
    d=yf.Ticker(sym).history(period="1d", interval="1m")
    return float(d['Close'].iloc[-1]) if len(d)>0 else None

def send(msg):
    print(msg)
    if DISCORD_WEBHOOK:
        requests.post(DISCORD_WEBHOOK, json={"content": msg}, timeout=10)

# Load previous state from GitHub cache file (committed)
# For GitHub Actions, state is stored in repo file. First run creates it.
state={}
if os.path.exists(STATE_FILE):
    try: state=json.load(open(STATE_FILE))
    except: state={}

for sym in WATCHLIST:
    try:
        levels, prev_label = get_levels(sym)
        live = get_live(sym)
        if live is None: continue
        name=NAMES.get(sym, sym)
        sym_state=state.get(sym, {})
        for lvl in ALERT_LEVELS:
            price=levels[lvl]
            prev_side=sym_state.get(lvl,{}).get("side")
            cur_side="above" if live>=price else "below"
            if prev_side is None:
                sym_state[lvl]={"side":cur_side}; continue
            if cur_side!=prev_side:
                d="🔼 CROSSED UP" if cur_side=="above" else "🔻 CROSSED DOWN"
                send(f"{d} **{name}** `{live:.2f}` crossed **{lvl}** `{price:.2f}`\nBased on {prev_label} | For {datetime.now().strftime('%b %Y')} | {datetime.now().strftime('%d %b %H:%M')}")
                sym_state[lvl]={"side":cur_side}
        state[sym]=sym_state
        print(f"{name}: {live:.2f} checked")
    except Exception as e:
        print(f"Error {sym}: {e}")

json.dump(state, open(STATE_FILE,"w"))
print("Done - state saved")
