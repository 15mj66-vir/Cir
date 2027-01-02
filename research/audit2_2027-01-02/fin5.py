import re
s=open('/home/claude/n50/fin4.py').read().replace("('n1','n2')","('s1','s2')")
s=s.replace("out={k:c[k] for k in('dear','busy','day','weak','none')}","out=dict(plain=len(rows)-c['none']-len(tk),none=c['none'])").replace("for i in range(5)])","for i in range(5) if (f==i).any()])")
exec(s)
for b in('IDX50','DEC5'):
    q=[p for p in A if p['book']==b];y=np.array([p['pnl'] for p in q]);u,v=np.unique([p['day'] for p in q],return_inverse=True);e=np.cumsum(np.bincount(v,y));print(b,len(q),round(y.sum()),'fall',round((np.maximum.accumulate(np.r_[0,e])[1:]-e).max()))
