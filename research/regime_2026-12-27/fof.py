"""What an option desk looks at, for every F&O name on every day from NSE's own closing file: premium against past movement, the move the market expects, days left, open interest, trading, call-put balance, max pain."""
import sys,zipfile,pickle,datetime as dt,numpy as np,pandas as pd,warnings
from multiprocessing import Pool
warnings.filterwarnings('ignore')
sys.path[:0]=['/home/claude/cir'];import train as TR,opt as OP
def one(d):
    try:z=zipfile.ZipFile(f'fo/{d}.zip')
    except Exception:return d,{}
    x=pd.read_csv(z.open(z.namelist()[0]),usecols=['TckrSymb','XpryDt','StrkPric','OptnTp','ClsPric','UndrlygPric','OpnIntrst','TtlTradgVol','NewBrdLotQty','FinInstrmTp']);x=x[x.OptnTp.isin(['CE','PE'])];D=dt.date.fromisoformat(d);out={}
    for s,g in x.groupby('TckrSymb'):
        for k,e in enumerate(sorted(g.XpryDt.unique())[:3]):
            q=g[g.XpryDt==e];S=float(q.UndrlygPric.iloc[0]);n=(dt.date.fromisoformat(e)-D).days
            if n<1 or not S>0:continue
            c,p=q[(q.OptnTp=='CE')&(q.TtlTradgVol>0)].set_index('StrkPric'),q[(q.OptnTp=='PE')&(q.TtlTradgVol>0)].set_index('StrkPric');K=sorted(set(c.index)&set(p.index),key=lambda y:abs(y-S))
            if not K or abs(K[0]/S-1)>.03:continue
            a=K[0];v=[OP.iv(float(m.ClsPric[a]),S,a,n/365,w) for m,w in((c,1),(p,-1))];v=[y for y in v if y]
            if not v:continue
            lot=float(q.NewBrdLotQty.iloc[0]);near=q[(q.StrkPric/S-1).abs()<.05];co,po=q[q.OptnTp=='CE'].OpnIntrst.sum(),q[q.OptnTp=='PE'].OpnIntrst.sum();ks=q.StrkPric.unique();O=q.groupby(['StrkPric','OptnTp']).OpnIntrst.sum().unstack(fill_value=0);A,Bk=O.index.values,O;ce,pe=O.get('CE',0).values,O.get('PE',0).values;pain=A[np.argmin([(ce*np.maximum(0,z-A)).sum()+(pe*np.maximum(0,A-z)).sum() for z in A])]
            out[s,k]=dict(e=e,n=n,S=S,iv=float(np.mean(v)),sd=float(c.ClsPric[a]+p.ClsPric[a])/S,oi=float(near.OpnIntrst.sum()/lot),vol=float(near.TtlTradgVol.sum()),pcr=float(po/max(co,1)),pain=float(pain/S-1),cw=float(A[np.argmax(ce)]/S-1),pw=float(A[np.argmax(pe)]/S-1))
    return d,out
if __name__=='__main__':
    with Pool(2) as p:R=dict(p.imap_unordered(one,TR.DAYS,4))
    pickle.dump(R,open('fof.pkl','wb'));print(len(R),sum(map(len,R.values())))
