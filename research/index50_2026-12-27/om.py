import sys,pickle,json,numpy as np;sys.path.insert(0,'/home/claude/cir')
import omom as O,plays as PL,datetime as dt
R0=pickle.load(open('opt.pkl','rb'))['NIFTY'];R,H,days,prem={}, {k:[] for k in('r3_5','r5_5')},[],[];PR,PF,PT,mem={},{},{},(None,None);import time;t0=time.time()
for n,d in enumerate(sorted(R0)):
    x=R0[d];
    if np.isfinite(x['S']).sum()<=300:continue
    mid=np.nanmedian(x['S']);ks=sorted(k for k in x['C'] if abs(k[0]-mid)<=600)
    K=np.array([k[0] for k in ks],np.float32);cp=np.array([1 if k[1]==0 else -1 for k in ks],np.int8);C=np.stack([x['C'][k][3] for k in ks]);OI=np.stack([np.where(x['C'][k][5]>0,x['C'][k][5],np.nan) for k in ks]);V=np.nansum([np.nan_to_num(x['C'][k][4]) for k in ks],0);iv=np.nan_to_num(x['iv']).mean(0)
    z,g=O.prepare((dt.date(1970,1,1)+dt.timedelta(d)).isoformat(),K,cp,C,x['S'].astype(np.float32),V.astype(np.float32),OI,iv.astype(np.float32));L=[z]
    try:
        mem=PL.collect((*z[:6],g),PR,PF,PT,mem)
        for k,v in O.trades(L).items():R.setdefault(k,[]).extend(v)
        for k in H:H[k].append(O.whole(L,k))
    except Exception as e:print(z[0],type(e).__name__,e);continue
    days.append((z[0],));q=O.pick(K,cp,z[4][60],1,0)
    if q is not None and np.isfinite(z[3][q][60]):prem.append(float(z[3][q][60]))
    if n%200==0:print(n,round(time.time()-t0),flush=True)
g=O.result(R,H,days,prem,PR,PF,PT)
def pl(x):
    if isinstance(x,dict):return {str(k):pl(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [pl(v) for v in x]
    return x.item() if isinstance(x,np.generic) else x
json.dump(pl(g),open('omom_res.json','w'),ensure_ascii=False);print('done',g['days'],g['tried'],len(g['ok']),g['best'],g['own'])
