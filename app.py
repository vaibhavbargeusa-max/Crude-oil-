import streamlit as st
from kiteconnect import KiteConnect
from datetime import datetime
import pandas as pd

st.set_page_config(page_title="MCX Crude Oil Analyzer", page_icon="🛢️", layout="wide")

st.title("🛢️ MCX Crude Oil Options Analyzer")
st.caption("Live-data dashboard scaffold • Analysis only • No order placement")

st.warning(
    "Safety mode: this starter app does not invent spot prices, Greeks, IV velocity, "
    "probabilities, or trade levels. If required live inputs are unavailable, it will show "
    "`LIVE DATA NOT AVAILABLE — NO TRADE`."
)

def get_secret(name):
    try:
        return st.secrets[name]
    except Exception:
        return None

api_key = get_secret("KITE_API_KEY")
api_secret = get_secret("KITE_API_SECRET")

if not api_key or not api_secret:
    st.error("Kite API credentials are not configured in Streamlit Secrets.")
    st.markdown(
        "After deploying, open **App → Settings → Secrets** and add the two values "
        "shown in the README. Never put credentials in GitHub files or chat."
    )
    st.code('KITE_API_KEY = "your_api_key"\nKITE_API_SECRET = "your_api_secret"', language="toml")
    st.stop()

kite = KiteConnect(api_key=api_key)

# Kite redirects back to this app with ?request_token=...
params = st.query_params
request_token = params.get("request_token")

if "kite_access_token" not in st.session_state and request_token:
    try:
        data = kite.generate_session(request_token, api_secret=api_secret)
        st.session_state["kite_access_token"] = data["access_token"]
        st.query_params.clear()
        st.success("Zerodha login successful.")
        st.rerun()
    except Exception as exc:
        st.error(f"Login exchange failed: {exc}")

if "kite_access_token" not in st.session_state:
    st.info("Connect your Zerodha account to load live quotes.")
    st.link_button("Login with Zerodha", kite.login_url(), use_container_width=True)
    st.caption(
        "The login session may need to be renewed according to Kite Connect's daily "
        "authentication rules."
    )
    st.stop()

kite.set_access_token(st.session_state["kite_access_token"])

col1, col2 = st.columns([3, 1])
with col1:
    st.subheader("Connection")
    st.success("Zerodha Kite session connected")
with col2:
    if st.button("Disconnect", use_container_width=True):
        st.session_state.pop("kite_access_token", None)
        st.rerun()

@st.cache_data(ttl=300, show_spinner=False)
def load_mcx_instruments():
    return pd.DataFrame(kite.instruments("MCX"))

try:
    instruments = load_mcx_instruments()
except Exception as exc:
    st.error(f"Could not load MCX instruments: {exc}")
    st.markdown("**LIVE DATA NOT AVAILABLE — NO TRADE**")
    st.stop()

if instruments.empty:
    st.error("MCX instrument list is empty.")
    st.markdown("**LIVE DATA NOT AVAILABLE — NO TRADE**")
    st.stop()

crude = instruments[instruments["name"].astype(str).str.upper().eq("CRUDEOIL")].copy()
futures = crude[crude["instrument_type"].astype(str).str.upper().eq("FUT")].copy()
options = crude[crude["instrument_type"].astype(str).str.upper().isin(["CE", "PE"])].copy()

st.subheader("Instrument availability")
a, b, c = st.columns(3)
a.metric("MCX Crude Oil instruments", f"{len(crude)}")
b.metric("Futures contracts", f"{len(futures)}")
c.metric("Options contracts", f"{len(options)}")

if futures.empty:
    st.error("No CRUDEOIL futures contract found in the MCX instrument list.")
    st.markdown("**LIVE DATA NOT AVAILABLE — NO TRADE**")
    st.stop()

futures["expiry"] = pd.to_datetime(futures["expiry"], errors="coerce")
today = pd.Timestamp.now(tz="Asia/Kolkata").date()
valid_fut = futures[futures["expiry"].dt.date >= today].sort_values("expiry")
if valid_fut.empty:
    st.error("No unexpired Crude Oil futures contract found.")
    st.markdown("**LIVE DATA NOT AVAILABLE — NO TRADE**")
    st.stop()

front = valid_fut.iloc[0]
future_symbol = f"MCX:{front['tradingsymbol']}"

try:
    q = kite.quote([future_symbol]).get(future_symbol)
except Exception as exc:
    q = None
    st.error(f"Live quote request failed: {exc}")

if not q:
    st.error("No live quote returned for the nearest Crude Oil futures contract.")
    st.markdown("**LIVE DATA NOT AVAILABLE — NO TRADE**")
    st.stop()

last_price = q.get("last_price")
ohlc = q.get("ohlc") or {}
prev_close = ohlc.get("close")
day_open = ohlc.get("open")
ts = q.get("timestamp") or q.get("last_trade_time")

st.subheader("Nearest Crude Oil futures quote")
x, y, z = st.columns(3)
x.metric("Futures LTP (not spot)", f"₹{last_price:,.2f}" if last_price else "Unavailable")
y.metric("Previous close", f"₹{prev_close:,.2f}" if prev_close else "Unavailable")
z.metric("Today's open", f"₹{day_open:,.2f}" if day_open else "Unavailable")
st.caption(f"Contract: {front['tradingsymbol']} • Expiry: {front['expiry'].date()} • Quote time: {ts or 'Not supplied'}")

if prev_close and day_open:
    gap_pct = (day_open - prev_close) / prev_close * 100
    st.metric("Futures opening gap", f"{gap_pct:+.2f}%")
else:
    gap_pct = None
    st.info("Opening gap cannot be calculated because open or previous close is missing.")

st.divider()
st.subheader("Options availability")
if options.empty:
    st.warning("No CRUDEOIL CE/PE contracts found in the MCX instrument list.")
else:
    options["expiry"] = pd.to_datetime(options["expiry"], errors="coerce")
    valid_opt = options[options["expiry"].dt.date >= today].sort_values("expiry")
    if valid_opt.empty:
        st.warning("No unexpired Crude Oil options contracts found.")
    else:
        nearest_expiry = valid_opt["expiry"].min()
        exp_opts = valid_opt[valid_opt["expiry"].eq(nearest_expiry)].copy()
        st.write(f"Nearest listed option expiry: **{nearest_expiry.date()}**")
        st.write(f"Contracts listed for this expiry: **{len(exp_opts)}**")
        st.dataframe(
            exp_opts[["tradingsymbol", "instrument_type", "strike", "lot_size", "expiry"]]
            .sort_values(["strike", "instrument_type"]),
            use_container_width=True,
            hide_index=True
        )

st.divider()
st.subheader("Trade decision")
st.error("LIVE DATA NOT AVAILABLE — NO TRADE")
st.write(
    "This starter version intentionally does not issue a buy signal. A reliable crude "
    "spot feed, option-chain quotes, repeated snapshots for IV/OI velocity, and validated "
    "risk calculations must be confirmed before enabling recommendations."
)
st.caption("Max lots: 1 • Product: NRML • Intended order type: MARKET • Order placement is disabled.")
