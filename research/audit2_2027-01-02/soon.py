from patient import b,rp,VG
import numpy as np
T=b(VG,5000.);rp('patient, now',T)
for c in(.1,.2,.35,.5):rp(f'loss cut at {5000*c:.0f}',b(VG,5000.,2,4,c))
rp('next candle behind entry',b(VG,5000.,1))
import quick_ as Q3
y=np.array([t[4] for t in T]);d=np.array([t[0] for t in T]).astype(str);u,v=np.unique(d,return_inverse=True);s=np.bincount(v,y);e=np.cumsum(s);p=np.maximum.accumulate(np.r_[0,e])[1:];k=int((p-e).argmax());i=int(np.where(e[:k+1]==p[k])[0][0]) if p[k]>0 else 0;q=(d>u[i])&(d<=u[k]);print('deepest fall',round((p-e).max()),'from',u[i],'to',u[k],'trades',q.sum(),'lost',(y[q]<=0).sum(),'avg loss',round(y[q][y[q]<=0].mean()),'biggest',round(y[q].min()))
