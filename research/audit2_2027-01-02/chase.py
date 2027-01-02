"""18:00: follow the trend. Add to the trade when, after a healthy pullback (stop raised), the market passes its old best again; all leave together when the structure breaks. On the trades the app itself took."""
import pickle,sys,numpy as np,collections;sys.path.insert(0,'/home/claude/cir')
import hunter as H
P=[p for t in('s1','s2') for p in pickle.load(open(f'rep3_{t}.pkl','rb'))[0]];Z={ix:np.load(ix+'.npz') for ix in('NIFTY','SENSEX')};S_={i:Z[i]['S'] for i in Z};O_={i:Z[i]['O'] for i in Z};C_={i:Z[i]['C'] for i in Z};K0={i:Z[i]['K0'] for i in Z};F={i:np.load(f'F_{i}.npy') for i in Z};D={i:{str(d):k for k,d in enumerate(Z[i]['day'])} for i in Z};T=H.Hunter.__new__(H.Hunter);R=[]
for p in P:
    ix=p['sym'];d=D[ix][p['day']];S=S_[ix][d];s=p['side'];j=int(round((p['K']-K0[ix][d])/(50 if ix=='NIFTY' else 100)));cp=0 if s>0 else 1;o=O_[ix][d,cp,j];c=C_[ix][d,cp,j];last=p['m'] # the minute of the sale
    def px(m):
        v=o[m] if np.isfinite(o[m]) else next((c[q] for q in range(m-1,-1,-1) if np.isfinite(c[q])),np.nan);return max(v,(F[ix][d,m-1]-p['K'])*s)
    i=p['b']*5+4;k=dict(side=s,S=p['S'],top=p['S'],a=p['a'],b=p['b'],m=i+1,stop=p['S']-s*p['dist']);adds=[];armed=None;out=last
    for m in range(i+1,min(last,324)):
        st,tp=k['stop'],k['top'];T.follow(k,S[:m+1],None);k['m']=m+1
        if (k['stop']-st)*s>0:armed=tp
        elif armed is not None and (S[m]-armed)*s>0:adds.append(m+1);armed=None
    R.append((p['day'],p['pnl'],[(p['px']-px(a)*1.0025)*p['q']-47.2-.00175*(p['px']+px(a))*p['q'] for a in adds if a<last]))
def show(n,f=1.):
    y=np.array([r[1]+f*sum(r[2][:n]) for r in R]);d=np.array([r[0] for r in R]);u,v=np.unique(d,return_inverse=True);e=np.cumsum(np.bincount(v,y));l=d>='2025';print(f'adds {n} size {f}: total',round(y.sum()),'before 2025',round(y[~l].sum()),'2025-26',round(y[l].sum()),'fall',round((np.maximum.accumulate(np.r_[0,e])[1:]-e).max()),'win %.0f'%(100*(y>0).mean()),'worst',round(y.min()),'| adds made',sum(len(r[2][:n]) for r in R),'of them won',sum(x>0 for r in R for x in r[2][:n]))
for n in(0,1,2,5):show(n)
show(1,.5)
