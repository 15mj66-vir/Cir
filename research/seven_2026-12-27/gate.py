"""On top of everything the app already asks (market, chart, regime): does the 1:2 rule, and does each other new check, still separate good from bad?"""
import pickle,sys,json,numpy as np
sys.path[:0]=['/home/claude/cir','/home/claude/cir/research/seven_2026-12-27'];import room,regime as GG,seven as V;from an import *
K=pickle.load(open('mkt.pkl','rb'));assert K['N']==N;c,e20,e50,e200=K['e'];vx=K['vix'];n=len(vx);vm=np.array([np.nanmedian(vx[max(0,t-250):t+1]) for t in range(n)]);B=K['B'];g=room.sgn;nz=lambda q:float(np.nan_to_num(q,nan=.5))
def mk(j,t):return [1 if c[t]>e20[t]>e50[t]>e200[t] or c[t]>e50[t]>e200[t] and e20[t]>e50[t] else -1 if c[t]<e50[t] else 0,g(B[t],.55,.40),g(B[t]-B[t-10],.05,-.05),g(K['hi'][t]-K['lo'][t],.01,-.005),g(-vx[t]/vm[t],-.95,-1.15),g(nz(K['SR'][j,t]),.55,.45),g(nz(K['RS'][j,t]),.8,.5)]
out={}
for nm,f in(('move',lambda k:k not in OFF),('dip',lambda k:k in DIP)):
    A,G,R,T,P,v=prep(f);t=T<cut;Y=np.array([D[q][:4] for q in T]);M=np.array([mk(x[1],x[2]) for x in A]);gr=np.array([GG.grade(x[5]['rg']) for x in A])
    ok=(gr!='C')&(((P>0)&((M>0).sum(1)>(M<0).sum(1))&((M>0).sum(1)+(v>0).sum(1)>(M<0).sum(1)+(v<0).sum(1))) if nm=='move' else G[:,0]>0)
    rr=G[:,6]>0;print('=====',nm,'app says yes now',sh(R[t&ok]),'|',sh(R[~t&ok]))
    for i,(k,_) in enumerate(V.ROWS):
        for w in(1,0,-1):print('  ',k,f'{w:+d}',sh(R[t&ok&(G[:,i]==w)]),'|',sh(R[~t&ok&(G[:,i]==w)]))
    for y in sorted(set(Y)):print(y,'rr yes',sh(R[ok&rr&(Y==y)]),'rr no',sh(R[ok&~rr&(Y==y)]))
    d=lambda q:R[q];b=np.array([d(t&ok&rr).mean()-d(t&ok&~rr).mean(),d(~t&ok&rr).mean()-d(~t&ok&~rr).mean()]);print('gap',b)
    z=np.random.default_rng(1);days=np.unique(T[ok]);byd={q:np.where(ok&(T==q))[0] for q in days}
    for lab,ds in(('learn',days[days<cut]),('judge',days[days>=cut])):
        s1=np.array([R[byd[q]][rr[byd[q]]].sum() for q in ds]);n1=np.array([rr[byd[q]].sum() for q in ds]);s0=np.array([R[byd[q]][~rr[byd[q]]].sum() for q in ds]);n0=np.array([(~rr[byd[q]]).sum() for q in ds]);W=z.integers(0,len(ds),(2000,len(ds)));q=s1[W].sum(1)/n1[W].sum(1)-s0[W].sum(1)/n0[W].sum(1);print(lab,'gap 90%',np.percentile(q,[5,95]).round(3))
    out[nm]={'before':[s(R[t&ok]),s(R[~t&ok])],**{k:{str(w):[s(R[t&ok&(G[:,i]==w)]),s(R[~t&ok&(G[:,i]==w)])] for w in(1,0,-1)} for i,(k,_) in enumerate(V.ROWS)}}
out['years']=['2018–22','2023–26'];json.dump(out,open('/home/claude/cir/seven.json','w'),ensure_ascii=False,indent=0)
