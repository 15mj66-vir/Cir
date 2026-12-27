"""Option and future closes from NSE's (2018 on) and BSE's (2024 on) daily files: five indices and thirty large shares, the four nearest expiries of an index, two of a share. One parquet a month."""
import io,sys,zipfile,datetime as D,requests,polars as pl,os,time
from concurrent.futures import ThreadPoolExecutor
MON="JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split();H={"User-Agent":"Mozilla/5.0","Referer":"https://www.bseindia.com/"};B="https://nsearchives.nseindia.com/content/"
IX=["NIFTY","BANKNIFTY","FINNIFTY","MIDCPNIFTY"];ST="RELIANCE HDFCBANK ICICIBANK INFY TCS SBIN AXISBANK KOTAKBANK LT ITC BHARTIARTL BAJFINANCE HINDUNILVR MARUTI SUNPHARMA TATASTEEL HCLTECH M&M NTPC TITAN ASIANPAINT ULTRACEMCO WIPRO ADANIENT JSWSTEEL HINDALCO POWERGRID ONGC COALINDIA TECHM".split()
def get(u):
    for k in range(5):
        try:
            r=requests.get(u,headers=H,timeout=40)
            if r.status_code==404: return None
            r.raise_for_status(); return r.content
        except Exception as e: err=e;time.sleep(2*k+1)
    raise err
def norm(b,new,names):
    q=pl.read_csv(b,infer_schema_length=0,truncate_ragged_lines=True)
    q=q.rename({c:c.strip() for c in q.columns})
    f=lambda c:pl.col(c).str.strip_chars().cast(pl.Float64,strict=False).fill_null(0)
    if new: q=q.select(s=pl.col("TckrSymb").str.strip_chars(),e=pl.col("XpryDt").str.strip_chars().str.to_date("%Y-%m-%d",strict=False),t=pl.col("OptnTp").fill_null("").str.strip_chars(),k=f("StrkPric"),c=f("ClsPric"),v=f("TtlTradgVol"),oi=f("OpnIntrst"),S=f("UndrlygPric"),lot=f("NewBrdLotQty"))
    else: q=q.select(s=pl.col("SYMBOL").str.strip_chars(),e=pl.col("EXPIRY_DT").str.strip_chars().str.to_titlecase().str.to_date("%d-%b-%Y",strict=False),t=pl.col("OPTION_TYP").str.strip_chars(),k=f("STRIKE_PR"),c=f("CLOSE"),v=f("CONTRACTS"),oi=f("OPEN_INT"),S=pl.lit(0.),lot=pl.lit(0.))
    q=q.filter(pl.col("s").is_in(names)).with_columns(cp=pl.when(pl.col("t")=="CE").then(1).when(pl.col("t")=="PE").then(-1).otherwise(0).cast(pl.Int8)).drop("t")
    w=q.select("s","e").unique().with_columns(r=pl.col("e").rank("ordinal").over("s")); mo=q.filter(pl.col("cp")==0).select("s","e").unique().with_columns(m=pl.lit(True))
    q=q.join(w,on=["s","e"]).join(mo,on=["s","e"],how="left").with_columns(pl.col("m").fill_null(False))
    return q.filter((pl.col("cp")==0)|((pl.col("c")>0)&((pl.col("v")>0)|(pl.col("oi")>0))&((pl.col("r")<=(pl.when(pl.col("s").is_in(ST)).then(2).otherwise(5)))|(pl.col("m")&(pl.col("e").rank("dense").over("s","m")<=2))))).drop("r")
def one(d):
    out=[]
    new=d>=D.date(2024,7,8);u=f"{B}fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip" if new else f"{B}historical/DERIVATIVES/{d.year}/{MON[d.month-1]}/fo{d.day:02d}{MON[d.month-1]}{d.year}bhav.csv.zip"
    b=get(u)
    if b: z=zipfile.ZipFile(io.BytesIO(b));out.append(norm(z.read(z.namelist()[0]),new,IX+ST))
    if d>=D.date(2024,1,1):
        try:
            b=get(f"https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_{d:%Y%m%d}_F_0000.CSV")
            if b and b[:200].count(b",")>5: out.append(norm(b,True,["SENSEX","BANKEX"]).select(out[0].columns if out else pl.all()))
        except Exception as e: print(d,"BSE",repr(e)[:80],flush=True)
    return pl.concat(out).with_columns(d=pl.lit(d)) if out else None
y0,y1=int(sys.argv[1]),int(sys.argv[2]);m=D.date(y0,1,1)
while m.year<=y1:
    n=(m.replace(day=28)+D.timedelta(5)).replace(day=1);f=f"fo/{m:%Y%m}.parquet"
    if not os.path.exists(f) and m<D.date(2026,12,28):
        L=[m+D.timedelta(i) for i in range((n-m).days) if (m+D.timedelta(i)).weekday()<5 and m+D.timedelta(i)<=D.date(2026,12,24)]
        with ThreadPoolExecutor(5) as p: O=[]; [O.append(r.result()) for r in [p.submit(one,d) for d in L]]
        O=[o for o in O if o is not None]
        if O: q=pl.concat(O);q.write_parquet(f);print(f,len(O),len(q),flush=True)
    m=n
