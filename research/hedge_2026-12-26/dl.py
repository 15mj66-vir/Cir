"""NIFTY and BANKNIFTY futures and options closes from NSE's daily files, 2018-01 to today. One small npz-ready pickle per year."""
import csv,io,zipfile,datetime as D,requests,pickle,sys,os
from concurrent.futures import ThreadPoolExecutor
MON="JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split();H={"User-Agent":"Mozilla/5.0"};B="https://nsearchives.nseindia.com/content/"
def one(d):
    new=d>=D.date(2024,7,8); u=f"{B}fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip" if new else f"{B}historical/DERIVATIVES/{d.year}/{MON[d.month-1]}/fo{d.day:02d}{MON[d.month-1]}{d.year}bhav.csv.zip"
    for k in range(4):
        try:
            r=requests.get(u,headers=H,timeout=30)
            if r.status_code==404: return d,None
            r.raise_for_status();z=zipfile.ZipFile(io.BytesIO(r.content));R=[]
            for x in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]))):
                s=x["TckrSymb"] if new else x["SYMBOL"]
                if s not in("NIFTY","BANKNIFTY"): continue
                if new: t=x["OptnTp"].strip();e=x["XpryDt"];k_=float(x["StrkPric"] or 0);c=float(x["ClsPric"] or 0);v=float(x["TtlTradgVol"] or 0);S=float(x["UndrlygPric"] or 0);st=float(x["SttlmPric"] or 0)
                else: t=x["OPTION_TYP"].strip();e=D.datetime.strptime(x["EXPIRY_DT"].title(),"%d-%b-%Y").date().isoformat();k_=float(x["STRIKE_PR"]);c=float(x["CLOSE"]);v=float(x["CONTRACTS"]);S=0;st=float(x["SETTLE_PR"])
                R.append((s,e,0 if t not in("CE","PE") else 1 if t=="CE" else -1,k_,c,v,S,st))
            return d,R
        except Exception as e: err=e
    return d,"ERR "+repr(err)
y=int(sys.argv[1]);d=D.date(y,1,1);L=[]
while d.year==y and d<=D.date(2026,12,24):
    if d.weekday()<5: L.append(d)
    d+=D.timedelta(1)
with ThreadPoolExecutor(6) as p: O=dict(p.map(one,L))
print(y,sum(isinstance(v,list) for v in O.values()),[(str(k),v) for k,v in O.items() if isinstance(v,str)][:5],flush=True)
pickle.dump({k:v for k,v in O.items() if isinstance(v,list)},open(f"{y}.pkl","wb"))
