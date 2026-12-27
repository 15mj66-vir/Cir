"""The ten parameters on every NSE session 2018-26, as they stood after the close of day t plus America's close of that night. GIFT Nifty has no free history: the real opening of t+1 stands in for it (the best GIFT could do)."""
import sys,json,pickle,time,datetime as dt,numpy as np
R='/home/claude/cir';sys.path[:0]=[R]
import envir as V,rank,data as DD
t0=time.time();z=np.load('panel.npz')
class H:pass
H=H();H.names=list(map(str,z['n']));H.days=list(map(str,z['d']));H.X=z['x'];C,T,U,B,RS=rank.cross(H);kk=U.any(1);N=[s for s,k in zip(H.names,kk) if k];SEC=json.load(open(R+'/sector.json'))
I=V.inner(C[kk],U[kk],np.nan_to_num(H.X[5][kk]).astype(float),[SEC.get(s) for s in N]);n=len(H.days);print('inner',round(time.time()-t0),flush=True)
do=np.array([dt.date.fromisoformat(d).toordinal() for d in H.days])
def ser(y):
    ds,o,h,l,c,v,*_=DD.daily(y,'12y');return np.array([d.toordinal() for d in ds]),o,h,l,c
def on(x):
    ix=np.searchsorted(x[0],do,'right')-1;return [np.where(ix>=0,a[np.maximum(ix,0)],np.nan) for a in x[1:]],x[0][np.maximum(ix,0)]==do
W={};raw={}
for y in V.WORLD:
    try:a=ser(y);W[y]=(a[0],a[4]);raw[y]=a
    except Exception as e:print('no',y,e)
nf,okd=on(ser('^NSEI'));bn,_=on(ser('^NSEBANK'));vx,_=on(ser('^INDIAVIX'));print('world',len(W),'nifty days matched',okd.mean(),flush=True)
S0=next(i for i,d in enumerate(H.days) if d>='2017-06-01');OUT=[]
sl=lambda k,t:{q:(v[max(0,t-429):t+1] if not isinstance(v,dict) else {a:b[max(0,t-429):t+1] for a,b in v.items()}) for q,v in k.items()}
g=raw['^GSPC']
for t in range(max(S0,300),n-1):
    a=max(0,t-429);k=int(np.searchsorted(g[0],do[t+1]))-1;lead=100*(nf[0][t+1]/nf[3][t]-1)
    F=dict(nf=[x[a:t+1] for x in nf],bn=[x[a:t+1] for x in bn],vix=vx[3][a:t+1],w=W,day=int(do[t+1]),uspos=float((g[4][k]-g[3][k])/max(g[2][k]-g[3][k],1e-9)),gift=dict(lead=float(lead),by='GIFT Nifty'),**{'in':sl(I,t)})
    r=V.read(F);OUT.append((t,{k:(v and v['sc']) for k,v in r.items()},{k:(v and {a:b for a,b in v['x'].items() if a!='rows'}) for k,v in r.items()},F.get('_err')))
pickle.dump(dict(days=H.days,nf=nf,vix=vx[3],out=OUT,ew=I['ew'],okd=okd),open('hist.pkl','wb'));print('done',len(OUT),round(time.time()-t0),OUT[-1])
