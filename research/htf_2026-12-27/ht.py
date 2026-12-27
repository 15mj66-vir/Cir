"""The app's own past purchases (sig.pkl of research/seven_2026-12-27: NSE shares 2018-26, dead ones too, its stops, exits and costs), each with what htf.py would have said the evening before from days, weeks, months and quarters alone. Hours are not in this record."""
import sys,pickle,datetime as dt,numpy as np
from multiprocessing import Pool
sys.path[:0]=['/home/claude/cir'];import htf as H,data as D
L,N,DD=pickle.load(open('sig.pkl','rb'));z=np.load('panel.npz');ix={s:i for i,s in enumerate(map(str,z['n']))};XX=z['x'];days=[dt.date.fromisoformat(d) for d in DD]
W={};[W.setdefault(x[1],set()).add(x[2]) for x in L]
def one(j):
    x=XX[:,ix[N[j]]];k=np.where(~np.isnan(x[3]))[0];o,h,l,c,v=[x[q,k].astype(float) for q in range(5)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));T=[days[i] for i in k];R=[]
    for t in sorted(W[j]):
        i=int(np.searchsorted(k,t))+1;nx=days[t+1] if t+1<len(days) else D.next_day(days[t])
        try:q=H.read(T[:i],[a[:i] for a in(o,h,l,c,v)],nx)
        except Exception as e:R.append((j,t,None,repr(e)));continue
        if not q:R.append((j,t,None,'short'));continue
        y=H.decide(q);u=q['U'];R.append((j,t,H.votes(q),dict(b=y['b'],ag=y['ag'],t=y['t'],M=u['M'] and u['M']['st'],W=u['W']['st'],D=u['D']['st'],turn=u['W']['turn'],pos=u['W']['rg'] and u['W']['rg']['pos'],mpos=u['M'] and u['M']['rg'] and u['M']['rg']['pos'],dz=(H.near(q,1) or {}).get('sc'),sz=(H.near(q,-1) or {}).get('sc'),wr=u['W']['rsi'],bq=u['D']['bq'] and u['D']['bq']['n'],mom=[u[k]['mom'] if u[k] else None for k in('M','W','D')])))
    return R
if __name__=='__main__':
    with Pool(2) as p:Z=[r for q in p.imap_unordered(one,sorted(W),4) for r in q]
    pickle.dump({(a,b):(v,w) for a,b,v,w in Z},open('ht.pkl','wb'));bad=[w for *_,v,w in Z if v is None];print(len(Z),len(bad),{e:bad.count(e) for e in set(bad)})
