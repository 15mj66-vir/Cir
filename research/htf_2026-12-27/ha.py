"""On top of everything the app already asks (market, chart, regime, 1:2): what does each larger-timeframe word add? 2018-22 looks, 2023-26 judges. One trade a share a day."""
import pickle,sys,json,numpy as np
sys.path[:0]=['/home/claude/cir','/home/claude/cir/research/seven_2026-12-27'];import room,regime as GG,seven as V,htf as H;from an import *
K=pickle.load(open('mkt.pkl','rb'));Z=pickle.load(open('ht.pkl','rb'));c,e20,e50,e200=K['e'];vx=K['vix'];n=len(vx);vm=np.array([np.nanmedian(vx[max(0,t-250):t+1]) for t in range(n)]);B=K['B'];g=room.sgn;nz=lambda q:float(np.nan_to_num(q,nan=.5))
def mk(j,t):return [1 if c[t]>e20[t]>e50[t]>e200[t] or c[t]>e50[t]>e200[t] and e20[t]>e50[t] else -1 if c[t]<e50[t] else 0,g(B[t],.55,.40),g(B[t]-B[t-10],.05,-.05),g(K['hi'][t]-K['lo'][t],.01,-.005),g(-vx[t]/vm[t],-.95,-1.15),g(nz(K['SR'][j,t]),.55,.45),g(nz(K['RS'][j,t]),.8,.5)]
rng=np.random.default_rng(1)
def boot(R,T,a,b,m=2000):
    ds=np.unique(T[a|b]);I={q:i for i,q in enumerate(ds)};x=np.array([I.get(q,-1) for q in T]);f=lambda k:(np.bincount(x[k],R[k],len(ds)),np.bincount(x[k],minlength=len(ds)));(s1,n1),(s0,n0)=f(a),f(b);W=rng.integers(0,len(ds),(m,len(ds)));q=s1[W].sum(1)/np.maximum(n1[W].sum(1),1)-s0[W].sum(1)/np.maximum(n0[W].sum(1),1);return np.percentile(q,[5,95]).round(2)
out={}
for nm,f in(('move',lambda k:k not in OFF),('dip',lambda k:k in DIP)):
    A,G,R,T,P,v=prep(f);t=T<cut;Y=np.array([D[q][:4] for q in T]);M=np.array([mk(x[1],x[2]) for x in A]);gr=np.array([GG.grade(x[5]['rg']) for x in A]);h=[Z[x[1],x[2]] for x in A];U=np.array([[q[0][k] for k in H.TOOLS] for q in h]);w=[q[1] for q in h]
    ok=(gr!='C')&(((P>0)&((M>0).sum(1)>(M<0).sum(1))&((M>0).sum(1)+(v>0).sum(1)>(M<0).sum(1)+(v<0).sum(1))&(G[:,6]>0)) if nm=='move' else G[:,0]>0)
    print('=====',nm,'all',sh(R[t]),'|',sh(R[~t]),' app yes now',sh(R[t&ok]),'|',sh(R[~t&ok]));C={k:U[:,i] for i,k in enumerate(H.TOOLS)};C['b']=np.array([q['b'] for q in w]);C['M']=np.array([q['M'] or 0 for q in w]);C['net']=np.sign((U>0).sum(1)-(U<0).sum(1)-2)
    for k,q in C.items():
        if k in('h4','h1'):continue
        for u in(1,0,-1):print('  ',k.ljust(4),f'{u:+d}',sh(R[t&ok&(q==u)]),'|',sh(R[~t&ok&(q==u)]))
        p,m=q==1,q<1;print('      +1 over the rest, 90%:',boot(R,T,t&ok&p,t&ok&m),boot(R,T,~t&ok&p,~t&ok&m)) if min((t&ok&p).sum(),(t&ok&m).sum(),(~t&ok&p).sum(),(~t&ok&m).sum())>60 else None
    dz=np.array([q['dz'] if q['dz'] is not None else -1 for q in w]);sz=np.array([q['sz'] if q['sz'] is not None else -1 for q in w])
    for z,q in(('demand',dz),('supply',sz)):
        for a,b in((-1,-1),(0,39),(40,59),(60,79),(80,100)):print('   zone',z,a,b,sh(R[t&ok&(q>=a)&(q<=b)]),'|',sh(R[~t&ok&(q>=a)&(q<=b)]))
    ps=np.array([q['pos'] if q['pos'] is not None else -1 for q in w])
    for a,b in((0,.25),(.25,.5),(.5,.75),(.75,1.01)):print('   place in weekly range',a,b,sh(R[t&ok&(ps>=a)&(ps<b)]),'|',sh(R[~t&ok&(ps>=a)&(ps<b)]))
    bq=np.array([q['bq'] if q['bq'] is not None else -1 for q in w])
    for a in range(-1,6):print('   break quality',a,sh(R[t&ok&(bq==a)]),'|',sh(R[~t&ok&(bq==a)]))
    for y in sorted(set(Y)):print(y,'b up',sh(R[ok&(C['b']==1)&(Y==y)]),'else',sh(R[ok&(C['b']<1)&(Y==y)]),'| al up',sh(R[ok&(C['al']==1)&(Y==y)]),'else',sh(R[ok&(C['al']<1)&(Y==y)]))
    pickle.dump((A and [x[:3] for x in A],R,T,Y,ok,C,dz,sz,ps,w,U),open(f'ha_{nm}.pkl','wb'))
