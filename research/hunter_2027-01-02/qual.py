from hunt import *
import warnings;warnings.filterwarnings('ignore')
D=pickle.load(open('hunt.pkl','rb'));PP={ix:prep(ix,5) for ix in LOT};G=[];Z=[];DY=[];IX=[]
for i,ix in enumerate(LOT):
    g=D[ix]['G'];G.append(g);Z.append(run(PP[ix],g,0,cut=.5,nf=15));DY.append(D[ix]['day'][g[:,1].astype(int)]);IX.append(np.full(len(g),i))
G=np.concatenate(G);Z=np.concatenate(Z);DY=np.concatenate(DY);IX=np.concatenate(IX);ok=np.isfinite(Z[:,1]);G,Z,DY,IX=G[ok],Z[ok],DY[ok],IX[ok];y=Z[:,1]
pickle.dump((G,Z,DY,IX),open('q.pkl','wb'));P1=DY<'2024';P2=(DY>='2024')&(DY<'2025-05');P3=DY>='2025-05';print(P1.sum(),P2.sum(),P3.sum())
def tst(k):
    r=[]
    for p in(P1,P2,P3):
        q=k&p;u,inv=np.unique(DY[q],return_inverse=True);v=np.bincount(inv,y[q]);r.append('%5d %+.3f t%+.1f'%(q.sum(),y[q].mean(),v.mean()/v.std()*len(v)**.5 if len(v)>5 else 0))
    return ' | '.join(r)
for j,n in enumerate(RD):
    x=G[:,6+j];e=np.nanquantile(x[P1],[.1,.3,.5,.7,.9]);b=np.digitize(x,e);print(n,np.round(e,2));[print('   ',q,tst((b==q)&np.isfinite(x))) for q in range(6)]
