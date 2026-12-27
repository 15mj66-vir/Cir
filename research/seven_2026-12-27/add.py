import sys,pickle,numpy as np
sys.path[:0]=['/home/claude/cir'];import room,seven as V7,regime as G,fit2
L,N,D=pickle.load(open('sig7.pkl','rb'));cut=next(i for i,d in enumerate(D) if d>='2023-01-01');st=fit2.st
for nm,f in(('MOVE',lambda k:k not in fit2.OFF),('DIP',lambda k:k in fit2.DIP)):
    A=[x for x in {(x[1],x[2]):x for x in L if f(x[0])}.values()];M=[fit2.mk(x[1],x[2]) for x in A];C=[room.votes(x[5]) for x in A];S=[{r['k']:r['v'] for r in V7.rows(x[5]['sv'],c,x[5],1)[0]} for x,c in zip(A,C)];R=np.array([x[4]['trail'][0] for x in A]);T=np.array([x[2] for x in A]);tr=T<cut;q={k:np.array([s[k] for s in S]) for k in S[0]};rg=np.array([x[5]['rg'] is None or G.grade(x[5]['rg'])!='C' for x in A])
    if nm=='DIP':ok=np.array([c['wk']>0 for c in C])&rg
    else:
        p=np.array([room.BASE+sum(room.W[k][1-c[k]] for k in room.AG) for c in C]);a,b=(np.array([sum(v*g>0 for v in m.values()) for m in M]) for g in(1,-1));c1,c2=(np.array([sum(v*g>0 for v in m.values()) for m in C]) for g in(1,-1));ok=(p>0)&(a>b)&(a+c1>b+c2)&rg&(q['rr']>0)
    Y=np.array([D[t][:4] for t in T]);print('==',nm,'live now',st(R[tr&ok]),'|',st(R[~tr&ok]))
    for k in q:print('  ',k,' || '.join(f'{z:+d}: {st(R[tr&ok&(q[k]==z)])} / {st(R[~tr&ok&(q[k]==z)])}' for z in(1,0,-1)))
    z=ok&((q['ht']<1) if nm=='MOVE' else (q['lq']<0));print('  would stop',st(R[tr&z]),'|',st(R[~tr&z]),' keeps',st(R[tr&ok&~z]),'|',st(R[~tr&ok&~z]));print('   by year',{u:(int((Y==u)[z].sum()),round(float(R[z&(Y==u)].mean()),2)) for u in sorted(set(Y)) if (z&(Y==u)).any()})
