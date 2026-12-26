from wf import *
r=np.load(W+'so_res.npy');x,q,d,f,t,u,g,ml,rr,i=r.T;q=q.astype(int);t=t.astype(int);y=yr[t];s=STG[t];b=br[t];FN='buy itm sell naked'.split();u=u.astype(int);i=i.astype(int);ix=x.astype(int)
n20=np.where((n>ema(n,20))&(ema(n,20)>n5),1,np.where((n<ema(n,20))&(ema(n,20)<n5),-1,0))[t]
pf=lambda v:v[v>0].sum()/max(1e-9,-v[v<0].sum())
def ln(nm,m):
    v=g[m];print(f"{nm:34s} n={m.sum():5d} avg {v.mean():+.3f} win {100*(v>0).mean():.0f}% pf {pf(v):.2f} |",' '.join(f"{z%100}:{g[m&(y==z)].mean():+.2f}({(m&(y==z)).sum()})" for z in range(2016,2027) if (m&(y==z)).sum()))
k=KY.index;BD=(q==k('BD'))&(d<0);RT=(q==k('RETEST'))&(d<0)
ln('LIVE BD call-sale br>.5',BD&(f==2)&(b>.5));ln('LIVE BD call-sale, ml<=10k',BD&(f==2)&(b>.5)&(ml<=10000));ln('LIVE RT put 1:1 br>.5 up/side',RT&(f==1)&(b>.5)&(n20>=0));ln('LIVE BD put 1:1 br>.5 side/dn',BD&(f==1)&(b>.5)&(n20<=0))
# honest choice: cells picked only on data up to 2021
sel=np.zeros(len(g),bool);L=[]
for a in range(len(KY)):
    if KY[a]=='RAND':continue
    for dd in(1,-1):
        for fm in range(4):
            for w in range(4):
                m=(q==a)&(d==dd)&(f==fm)&(s==w);A=m&(y<=2021)
                if A.sum()<100:continue
                v=g[A];ys=[g[A&(y==z)].mean()>0 for z in range(2016,2022) if (A&(y==z)).sum()>10]
                if v.mean()>.08 and np.mean(ys)>=.6 and len(ys)>=2:sel|=m;L.append((KY[a],dd,FN[fm],SN[w][:6]))
print(len(L),L);ln('picked on <=2021',sel)
for w in range(4):
    if (sel&(s==w)).sum():ln('  picked, '+SN[w],sel&(s==w))
acc=(s==3)&(d>0)&np.isin(q,[k('RETEST'),k('B20'),k('B55'),k('RSI60'),k('BD')])
ln('Accum, up, PUT sale',acc&(f==2));ln('Accum, up, CALL 1:1',acc&(f==1));ln('Fast fall, PUT 1:2',(q==k('FAST'))&(d<0)&(f==0));ln('Gap fall, PUT 1:2',(q==k('GAPGO'))&(d<0)&(f==0));ln('Gap up go, CALL 1:2 Markup',(q==k('GAPGO'))&(d>0)&(f==0)&(s==0))
ln('random up PUT sale Accum',(q==k('RAND'))&(d>0)&(f==2)&(s==3));ln('random PUT 1:2 all',(q==k('RAND'))&(d<0)&(f==0))
print('accum spells:',[ (DS[a],DS[b]) for a,b in (lambda e:[(p,q_) for p,q_ in e if q_-p>8])([(p,q_) for p in np.where((STG==3)&(np.r_[9,STG[:-1]]!=3))[0] for q_ in [p+np.argmax(np.r_[STG[p:]!=3,True])]])])
print('<=2000 max loss share',(ml<=2000).mean(),' <=5000',(ml<=5000).mean())
