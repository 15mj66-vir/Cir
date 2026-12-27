"""Does the environment separate good purchases from bad among those the app already says yes to (chart, market, regime, and 1:2 for a breakout)? 2018-22 looks, 2023-26 judges. Writes envir.json."""
import pickle,sys,json,numpy as np
sys.path[:0]=['/home/claude/cir'];import room,regime as GG,seven as V7,envir as V
L,N,D=pickle.load(open('sig2.pkl','rb'));K=pickle.load(open('mkt.pkl','rb'));Q=pickle.load(open('env.pkl','rb'));assert K['N']==N
cut=next(i for i,d in enumerate(D) if d>='2023-01-01');DIP=('meanrev','pullback');OFF=DIP+('supertrend','emacross','choch');c,e20,e50,e200=K['e'];vx=K['vix'];vm=np.array([np.nanmedian(vx[max(0,t-250):t+1]) for t in range(len(vx))]);B=K['B'];g=room.sgn;nz=lambda q:float(np.nan_to_num(q,nan=.5));ev=dict(zip(Q['T'],Q['J']));av=dict(zip(Q['T'],Q['A']))
def mk(j,t):return [1 if c[t]>e20[t]>e50[t]>e200[t] or c[t]>e50[t]>e200[t] and e20[t]>e50[t] else -1 if c[t]<e50[t] else 0,g(B[t],.55,.40),g(B[t]-B[t-10],.05,-.05),g(K['hi'][t]-K['lo'][t],.01,-.005),g(-vx[t]/vm[t],-.95,-1.15),g(nz(K['SR'][j,t]),.55,.45),g(nz(K['RS'][j,t]),.8,.5)]
def s(r):return dict(n=int(len(r)),win=round(100*float((r>0).mean())) if len(r) else None,avg=round(float(r.mean()),3) if len(r) else None)
sh=lambda r:f"n{len(r):5d} avg{r.mean():+.3f} win{100*(r>0).mean():3.0f}" if len(r)>5 else f"n{len(r)}"
OUT={};rng=np.random.default_rng(1)
for nm,f in(('move',lambda k:k not in OFF),('dip',lambda k:k in DIP)):
    A=[x for x in {(x[1],x[2]):x for x in L if f(x[0])}.values() if x[2] in ev];R=np.array([x[4]['trail'][0] for x in A]);T=np.array([x[2] for x in A]);t=T<cut;VV=[room.votes(x[5]) for x in A];M=np.array([mk(x[1],x[2]) for x in A]);v=np.array([[q[a] for a in room.AG] for q in VV]);P=np.array([room.BASE+sum(room.W[a][1-q[a]] for a in room.AG) for q in VV]);gr=np.array([GG.grade(x[5]['rg']) for x in A]);r2=np.array([(lambda z:z['r'] is None or z['r']>=2)(x[5]['sv']['rr']['1']) for x in A]);wk=np.array([q['wk']>0 for q in VV])
    ok=(gr!='C')&(((P>0)&((M>0).sum(1)>(M<0).sum(1))&((M>0).sum(1)+(v>0).sum(1)>(M<0).sum(1)+(v<0).sum(1))&r2) if nm=='move' else wk)
    E=np.array([ev[q]['env'] for q in T]);S=np.array([ev[q]['s'] for q in T]);C=np.array([ev[q]['conf'] for q in T]);st=np.array([ev[q]['st'] for q in T]);print('=====',nm,'app yes',sh(R[t&ok]),'|',sh(R[~t&ok]),' all',sh(R[t]),'|',sh(R[~t]))
    for lab,X in(('app yes',ok),('any signal',np.ones(len(ok),bool))):
        print('--',lab)
        for e in V.ENV:print('  ',e,sh(R[t&X&(E==e)]),'|',sh(R[~t&X&(E==e)]))
        for q in 'TRCQ':print('   chal',q,sh(R[t&X&(st==q)]),'|',sh(R[~t&X&(st==q)]))
        for a,b in((-9,-.1),(-.1,.1),(.1,.3),(.3,9)):q=(S>a)&(S<=b);print('   s',a,b,sh(R[t&X&q]),'|',sh(R[~t&X&q]))
        AA=np.array([av[q] for q in T])
        for i,p in enumerate(V.DIRS):print('   ',p,' '.join(f'{w}: {sh(R[t&X&q])} | {sh(R[~t&X&q])}' for w,q in(('+',AA[:,i]>.25),('-',AA[:,i]<-.25))))
        for y in sorted({D[q][:4] for q in T}):q=np.array([D[z][:4]==y for z in T])&X;print('  ',y,' '.join(f'{e}: {sh(R[q&(E==e)])}' for e in V.ENV))
    OUT[nm]=dict(all=[s(R[t&ok]),s(R[~t&ok])],env={e:[s(R[t&ok&(E==e)]),s(R[~t&ok&(E==e)])] for e in V.ENV})
    np.savez(f'g_{nm}.npz',R=R,T=T,ok=ok,E=E,S=S)
Y=Q['Y'];yr=np.array([D[t][:4] for t in Q['T']]);m=[(yr>='2018')&(yr<'2023'),yr>='2023'];z=lambda q:dict(n=int(q.sum()),day=round(float(np.nanmean(Y['abs1'][q])),2),up5=round(100*float(np.nanmean(Y['nf5'][q]>0))),nf5=round(float(np.nanmean(Y['nf5'][q])),2),up1=round(100*float(np.nanmean(Y['day'][q]>0))))
M=Q['A'][m[0]];rho=np.corrcoef(np.nan_to_num(M).T)
json.dump(dict(years=['2018–22','2023–26'],w={k:round(float(x),4) for k,x in zip(V.DIRS,V.weights(rho))},rho={a:{b:round(float(rho[i,j]),2) for j,b in enumerate(V.DIRS) if j!=i} for i,a in enumerate(V.DIRS)},env={e:[z(q&(Q['E']==e)) for q in m] for e in V.ENV},all=[z(q) for q in m],trade=OUT),open('/home/claude/cir/envir.json','w'),ensure_ascii=False,indent=0)
