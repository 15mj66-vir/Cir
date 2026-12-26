"""Which facts of an option desk held in all three stretches of July 2024 to December 2026, on the app's own hedged trades at NSE's real premiums."""
import pickle,json,numpy as np,sys
sys.path[:0]=['/home/claude/cir'];import train as TR
rows,R=pickle.load(open('opa.pkl','rb'));Z=TR.Z;K,di=Z['kind'],Z['di'];dy=np.array([TR.DAYS[k] for k in Z['d']]);ok=np.array([r is not None for r in rows]);g=lambda k:np.array([r[k] if r else np.nan for r in rows],float)
iv,pcr,oi,n,ivrv=(g(k) for k in('ivr','pcr','oi','n','ivrv'));P=[dy<'2025-05-01',(dy>='2025-05-01')&(dy<'2026-03-01'),dy>='2026-03-01']
def s(r):return dict(n=len(r),win=int(round(100*(r>0).mean())),avg=round(float(r.mean()),3),pf=round(float(r[r>0].sum()/max(-r[r<0].sum(),1e-9)),2)) if len(r) else None
def show(t,q):
    dd=[len(set(dy[q&p])) for p in P];byday=[np.mean([R[q&p&(dy==d)].mean() for d in set(dy[q&p])]) if (q&p).any() else 0 for p in P];print(t.ljust(34),' | '.join(f"n{len(R[q&p]):5d} win{100*(R[q&p]>0).mean():3.0f} avg{R[q&p].mean():+.3f} ({d}d {b:+.3f})" for p,d,b in zip(P,dd,byday)))
dn=ok&(K<=1)&(di<0);up=ok&(K<=1)&(di>0);sl=ok&(K==2);h=np.isfinite(iv)
A=dn&h&(iv<=.6)&(pcr<=1.1)&(oi>=1000);B=up&h&(iv>.8);C=sl&h&(iv<=.4)&(oi>=3000)
for t,q in(('PUT all',dn&h),('PUT rule',A),('PUT rule iv<=.4',A&(iv<=.4)),('PUT rest',dn&h&~A),('CALL all',up&h),('CALL iv>.8',B),('CALL iv>.8 oi>=1000 pcr<=1.1',B&(oi>=1000)&(pcr<=1.1)),('CALL rest',up&h&~B),('SELL all',sl&h),('SELL iv<=.4 oi>3000',C),('SELL oi>=3000 pcr<=.8 n<=20',sl&h&(oi>=3000)&(pcr<=.8)&(n<=20)),('SELL rest',sl&h&~C)):show(t,q)
json.dump(dict(put=[s(R[A&p]) for p in P],put0=[s(R[dn&h&~A&p]) for p in P],call=[s(R[B&p]) for p in P],call0=[s(R[up&h&~B&p]) for p in P],sell=[s(R[sl&h&p]) for p in P],when=['जुलाई 2024–अप्रैल 2025','मई 2025–फ़रवरी 2026','मार्च–दिसंबर 2026']),open('optcheck.json','w'),ensure_ascii=False);print(open('optcheck.json').read())
# a year of volatility at the money, open interest and balance for every name, so the app knows from the first day whether a premium is dear
F=pickle.load(open('fof.pkl','rb'));D=TR.DAYS[-260:];N=sorted({s for d in D for s,k in F[d]});V=np.zeros((len(N),len(D)),np.float16);ix={s:i for i,s in enumerate(N)}
for t,d in enumerate(D):
    for i,sn in enumerate(N):
        q=next((F[d][sn,k] for k in range(3) if (sn,k) in F[d] and F[d][sn,k]['n']>=5),None)
        if q:V[i,t]=q['iv']
np.savez_compressed('ivh.npz',s=np.array(N),d=np.array(D),v=V);import os;print(os.path.getsize('ivh.npz'),len(N),D[0],D[-1])
