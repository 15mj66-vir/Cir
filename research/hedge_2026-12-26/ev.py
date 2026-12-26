import pickle,numpy as np,collections,json,sys,datetime as dt
sys.path.insert(0,'.'); import hedge as H, hmarket as M
R=[]
for s in("NIFTY","BANKNIFTY"): R+=pickle.load(open(f'/home/claude/bt/res_{s}.pkl','rb'))
EX=dict(hold="expiry से 4 दिन पहले",stop="आधे नुकसान या 60% फ़ायदे पर",trail="ट्रेंड टूटते ही",exp="expiry तक")
def st(rows,e):
    x=np.array([r['R'][e] for r in rows]);b=np.array([r['ml'] or 1 for r in rows]);y=x/b;h=[y[np.array([a<=r['d']<z for r in rows])] for a,z in(("2018","2022"),("2022","2027"))]
    return dict(n=len(x),win=round(100*float((x>0).mean())),avg=round(float(x.mean())),R=round(float(y.mean()),3),pf=round(float(x[x>0].sum()/max(1,-x[x<=0].sum())),2),h=[round(float(q.mean()),3) if len(q) else None for q in h],nh=[len(q) for q in h])
def best(rows,cap=None,need=30):
    G=collections.defaultdict(list)
    for r in rows:
        if cap is None or r['ml'] and r['ml']<=cap: G[r['sw'],r['ww']].append(r)
    C=[(s['R']*s['n']**.5 if g[0]['ml'] else s['avg'],k,e,s) for k,g in G.items() if len(g)>=need for e in EX for s in [st(g,e)]]
    if not C: return None
    # ok: over fifty wins in a hundred, average gain in both halves, thirty trades at least
    good=[c for c in C if c[3]['win']>50 and c[3]['R']>.02 and all(q is not None and q>0 for q in c[3]['h']) and min(c[3]['nh'])>=8]
    c=max(good or C,key=lambda c:c[0]); return dict(c[3],sw=c[1][0],ww=c[1][1],ex=c[2],ok=bool(good))
out=dict(all={},st={},rule=EX,n=len(R),a=min(r['d'] for r in R),b=max(r['d'] for r in R))
for k in H.STRAT:
    rows=[r for r in R if r['k']==k]; out['all'][k]=best(rows)
    for d in(-1,0,1):
        for h in(0,1,2):
            b=best([r for r in rows if r['st'][0]==d and r['st'][4]==h],5000); 
            c=b or best([r for r in rows if r['st'][0]==d and r['st'][4]==h])
            if c: out['st'].setdefault(f"{d}|{h}",{})[k]=dict(c,cap=bool(b))
# walk forward of exactly this rule
W=[]
for Y in range(2021,2027):
    for d in(-1,0,1):
        for h in(0,1,2):
            C=[]
            for k in H.STRAT:
                if (H.STRAT[k][1],d) in (('down',1),('up',-1)): continue
                rows=[r for r in R if r['k']==k and r['ml'] and r['ml']<=5000 and r['st'][0]==d and r['st'][4]==h and r['d']<f"{Y-1}-11-20"]
                G=collections.defaultdict(list); [G[r['sw'],r['ww']].append(r) for r in rows]
                for p,g in G.items():
                    if len(g)<30: continue
                    for e in EX:
                        s=st(g,e)
                        if s['win']>50 and s['R']>.02: C.append((s['R']*s['n']**.5,k,p,e))
            if C:
                _,k,p,e=max(C); W+=[(r['R'][e],r['ml'],r['d'],r['s'],k) for r in R if r['k']==k and (r['sw'],r['ww'])==p and r['ml'] and r['ml']<=5000 and r['st'][0]==d and r['st'][4]==h and r['d'][:4]==str(Y)]
x=np.array([w[0] for w in W]); out['wf']=dict(n=len(x),win=round(100*float((x>0).mean())),avg=round(float(x.mean())),pf=round(float(x[x>0].sum()/-x[x<=0].sum()),2),sum=round(float(x.sum())),t=round(float(x.mean()/x.std()*len(x)**.5),1),worst=round(float(x.min())),k=collections.Counter(w[4] for w in W).most_common(3)) if len(x) else None
# how far the index went in the same state: quantiles of the move over 5, 10, 20 sessions
mv={}
IX={}
for s,f in(("NIFTY","%5ENSEI"),("BANKNIFTY","%5ENSEBANK")):
    q=json.load(open(f'/home/claude/bt/{f}.json'))['chart']['result'][0]['indicators']['quote'][0];A=np.array([[a,b,c,d] for a,b,c,d in zip(q['open'],q['high'],q['low'],q['close']) if None not in(a,b,c,d)],float).T;n=A.shape[1];S={}
    for i in range(230,n-20,2):
        m=M.study(*(z[:i+1] for z in A))
        for N in(5,10,20): S.setdefault(f"{m['dir']}|{m['hot']}",{}).setdefault(N,[]).append(A[3][i+N]/A[3][i]-1)
    mv[s]={k:{N:[round(float(np.quantile(v,u)),4) for u in np.linspace(.01,.99,50)] for N,v in z.items()} for k,z in S.items()}
out['mv']=mv
# (the owner's rule: never against the direction of the market; the walk forward above keeps it)
json.dump(out,open('hedge_ev.json','w'),ensure_ascii=False,separators=(',',':'))
print(out['wf']); 
for s,z in out['st'].items(): print(s,[(k,v['win'],v['avg'],v['R'],v['h'],v['ex'],v['sw'],v['ww'],v['n'],v['cap']) for k,v in z.items() if v['ok']])
import os; print(os.path.getsize('hedge_ev.json'))
