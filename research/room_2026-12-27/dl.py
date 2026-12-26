import sys,io,csv,zipfile,time,datetime as dt,concurrent.futures as cf,os,pickle
sys.path[:0]=['/home/claude/15mj66-vir/cir','.']
import requests,data as D
MON="JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
def one(d):
    p=f"raw/{d}.pkl"
    if os.path.exists(p): return 1
    new=d>=dt.date(2024,7,8)
    u=f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip" if new else f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{d.year}/{MON[d.month-1]}/cm{d.day:02d}{MON[d.month-1]}{d.year}bhav.csv.zip"
    for k in range(4):
        try:
            r=requests.get(u,headers=D.H,timeout=30)
            if r.status_code==404: return 0
            r.raise_for_status(); z=zipfile.ZipFile(io.BytesIO(r.content)); R=csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]),errors="replace")); o={}
            for x in R:
                s,se,i=(x["TckrSymb"],x["SctySrs"],x["ISIN"]) if new else (x["SYMBOL"],x["SERIES"],x["ISIN"])
                if se.strip() in("EQ","BE") and i.startswith(("INE","IN9")):
                    v=[float(x[a]) for a in (("OpnPric","HghPric","LwPric","ClsPric","TtlTradgVol","TtlTrfVal") if new else ("OPEN","HIGH","LOW","CLOSE","TOTTRDQTY","TOTTRDVAL"))]
                    if v[3]>0 and v[5]>1e6: o[s.strip()]=(i,v)
            pickle.dump(o,open(p,"wb")); return 1
        except Exception as e: err=e; time.sleep(1.5*(k+1))
    print("fail",d,err); return -1
os.makedirs("raw",exist_ok=True)
a=dt.date(2016,1,1);b=dt.date(2026,12,24);L=[a+dt.timedelta(i) for i in range((b-a).days+1)];L=[d for d in L if d.weekday()<5]
t=time.time()
with cf.ThreadPoolExecutor(10) as ex: r=list(ex.map(one,L))
print(len(L),r.count(1),r.count(0),r.count(-1),time.time()-t)
