import pickle,numpy as np,collections,sys
R=[]
for s in("NIFTY","BANKNIFTY"): R+=pickle.load(open(f'/home/claude/bt/res_{s}.pkl','rb'))
KEYS={'dir':lambda s:s[0],'dir+comp':lambda s:(s[0],s[3]),'dir+hot':lambda s:(s[0],s[4]),'phase':lambda s:s[2],'dir+phase':lambda s:(s[0],s[2]),'stage':lambda s:s[1],'stage+dir':lambda s:(s[1],s[0]),'hot':lambda s:s[4],'score':lambda s:1 if s[5]>.45 else -1 if s[5]<-.45 else 0,'flow+dir':lambda s:(s[6],s[0]),'comp+hot':lambda s:(s[3],s[4]),'all':lambda s:0}
EX=("hold","stop","trail","exp");LIN=sys.argv[1] if len(sys.argv)>1 else "cap"
X=[r for r in R if r['ml'] and r['k'] not in('prot_put','prot_call') and (LIN!="cap" or r['ml']<=5000)]
print(LIN,len(X))
for kn,kf in KEYS.items():
  for need in (50,0):
    out=[]
    for Y in range(2021,2027):
        T=collections.defaultdict(list)
        for r in X:
            if r['d']<f"{Y-1}-11-20": 
                for e in EX: T[kf(r['st']),r['k'],r['sw'],r['ww'],e].append(r['R'][e]/r['ml'])
        B={}
        for k,v in T.items():
            v=np.array(v)
            if len(v)<30 or v.mean()<=.02 or (v>0).mean()*100<=need: continue
            t=v.mean()/v.std()*len(v)**.5
            if t>1. and (k[0] not in B or t>B[k[0]][0]): B[k[0]]=(t,k)
        for r in X:
            if r['d'][:4]==str(Y):
                b=B.get(kf(r['st']))
                if b and b[1][1:4]==(r['k'],r['sw'],r['ww']): out.append((r['R'][b[1][4]],r['ml'],Y,r['k']))
    if not out: print(kn,need,'none'); continue
    p=np.array([o[0] for o in out]);m=np.array([o[1] for o in out]);y=p/m
    print(f"{kn:10s} need{need:3d} n={len(p):4d} win={100*(p>0).mean():3.0f}% ₹={p.mean():6.0f} R={y.mean():+.3f} t={y.mean()/y.std()*len(y)**.5:+.1f} pf={p[p>0].sum()/max(1,-p[p<=0].sum()):.2f}",collections.Counter(o[3] for o in out).most_common(4))
