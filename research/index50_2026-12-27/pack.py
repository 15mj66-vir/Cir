# every session as fixed strikes: per index one npz of arrays [day][strike slot][cp][minute]
import tarfile,gzip,orjson,numpy as np,sys,pickle
from multiprocessing import Pool
W=375
def day(a):
    name,raw=a; j=orjson.loads(gzip.decompress(raw)); D={}
    for k,s in j['series'].items():
        if not s or not s.get('timestamp'): continue
        cp=0 if k.endswith('CALL') else 1; t=np.array(s['timestamp'],float)+19800; dd=(t//86400).astype(int); m=((t%86400)//60).astype(int)-555
        A={q:np.array(s[q],float) for q in ('strike','spot','open','high','low','close','volume','oi','iv')}
        for d in np.unique(dd):
            g=(dd==d)&(m>=0)&(m<W)&(A['close']>0)&(A['strike']>0)&(A['spot']>0)
            if not g.any(): continue
            x=D.setdefault(int(d),dict(S=np.full(W,np.nan),C={},iv=np.full((2,W),np.nan)))
            x['S'][m[g]]=A['spot'][g]
            if k.startswith('ATM_'): x['iv'][cp,m[g]]=A['iv'][g]
            for K in np.unique(A['strike'][g]):
                h=g&(A['strike']==K); c=x['C'].setdefault((K,cp),np.full((6,W),np.nan,np.float32)); c[:,m[h]]=np.stack([A[q][h] for q in ('open','high','low','close','volume','oi')])
    return j['index'],D
def main():
    R={}
    for y in range(2021,2027):
        t=tarfile.open(f'dl/dhan_rolling_{y}.tar'); L=[(m.name,t.extractfile(m).read()) for m in t.getmembers() if m.isfile() and m.name.endswith('.gz')]
        with Pool(2) as p:
            for ix,D in p.imap_unordered(day,L,8):
                for d,x in D.items():
                    o=R.setdefault(ix,{}).get(d)
                    if o is None or np.isfinite(x['S']).sum()>np.isfinite(o['S']).sum(): R[ix][d]=x
        print(y,{k:len(v) for k,v in R.items()},flush=True)
    pickle.dump(R,open('opt.pkl','wb'),4)
    for ix,D in R.items():
        import datetime as dt
        k=sorted(D); print(ix,len(k),dt.date(1970,1,1)+dt.timedelta(k[0]),dt.date(1970,1,1)+dt.timedelta(k[-1]),'minutes',np.median([np.isfinite(D[x]['S']).sum() for x in k]),'contracts',np.median([len(D[x]['C']) for x in k]),'short days',sum(np.isfinite(D[x]['S']).sum()<350 for x in k))
main()
