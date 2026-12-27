"""Daily closes from Yahoo. USD/INR comes from FRED DEXINUS instead: Yahoo rows are one day late."""

import yfinance as yf, pandas as pd

s = {
    "NIFTY": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "GOLD_USD": "GC=F",
    "USDINR": "INR=X",
    "INDIAVIX": "^INDIAVIX",
    "SENSEX": "^BSESN",
    "SILVER_USD": "SI=F",
    "CRUDE_USD": "CL=F",
    "SP500": "^GSPC",
    "GOLDBEES": "GOLDBEES.NS",
    "FINNIFTY": "NIFTY_FIN_SERVICE.NS",
}
for a in (False,):
    d = yf.download(
        list(s.values()), start="2010-01-01", end="2026-12-26", auto_adjust=False, progress=False
    )
c = d["Close"].rename(columns={v: k for k, v in s.items()})
c.to_csv("raw_close.csv")
print(c.count())
print(c.tail(6).T)
print(c.apply(lambda x: x.first_valid_index()))
for n in ("NIFTY", "BANKNIFTY"):
    pd.DataFrame({f: d[f][s[n]] for f in ("Open", "High", "Low", "Close")}).dropna().to_csv(
        n + "_ohlc.csv"
    )
import urllib.request

urllib.request.urlretrieve(
    "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXINUS&cosd=2010-01-01", "fred.csv"
)
