import requests,datetime as D,os,queue,time,io,zipfile,pickle,sys,multiprocessing as mp,pandas as pd,numpy as np
M='JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split();NM={'NIFTY','BANKNIFTY','FINNIFTY','MIDCPNIFTY','SENSEX','BANKEX'}
def rd(b,z=True):
    if z:q=zipfile.ZipFile(io.BytesIO(b));b=q.read(q.namelist()[0])
    c=pd.read_csv(io.BytesIO(b),low_memory=False);c.columns=[x.strip() for x in c.columns];return c
def cut(c,d):
    if 'TckrSymb' in c:c=c[(c.FinInstrmTp=='IDO')&c.TckrSymb.isin(NM)];c=c[['TckrSymb','XpryDt','StrkPric','OptnTp','OpnPric','HghPric','LwPric','ClsPric','SttlmPric','TtlTradgVol','NewBrdLotQty','UndrlygPric']].copy()
    else:c=c[(c.INSTRUMENT=='OPTIDX')&c.SYMBOL.isin(NM)][['SYMBOL','EXPIRY_DT','STRIKE_PR','OPTION_TYP','OPEN','HIGH','LOW','CLOSE','SETTLE_PR','CONTRACTS']].copy();c['l_']=np.nan;c['u']=np.nan
    c.columns=['s','e','K','t','o','h','l','c','st','v','lot','u'];u={x:pd.to_datetime(x,dayfirst='-' in str(x) and str(x)[2]=='-',format='mixed') for x in c.e.unique()};c['e']=c.e.map(u);c=c[(c.e==pd.Timestamp(d))&(c.v>0)];return c.drop(columns='e')
def get(s,u):
    for t in range(3):
        try:
            r=s.get(u,timeout=60)
            if r.status_code==200 and len(r.content)>500 and not r.content[:20].lstrip().startswith(b'<'):return r.content
            if r.status_code==404:return None
        except Exception:pass
        time.sleep(1+t)
def one(d):
    f=f'ex/{d:%Y%m%d}'
    if os.path.exists(f):return
    s=requests.Session();s.headers.update({'User-Agent':'Mozilla/5.0','Referer':'https://www.bseindia.com/'});m=M[d.month-1];b='https://nsearchives.nseindia.com/content/';P=[]
    x=get(s,b+(f'fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip' if d>=D.date(2024,7,8) else f'historical/DERIVATIVES/{d.year}/{m}/fo{d.day:02d}{m}{d.year}bhav.csv.zip'))
    if x:P.append(cut(rd(x),d))
    if d>=D.date(2023,5,15):
        y=get(s,f'https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_{d:%Y%m%d}_F_0000.CSV')
        if y:
            try:P.append(cut(rd(y,False),d))
            except Exception as e:print(d,repr(e)[:80],flush=True)
    if x:pickle.dump(pd.concat(P),open(f,'wb'))
    else:print('miss',d,flush=True)
def safe(d):
    try:one(d)
    except Exception as e:print(d,repr(e)[:100],flush=True)
if __name__=='__main__':
    ds=[D.date(int(x[:4]),int(x[4:6]),int(x[6:])) for x in sorted(os.listdir('ix'),reverse=True) if x>='20160101' and len(x)==8]
    if len(sys.argv)>1:ds=ds[:int(sys.argv[1])]
    with mp.Pool(10) as P:P.map(safe,ds,4)
    print('done',flush=True)
