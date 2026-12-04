
# v11 - ONCE PER MONTH PER LEVEL (not per day)
# Rule: INFY tests TC on Dec 3 -> alert once. INFY tests TC again Dec 4, Dec 10, Dec 20 -> NO alert.
# Next alert for TC only in Jan (when levels recalculate).
# CPR MUTEX also per month: If INFY tests TC in Dec, BC/CP muted for whole Dec.
import os, json, time, requests
from datetime import datetime
import yfinance as yf
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")
WATCHLIST = ['ADANIENT', 'ADANIPORTS', 'APOLLOHOSP', 'ASIANPAINT', 'AXISBANK', 'BAJAJ-AUTO', 'BAJFINANCE', 'BAJAJFINSV', 'BEL', 'BHARTIARTL', 'BPCL', 'BRITANNIA', 'CIPLA', 'COALINDIA', 'DRREDDY', 'EICHERMOT', 'GRASIM', 'HCLTECH', 'HDFCBANK', 'HDFCLIFE', 'HEROMOTOCO', 'HINDALCO', 'HINDUNILVR', 'ICICIBANK', 'INDUSINDBK', 'INFY', 'ITC', 'JIOFIN', 'JSWSTEEL', 'KOTAKBANK', 'LT', 'M&M', 'MARUTI', 'NESTLEIND', 'NTPC', 'ONGC', 'POWERGRID', 'RELIANCE', 'SBILIFE', 'SBIN', 'SUNPHARMA', 'TATACONSUM', 'TATAMOTORS', 'TATASTEEL', 'TCS', 'TECHM', 'TITAN', 'TRENT', 'ULTRACEMCO', 'WIPRO']
STATE_FILE = "alerted.json"
# Month key: "2026-12" - resets automatically when month changes
MONTH_KEY = datetime.now().strftime("%Y-%m")
CPR_GROUP = ['TC','BC','CP']
def calc(ph, pl, pc):
    cp=(pc+ph+pl)/3; bc=(ph+pl)/2; tc=cp-bc+cp; rng=ph-pl
    h3=pc+rng*1.1/4; l3=pc-rng*1.1/4
    return {'BC':bc,'CP':cp,'TC':tc,'PrevHigh':ph,'PrevLow':pl,'H3':h3,'L3':l3}
def get_data(sym):
    df = yf.Ticker(sym+".NS").history(period="5mo", interval="1mo")
    if len(df)<2: return None
    now=datetime.now(); last=df.index[-1]
    if last.year==now.year and last.month==now.month:
        m_open=float(df.iloc[-1]['Open']); prev=df.iloc[-2]
    else:
        m_open=float(df.iloc[-1]['Open']); prev=df.iloc[-1]
    levels=calc(float(prev['High']), float(prev['Low']), float(prev['Close']))
    bc=levels['BC']
    watch=['PrevHigh','TC','BC','CP','L3'] if m_open>bc else ['PrevLow','TC','BC','CP','H3']
    return levels, watch
def get_live(sym):
    d=yf.Ticker(sym+".NS").history(period="1d", interval="1m")
    return float(d['Close'].iloc[-1]) if len(d)>0 else None
def send(sym, lvl, direction):
    is_up = direction=="UP"
    color = 0x2ECC71 if is_up else 0xE74C3C
    text = f"{sym} has tested monthly {lvl}."
    embed = {"title": text, "color": color}
    payload = {"username": "MSP Pivot Scanner", "embeds": [embed]}
    print(text)
    if DISCORD_WEBHOOK:
        requests.post(DISCORD_WEBHOOK, json=payload, timeout=10)
state={}
if os.path.exists(STATE_FILE):
    try: state=json.load(open(STATE_FILE))
    except: state={}
for sym in WATCHLIST:
    try:
        res=get_data(sym)
        if not res: continue
        levels, watch=res
        live=get_live(sym)
        if live is None: continue
        sym_state=state.get(sym, {})
        # CPR already hit THIS MONTH?
        cpr_hit=None
        for lvl in CPR_GROUP:
            if sym_state.get(lvl, {}).get("last_alert_month")==MONTH_KEY:
                cpr_hit=lvl; break
        for lvl in watch:
            price=levels[lvl]
            e=sym_state.get(lvl, {}); prev_side=e.get("side"); last_month=e.get("last_alert_month")
            cur="above" if live>=price else "below"
            if prev_side is None:
                sym_state[lvl]={"side":cur,"last_alert_month":None}; continue
            if cur!=prev_side:
                # ONCE PER MONTH check
                if last_month==MONTH_KEY:
                    print(f"{sym} {lvl} crossed again but already alerted in {MONTH_KEY} - SKIPPED")
                    sym_state[lvl]={"side":cur,"last_alert_month":last_month}
                elif lvl in CPR_GROUP and cpr_hit is not None:
                    print(f"{sym} {lvl} crossed but CPR {cpr_hit} already hit in {MONTH_KEY} - SKIPPED")
                    sym_state[lvl]={"side":cur,"last_alert_month":last_month}
                else:
                    send(sym, lvl, "UP" if cur=="above" else "DOWN")
                    sym_state[lvl]={"side":cur,"last_alert_month":MONTH_KEY}
                    if lvl in CPR_GROUP: cpr_hit=lvl
            else:
                sym_state[lvl]={"side":cur,"last_alert_month":last_month}
        state[sym]={k:v for k,v in sym_state.items() if k in watch}
        time.sleep(0.3)
    except Exception as e:
        print(f"Error {sym}: {e}")
json.dump(state, open(STATE_FILE,"w"))
print(f"Done v11 - Once per month {MONTH_KEY}")
