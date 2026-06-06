import streamlit as st
import pandas as pd
import requests
import pytz
from ta.volatility import BollingerBands

# ================= UI =================
st.set_page_config(layout="wide")
st.title("📊 Bollinger Breakout Backtester (FINAL CORRECT LOGIC)")

IST = pytz.timezone("Asia/Kolkata")

# ================= INPUTS =================
timeframe = st.selectbox("Timeframe", ["5m","15m","30m","1h","2h","4h"])

duration = st.selectbox("Duration", ["1 Day","1 Week","2 Week","1 Month","2 Month","3 Month"])

rr = st.selectbox("Risk Reward", ["1:1","1:1.5","1:2","1:2.5","1:3","1:4","1:5","1:6"])
rr_value = float(rr.split(":")[1])

coin_set = st.selectbox("Coins", ["Top10","Top50","Top100","Top200","Top400"])


# ================= COINS =================
def get_coins(level):
    base = ["BTCUSDT","ETHUSDT","BNBUSDT","XRPUSDT","SOLUSDT",
            "DOGEUSDT","ADAUSDT","TRXUSDT","AVAXUSDT","LINKUSDT"]

    if level == "Top10":
        return base
    elif level == "Top50":
        return base * 5
    elif level == "Top100":
        return base * 10
    elif level == "Top200":
        return base * 20
    else:
        return base * 40

COINS = get_coins(coin_set)


# ================= TIME LIMIT =================
def get_limit(tf, duration):
    tf_map = {"5m":5,"15m":15,"30m":30,"1h":60,"2h":120,"4h":240}
    dur_map = {
        "1 Day":1,"1 Week":7,"2 Week":14,
        "1 Month":30,"2 Month":60,"3 Month":90
    }

    return min(int((dur_map[duration]*24*60)/tf_map[tf]), 1000)


# ================= DATA =================
def get_data(symbol, interval, limit):
    url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
    data = requests.get(url).json()

    df = pd.DataFrame(data, columns=[
        "time","open","high","low","close","volume",
        "c1","c2","c3","c4","c5","c6"
    ])

    df["time"] = pd.to_datetime(df["time"], unit="ms")

    for col in ["open","high","low","close"]:
        df[col] = df[col].astype(float)

    return df


# ================= BACKTEST =================
def backtest(df, rr_ratio, symbol):

    bb = BollingerBands(df["close"], window=20, window_dev=2)
    df["upper"] = bb.bollinger_hband()
    df["lower"] = bb.bollinger_lband()

    df = df.dropna().reset_index(drop=True)

    trades = []
    i = 20

    while i < len(df) - 10:

        c = df.iloc[i]

        # ================= BUY SETUP (LOWER BREAK OUTSIDE) =================
        buy_setup = (
            c["open"] < c["lower"] and
            c["high"] < c["lower"] and
            c["low"] < c["lower"] and
            c["close"] < c["lower"]
        )

        # ================= SELL SETUP (UPPER BREAK OUTSIDE) =================
        sell_setup = (
            c["open"] > c["upper"] and
            c["high"] > c["upper"] and
            c["low"] > c["upper"] and
            c["close"] > c["upper"]
        )

        if not buy_setup and not sell_setup:
            i += 1
            continue

        setup_high = c["high"]
        setup_low = c["low"]
        setup_time = c["time"]

        j = i + 1

        while j < len(df):

            candle = df.iloc[j]

            # ================= BUY TRADE =================
            if buy_setup:

                # REJECT RULE
                if candle["low"] < setup_low:
                    i = j
                    break

                if candle["close"] > setup_high:

                    entry = candle["close"]
                    sl = setup_low
                    tp = entry + (entry - sl) * rr_ratio

                    result = "BE"

                    for k in range(j+1, len(df)):

                        f = df.iloc[k]

                        if f["high"] >= tp:
                            result = "WIN"
                            exit_price = tp
                            exit_time = f["time"]
                            break

                        if f["low"] <= sl:
                            result = "LOSS"
                            exit_price = sl
                            exit_time = f["time"]
                            break
                    else:
                        exit_price = df.iloc[-1]["close"]
                        exit_time = df.iloc[-1]["time"]

                    trades.append({
                        "Symbol": symbol,
                        "Type": "BUY",
                        "Setup Time (IST)": setup_time.tz_localize("UTC").tz_convert(IST),
                        "Entry Time (IST)": candle["time"].tz_localize("UTC").tz_convert(IST),
                        "Exit Time (IST)": exit_time.tz_localize("UTC").tz_convert(IST),
                        "Entry": entry,
                        "SL": sl,
                        "TP": tp,
                        "Exit": exit_price,
                        "Result": result
                    })

                    i = j
                    break

            # ================= SELL TRADE =================
            if sell_setup:

                # REJECT RULE
                if candle["high"] > setup_high:
                    i = j
                    break

                if candle["close"] < setup_low:

                    entry = candle["close"]
                    sl = setup_high
                    tp = entry - (sl - entry) * rr_ratio

                    result = "BE"

                    for k in range(j+1, len(df)):

                        f = df.iloc[k]

                        if f["low"] <= tp:
                            result = "WIN"
                            exit_price = tp
                            exit_time = f["time"]
                            break

                        if f["high"] >= sl:
                            result = "LOSS"
                            exit_price = sl
                            exit_time = f["time"]
                            break
                    else:
                        exit_price = df.iloc[-1]["close"]
                        exit_time = df.iloc[-1]["time"]

                    trades.append({
                        "Symbol": symbol,
                        "Type": "SELL",
                        "Setup Time (IST)": setup_time.tz_localize("UTC").tz_convert(IST),
                        "Entry Time (IST)": candle["time"].tz_localize("UTC").tz_convert(IST),
                        "Exit Time (IST)": exit_time.tz_localize("UTC").tz_convert(IST),
                        "Entry": entry,
                        "SL": sl,
                        "TP": tp,
                        "Exit": exit_price,
                        "Result": result
                    })

                    i = j
                    break

            j += 1

        i += 1

    return trades


# ================= RUN =================
if st.button("🚀 Run Backtest"):

    all_trades = []

    limit = get_limit(timeframe, duration)

    for coin in COINS:

        df = get_data(coin, timeframe, limit)
        trades = backtest(df, rr_value, coin)
        all_trades.extend(trades)

    # ================= REPORT =================
    if all_trades:

        report = pd.DataFrame(all_trades)

        st.subheader("📊 FINAL TRADE REPORT")

        st.dataframe(report, use_container_width=True)

        wins = len(report[report["Result"]=="WIN"])
        losses = len(report[report["Result"]=="LOSS"])
        total = len(report)

        st.metric("Total Trades", total)
        st.metric("Wins", wins)
        st.metric("Losses", losses)
        st.metric("Win Rate %", f"{(wins/total)*100:.2f}")

    else:
        st.error("No trades found")