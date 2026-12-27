"""Index F&O rows from NSE's public daily bhavcopy -> one parquet per year. Resumable, 3 workers."""

import io, zipfile, datetime as dt, subprocess, pandas as pd, os, sys, time
from concurrent.futures import ThreadPoolExecutor

B = "https://nsearchives.nseindia.com/content/"
SY = {"NIFTY", "BANKNIFTY", "FINNIFTY"}
days = [
    d
    for d in pd.read_csv("raw_close.csv", index_col=0, parse_dates=True)["NIFTY"].dropna().index
    if d >= pd.Timestamp("2016-01-01")
]


def url(d):
    if d >= pd.Timestamp("2024-07-08"):
        return B + f"fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
    m = d.strftime("%b").upper()
    return B + f"historical/DERIVATIVES/{d.year}/{m}/fo{d:%d}{m}{d.year}bhav.csv.zip"


def get(d):
    out = f"fo/{d:%Y%m%d}.pkl"
    if os.path.exists(out):
        return 1
    for k in range(4):
        r = subprocess.run(
            ["curl", "-sS", "-f", "-m", "40", "-A", "Mozilla/5.0", url(d)], capture_output=True
        )
        if r.returncode == 0:
            try:
                z = zipfile.ZipFile(io.BytesIO(r.stdout))
                x = pd.read_csv(z.open(z.namelist()[0]))
                break
            except Exception as e:
                pass
        time.sleep(1 + 2 * k)
    else:
        print("MISS", d.date(), r.stderr[-80:], flush=True)
        return 0
    if "TckrSymb" in x:
        x = x[x.TckrSymb.isin(SY) & x.FinInstrmTp.isin(["IDO", "IDF"])]
        y = pd.DataFrame(
            dict(
                sym=x.TckrSymb,
                exp=pd.to_datetime(x.XpryDt),
                k=x.StrkPric.fillna(0),
                t=x.OptnTp.fillna("XX"),
                o=x.OpnPric,
                h=x.HghPric,
                l=x.LwPric,
                c=x.ClsPric,
                s=x.SttlmPric,
                vol=x.TtlTradgVol,
                oi=x.OpnIntrst,
                lot=x.NewBrdLotQty,
            )
        )
    else:
        x = x[x.SYMBOL.isin(SY) & x.INSTRUMENT.isin(["OPTIDX", "FUTIDX"])]
        y = pd.DataFrame(
            dict(
                sym=x.SYMBOL,
                exp=pd.to_datetime(x.EXPIRY_DT, format="%d-%b-%Y"),
                k=x.STRIKE_PR,
                t=x.OPTION_TYP,
                o=x.OPEN,
                h=x.HIGH,
                l=x.LOW,
                c=x.CLOSE,
                s=x.SETTLE_PR,
                vol=x.CONTRACTS,
                oi=x.OPEN_INT,
                lot=float("nan"),
            )
        )
        v = x.VAL_INLAKH * 1e5 / x.CONTRACTS.where(x.CONTRACTS > 0)
        f = y.t == "XX"
        y.loc[f, "lot"] = (v / ((x.HIGH + x.LOW) / 2))[f]  # lot implied by futures turnover
    y["d"] = d
    y[(y.vol > 0) | (y.oi > 0) | (y.t == "XX")].to_pickle(out)
    return 1


with ThreadPoolExecutor(3) as p:
    n = sum(p.map(get, days))
print("DONE", n, len(days))
