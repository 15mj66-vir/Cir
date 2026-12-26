"""Honest odds of >20% in the next year for simple groups, and for 3 years. Point in time, dead shares counted."""
import pickle,numpy as np
from sim import *
rows=pickle.load(open(W+'mb.pkl','rb'));yr=lambda t:int(DS[t][:4])
nm=['g21','g63','g126','g12_1','g500','vol','dw','s200','sl','ath','hh','pos12','to','surge','r14','fno','rv'];ix={n:k for k,n in enumerate(nm)}
rk=lambda v:np.argsort(np.argsort(np.where(np.isnan(v),-9e9,v)))/max(1,len(v)-1)
def rules(F):
    f=lambda n:F[:,ix[n]];up=(f('s200')>0)&(f('sl')>0);ath=f('ath')>-.15;calm=f('vol')<np.nanmedian(f('vol'))
    st=(rk(f('g126'))+rk(f('g12_1'))+rk(f('rv')))/3
    out={'all':np.ones(len(F),bool),'uptrend':up,'uptrend+near ATH':up&ath,'uptrend+near ATH+top30% strength':up&ath&(st>.7),'same, calm half':up&ath&(st>.7)&calm,'same, steady>=8/12 months':up&ath&(st>.7)&(f('pos12')>=.66),'steady+liquid(>=5cr)':up&ath&(st>.7)&(f('pos12')>=.66)&(f('to')>np.log(5e7)),'top10% strength':up&ath&(st>.9),'down 50% from high':f('ath')<-.5,'below falling 200d':(f('s200')<0)&(f('sl')<0),'2y >100%, near ATH':(f('g500')>1)&up&ath}
    return out
if __name__=="__main__":
  for h,th,lab in((3,.2,'1y'),(4,.728,'3y')):
      agg={}
      for r in rows:
          y=r[h];q=~np.isnan(y)
          if not q.any():continue
          for k,m in rules(r[2]).items():
              if (m&q).sum()>=5:agg.setdefault(k,[]).append((yr(r[0]),y[m&q],r[5][m&q]))
      print(lab)
      for k,v in agg.items():
          a=np.concatenate([x[1] for x in v]);w=np.concatenate([x[2] for x in v]);hy={z:round(100*np.mean(np.concatenate([x[1] for x in v if x[0]==z])>th)) for z in sorted({x[0] for x in v})}
          print(f"{k:36s} n={len(a):6d} avg/mo {len(a)/len(v):4.0f} hit {100*(a>th).mean():4.1f}% med {100*np.median(a):5.1f}% mean {100*a.mean():5.1f}% <-30%: {100*(a<-.3).mean():4.1f}% x2 {100*(a>1).mean():4.1f}%",hy)
