from hunt import *
import warnings,itertools;warnings.filterwarnings('ignore')
D=pickle.load(open('hunt.pkl','rb'));PP={ix:prep(ix,5) for ix in LOT};J={n:6+i for i,n in enumerate(RD)}
def book(mask,mx=4,**k):
    """one trade at a time in an index, at most mx a day; earliest signal first"""
    T=[]
    for i,ix in enumerate(LOT):
        G=D[ix]['G'];Z=run(PP[ix],G,**k);m=mask(G)&np.isfinite(Z[:,0]);day=D[ix]['day'];last=-1;free=0;n=0;o=np.lexsort((np.array([1,0,2,3,4])[G[:,0].astype(int)],G[:,2],G[:,1]))
        for g in o:
            if not m[g]:continue
            d=int(G[g,1])
            if d!=last:last=d;free=0;n=0
            if Z[g,2]<free or n>=mx:continue
            free=Z[g,3];n+=1;T.append((day[d],i,*G[g,[0,3]],*Z[g]))
    return T
def rep(t,T,yr=False):
    if not T:return
    dy=np.array([x[0] for x in T]);y=np.array([x[4] for x in T]);r=[]
    for a,b in(('2021','2024'),('2024','2025-05'),('2025-05','2099')):q=(dy>=a)&(dy<b);r.append('%4d %7.0f'%(q.sum(),y[q].sum()))
    u,v=np.unique(dy,return_inverse=True);s=np.bincount(v,y);e=np.cumsum(s);f=(np.maximum.accumulate(np.r_[0,e])[1:]-e).max();w=y>0
    print('%-46s n%5d win%3.0f avgW%5.0f avgL%6.0f tot%8.0f fall%7.0f t%+.1f worst%6.0f | %s'%(t,len(y),100*w.mean(),y[w].mean(),y[~w].mean(),y.sum(),f,s.mean()/s.std()*len(s)**.5,y.min(),' | '.join(r)),flush=True)
    if yr:print('     साल',{a:int(y[np.char.startswith(dy.astype(str),a)].sum()) for a in('2022','2023','2024','2025','2026')},'| सेटअप',{FAM[f]:(int(sum(x[2]==f for x in T)),int(sum(x[4] for x in T if x[2]==f))) for f in range(5)},'| CALL',int(sum(x[4] for x in T if x[3]>0)),'PUT',int(sum(x[4] for x in T if x[3]<0)),'N',int(sum(x[4] for x in T if x[1]==0)),'S',int(sum(x[4] for x in T if x[1]==1)))
base=dict(ex=0,cut=.5,nf=15)
if __name__=='__main__':
    al=lambda G:G[:,0]<5;c=lambda n,G:G[:,J[n]]
    rep('कोई नियम नहीं',book(al,**base))
    for s in(.6,.75,.9,1.):rep(f'premium<{s}',book(lambda G:c('strad',G)<s,**base))
    E=lambda G:(c('volx',G)>=.84)&((c('dayp',G)>-.08)|(G[:,0]==3))
    for s in(.6,.75,.9,9):rep(f'premium<{s} + दम वाली कैंडल + दिन के साथ',book(lambda G:E(G)&(c('strad',G)<s),**base))
    for itm in(0,2,4,6):
        for k in(dict(ex=0,cut=.5,nf=15),dict(ex=0,cut=1.25,nf=0),dict(ex=3,cut=.5,nf=15),dict(ex=6,cut=.5,nf=15)):rep(f'itm{itm} {k}',book(lambda G:E(G)&(c('strad',G)<.75),itm=itm,**k))
    for f in range(5):rep(FAM[f]+' alone, premium<.75',book(lambda G:E(G)&(c('strad',G)<.75)&(G[:,0]==f),**base))
    old=lambda G:(c('far',G)>1)&(c('strad',G)<1)
    rep('पुराना नियम (कल का दायरा)',book(old,**base));rep('पुराना, बिना जल्दी काटे',book(old,ex=0,cut=1.25,nf=0));rep('दोनों में से कोई',book(lambda G:old(G)|E(G)&(c('strad',G)<.75),**base),1)
