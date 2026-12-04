
# NSE Pivot Scanner v6 - F&O + Monthly Open Filter + ONCE PER DAY PER LEVEL
# Rule: If RELIANCE crossed BC at 10am today, do NOT alert again for BC today even if it crosses 5 more times.
# Tomorrow, it can alert again for BC (fresh day).
# Swing-trade friendly: max 5 alerts per stock per day (5 levels), not unlimited whipsaws.

import os, json, time, requests
from datetime import datetime, date
import yfinance as yf

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")
WATCHLIST = ['360ONE', 'ABB', 'ABCAPITAL', 'ACC', 'ADANIENT', 'ADANIPORTS', 'ALKEM', 'AMBUJACEM', 'ANGELONE', 'APLAPOLLO', 'APOLLOHOSP', 'ASHOKLEY', 'ASIANPAINT', 'ASTRAL', 'ATUL', 'AUROPHARMA', 'AXISBANK', 'BAJAJ-AUTO', 'BAJFINANCE', 'BAJAJFINSV', 'BALKRISIND', 'BANDHANBNK', 'BANKBARODA', 'BATAINDIA', 'BEL', 'BERGEPAINT', 'BHARATFORG', 'BHARTIARTL', 'BHEL', 'BIOCON', 'BLUESTARCO', 'BOSCHLTD', 'BPCL', 'BRITANNIA', 'BSOFT', 'CANBK', 'CANFINHOME', 'CHAMBLFERT', 'CHOLAFIN', 'CIPLA', 'COALINDIA', 'COFORGE', 'COLPAL', 'CONCOR', 'COROMANDEL', 'CROMPTON', 'CUB', 'CUMMINSIND', 'DABUR', 'DALBHARAT', 'DEEPAKNTR', 'DELHIVERY', 'DIVISLAB', 'DIXON', 'DLF', 'DRREDDY', 'EICHERMOT', 'ESCORTS', 'EXIDEIND', 'FEDERALBNK', 'FORTIS', 'GAIL', 'GLENMARK', 'GMRINFRA', 'GNFC', 'GODREJCP', 'GODREJPROP', 'GRANULES', 'GRASIM', 'GUJGASLTD', 'HAL', 'HAVELLS', 'HCLTECH', 'HDFCAMC', 'HDFCBANK', 'HDFCLIFE', 'HEROMOTOCO', 'HINDALCO', 'HINDCOPPER', 'HINDPETRO', 'HINDUNILVR', 'HINDZINC', 'HUDCO', 'ICICIBANK', 'ICICIGI', 'ICICIPRULI', 'IDEA', 'IDFCFIRSTB', 'IEX', 'IGL', 'INDHOTEL', 'INDIAMART', 'INDIGO', 'INDUSINDBK', 'INDUSTOWER', 'INFY', 'IOC', 'IRCTC', 'IRFC', 'ITC', 'JINDALSTEL', 'JIOFIN', 'JSWENERGY', 'JSWSTEEL', 'JUBLFOOD', 'KAYNES', 'KEI', 'KFINTECH', 'KOTAKBANK', 'KPITTECH', 'LAURUSLABS', 'LICHSGFIN', 'LICI', 'LT', 'LTF', 'LTIM', 'LUPIN', 'M&M', 'M&MFIN', 'MANAPPURAM', 'MANKIND', 'MARICO', 'MARUTI', 'MAZDOCK', 'MCX', 'METROPOLIS', 'MFSL', 'MGL', 'MOTHERSON', 'MPHASIS', 'MRF', 'MUTHOOTFIN', 'NATIONALUM', 'NAUKRI', 'NBCC', 'NCC', 'NESTLEIND', 'NHPC', 'NMDC', 'NTPC', 'OBEROIRLTY', 'OFSS', 'OIL', 'ONGC', 'PAGEIND', 'PATANJALI', 'PAYTM', 'PEL', 'PERSISTENT', 'PETRONET', 'PFC', 'PHOENIXLTD', 'PIDILITEIND', 'PIIND', 'PNB', 'PNBHOUSING', 'POLICYBZR', 'POLYCAB', 'POWERGRID', 'PRESTIGE', 'PVRINOX', 'RAMCOCEM', 'RBLBANK', 'RECLTD', 'RELIANCE', 'SAIL', 'SAMMAANCAP', 'SBICARD', 'SBILIFE', 'SBIN', 'SHREECEM', 'SHRIRAMFIN', 'SIEMENS', 'SJVN', 'SONACOMS', 'SRF', 'SUNPHARMA', 'SUPREMEIND', 'SUZLON', 'SYNGENE', 'TATACHEM', 'TATACOMM', 'TATACONSUM', 'TATAELXSI', 'TATAMOTORS', 'TATAPOWER', 'TATASTEEL', 'TCS', 'TECHM', 'TITAN', 'TORNTPHARM', 'TORNTPOWER', 'TRENT', 'TVSMOTOR', 'UBL', 'ULTRACEMCO', 'UNIONBANK', 'UNITDSPR', 'UPL', 'VBL', 'VEDL', 'VOLTAS', 'WIPRO', 'YESBANK', 'ZYDUSLIFE']
STATE_FILE = "alerted.json"
TODAY = str(date.today())

