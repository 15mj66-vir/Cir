src=open('/home/claude/w/an.py').read().replace("R.pkl","R2.pkl").split('X={"old')[0].replace("for g,lv,left,j in r['path']","for g,lv,left,j,tr in r['path']").replace("brk is not None and lv<-brk","brk is not None and (tr if TR else lv)<-brk"); TR=False
exec(src)
def e(r,cut,brk,t):
    global TR; TR=t; return ex(r,cut,brk)
V={"half":lambda r:e(r,.5,None,0),"struct":lambda r:e(r,None,0,0),"trail5":lambda r:e(r,None,0,1),"trail5 +.25":lambda r:e(r,None,.25,1)}
W=[r for r in R if r['w']]; Q=lambda r:(r['st'],'S' if r['br']>.5 else 'W') in {('DB','S'),('DP','S'),('UB','W')}
for nm,q in (("all",W),("QUAL",[r for r in W if Q(r)]),("PUT only",[r for r in W if Q(r) and r['di']<0]),("not QUAL",[r for r in W if not Q(r)])):
    for n,f in V.items(): print(f"{nm:9}{n:12}",two(q,f))
for lo,hi in ((0,.33),(.33,.36),(.36,.6)): print("QUAL pop",lo,hi,two([r for r in W if Q(r) and r['pop'] and lo<=r['pop']<hi],V["struct"]))
for lo,hi in ((0,.33),(.33,.36),(.36,.6)): print("NOTQ pop",lo,hi,two([r for r in W if not Q(r) and r['pop'] and lo<=r['pop']<hi],V["struct"]))
# opposite after a break, only when the opposite side is itself a good condition that day
D=collections.defaultdict(list)
for r in W: D[r['s'],r['d']].append(r)
import glob,os; DAY=[os.path.basename(p)[:10] for p in sorted(glob.glob('/home/claude/w/raw/*.pkl'))]
fl=[]
for r in W:
    b=next((x for x in r['path'] if x[1]<0),None)
    if b and r['rv']: fl.append((r,any(z['di']==-r['di'] and Q(z) for z in D[r['s'],DAY[b[3]]])))
print("flip, opposite is QUAL",rep([(r['d'],V["struct"](r['rv'])) for r,k in fl if k])); print("flip, any",rep([(r['d'],V["struct"](r['rv'])) for r,k in fl])); print("flip, opposite not QUAL",rep([(r['d'],V["struct"](r['rv'])) for r,k in fl if not k]))
# as the app: at most 4 a day, loss within 10000, one open per name
def port(pick,f,seeds=30):
    B=collections.defaultdict(list); [B[r['d']].append(r) for r in W if pick(r) and r['ml']<=10000]; T=[]
    for s in range(seeds):
        g=np.random.default_rng(s); t={"a":[], "b":[]}
        for d in sorted(B):
            for i in g.permutation(len(B[d]))[:4]: r=B[d][i]; t["b" if d>="2026" else "a"].append(f(r)*r['ml'])
        T.append([sum(t["a"]),sum(t["b"]),len(t["a"]),len(t["b"]),np.mean([x>0 for x in t["a"]+t["b"]])])
    m=np.array(T); return "₹%.0f (sd %.0f) || ₹%.0f (sd %.0f) n %d/%d win %.0f%%"%(m[:,0].mean(),m[:,0].std(),m[:,1].mean(),m[:,1].std(),m[:,2].mean(),m[:,3].mean(),100*m[:,4].mean())
print("APP old all",port(lambda r:1,V["half"])); print("APP all+struct",port(lambda r:1,V["struct"])); print("APP QUAL half",port(Q,V["half"])); print("APP QUAL struct",port(Q,V["struct"])); print("APP QUAL trail",port(Q,V["trail5"])); print("days with a QUAL trade",len({r['d'] for r in W if Q(r) and r['ml']<=10000}),"of 610")
for y in ("2024","2025","2026"): print(y,rep([(r['d'],V["struct"](r)) for r in W if Q(r) and r['d'][:4]==y]))
