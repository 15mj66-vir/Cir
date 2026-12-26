import pickle,sys,numpy as np,collections
sys.path[:0]=['/home/claude/cir'];import train as TR,regime as G
Z=TR.Z;F=pickle.load(open('fof.pkl','rb'));z=np.load('panel.npz');nm=list(map(str,z['n']));dd={str(d):i for i,d in enumerate(z['d'])};IX={s:i for i,s in enumerate(nm)};X=z['x'];n=len(Z['d']);S=[str(s) for s in Z['S']];D=TR.DAYS
R=np.array([TR.leave(i,TR.BASE)[0] for i in range(n)]);H=collections.defaultdict(list)
iv={}
for d in D:
    for (s,k),q in F.get(d,{}).items():
        if k<2 and q['n']>=5 and (s,d) not in iv:iv[s,d]=q['iv']
hist=collections.defaultdict(list)
for d in D:
    for s in S:
        if (s,d) in iv:hist[s].append((d,iv[s,d]))
hd={s:{d:i for i,(d,_) in enumerate(v)} for s,v in hist.items()};ha={s:np.array([x for _,x in v]) for s,v in hist.items()}
rows=[None]*n;cache={}
for i in range(n):
    d,s=D[Z['d'][i]],S[Z['s'][i]];left=int(Z['left'][Z['o'][i]])
    if s not in IX or d not in dd:continue
    if (s,d) not in cache:
        x=X[:,IX[s],:dd[d]+1];ok=~np.isnan(x[3]);x=x[:4,ok].astype(float)[:,-430:]
        cache[s,d]=G.look(np.maximum(x[1],np.maximum(x[0],x[3])),np.minimum(x[2],np.minimum(x[0],x[3])),x[3]) if x.shape[1]>100 else None
    g=cache[s,d];c=[q for (a,k),q in ((y,F.get(d,{}).get(y)) for y in ((s,0),(s,1),(s,2))) if q and q['n']>=8]
    if not g or not c:continue
    q=c[0];j=hd[s].get(d);r=ha[s][max(0,j-250):j+1] if j is not None else [];rows[i]=dict(ivrv=100*q['iv']/max(g['rv'],1),iv=q['iv'],ivr=float((r<q['iv']).mean()) if len(r)>=60 else np.nan,n=q['n'],sdm=q['sd']/(g['atp']/100*q['n']**.5*.83**.5),oi=q['oi'],vol=q['vol'],pcr=q['pcr'],pain=q['pain']*Z['di'][i],wall=(q['cw'] if Z['di'][i]>0 else -q['pw']),ts=g['ts'],pc=g['pc'],st=g['st']*Z['di'][i],ex=g['ex'],rv=g['rv'],up5=g['up5'])
K=Z['kind'];di=Z['di'];dy=np.array([D[k] for k in Z['d']]);ok=np.array([r is not None for r in rows]);pickle.dump((rows,R),open('opa.pkl','wb'))
def st(r):return f'n{len(r):5d} win{100*(r>0).mean():3.0f} avg{r.mean():+.3f}' if len(r)>=8 else f'n{len(r):5d}               '
P=[(dy<'2025-05-01'),(dy>='2025-05-01')&(dy<'2026-03-01'),(dy>='2026-03-01')]
print('kinds',{k:int((K==k).sum()) for k in range(4)},'ok',ok.mean())
for t,b in(('BUY spreads',ok&(K<=1)),('SELL spreads',ok&(K==2)),('BUY up',ok&(K<=1)&(di>0)),('BUY down',ok&(K<=1)&(di<0)),('SELL down-dir',ok&(K==2)&(di<0)),('SELL up-dir',ok&(K==2)&(di>0)),('CONDOR',ok&(K==3))):
    if b.sum()<60:continue
    print('=====',t,' | '.join(st(R[b&p]) for p in P))
    for k,e in(('ivrv',(0,.7,.85,1,1.2,1.5,9)),('ivr',(-.1,.2,.4,.6,.8,1.1)),('n',(7,12,20,30,60)),('sdm',(0,.7,.85,1,1.2,9)),('oi',(0,300,1000,3000,10000,1e9)),('vol',(0,300,1000,3000,10000,1e9)),('pcr',(0,.4,.6,.8,1.1,9)),('pain',(-1,-.03,-.01,.01,.03,1)),('wall',(-1,0,.03,.06,.1,1)),('ts',(0,30,45,60,75,101)),('pc',(-.1,.15,.3,.5,.7,.85,1.1)),('st',(-1.5,-.5,.5,1.5))):
        x=np.array([r[k] if r else np.nan for r in rows],float)
        for a,c in zip(e[:-1],e[1:]):print(f'  {k} {a}..{c}'.ljust(22),' | '.join(st(R[b&p&(x>a)&(x<=c)]) for p in P))