def calc_all(ph, pl, pc):
    cp=(pc+ph+pl)/3; bc=(ph+pl)/2; tc=cp-bc+cp; rng=ph-pl
    h3=pc+rng*1.1/4; l3=pc-rng*1.1/4
    return {'BC':bc,'CP':cp,'TC':tc,'PrevHigh':ph,'PrevLow':pl,'R125':ph+rng*0.25,'S125':pl-rng*0.25,'H3':h3,'L3':l3}

def get_data(sym):
    df = yf.Ticker(sym+".NS").history(period="5mo", interval="1mo")
    if len(df) < 2: return None
    now = datetime.now()
    last = df.index[-1]
    if last.year==now.year and last.month==now.month:
        monthly_open = float(df.iloc[-1]['Open'])
        prev = df.iloc[-2]; prev_label = prev.name.strftime("%b %Y"); curr_label = last.strftime("%b %Y")
    else:
        monthly_open = float(df.iloc[-1]['Open'])
        prev = df.iloc[-1]; prev_label = prev.name.strftime("%b %Y"); curr_label = "Next"
    levels = calc_all(float(prev['High']), float(prev['Low']), float(prev['Close']))
    bc = levels['BC']
    if monthly_open > bc:
        watch = ['PrevHigh','TC','BC','CP','L3']; bias = "OPEN > BC"
    else:
        watch = ['PrevLow','TC','BC','CP','H3']; bias = "OPEN < BC"
    return levels, watch, bias, monthly_open, bc, prev_label, curr_label

def get_live(sym):
    d=yf.Ticker(sym+".NS").history(period="1d", interval="1m")
    return float(d['Close'].iloc[-1]) if len(d)>0 else None

def send(msg):
    print(msg)
    if DISCORD_WEBHOOK:
        requests.post(DISCORD_WEBHOOK, json={"content": msg}, timeout=10)

state={}
if os.path.exists(STATE_FILE):
    try: state=json.load(open(STATE_FILE))
    except: state={}

for sym in WATCHLIST:
    try:
        res = get_data(sym)
        if not res: continue
        levels, watch, bias, m_open, bc, prev_label, curr_label = res
        live = get_live(sym)
        if live is None: continue
        sym_state = state.get(sym, {})
        for lvl in watch:
            price = levels[lvl]
            entry = sym_state.get(lvl, {})
            prev_side = entry.get("side")
            last_alert_date = entry.get("last_alert_date")  # NEW: once per day
            cur_side = "above" if live >= price else "below"
            if prev_side is None:
                sym_state[lvl] = {"side": cur_side, "last_alert_date": None}; continue
            # Only alert if: crossed AND not already alerted today
            if cur_side != prev_side:
                if last_alert_date == TODAY:
                    # Already alerted today for this level -> just update side, NO Discord spam
                    print(f"{sym} {lvl} crossed again but already alerted today - SKIPPED")
                    sym_state[lvl] = {"side": cur_side, "last_alert_date": last_alert_date}
                else:
                    d = "🔼 CROSSED UP" if cur_side=="above" else "🔻 CROSSED DOWN"
                    send(f"{d} **{sym}** `{live:.2f}` crossed **{lvl}** `{price:.2f}`\n{bias} | Monthly Open `{m_open:.2f}` vs BC `{bc:.2f}` | Based on {prev_label} for {curr_label} | 1st test today")
                    sym_state[lvl] = {"side": cur_side, "last_alert_date": TODAY}
            else:
                # No cross, keep state
                sym_state[lvl] = {"side": cur_side, "last_alert_date": last_alert_date}
        state[sym] = {"watch": watch, "bias": bias, "monthly_open": m_open, "bc": bc, **{k:v for k,v in sym_state.items() if k in watch}}
        print(f"{sym}: {live:.2f} | {bias} | watching {watch}")
        time.sleep(0.5)
    except Exception as e:
        print(f"Error {sym}: {e}")

json.dump(state, open(STATE_FILE,"w"))
print("Done v6 - Once per day")
