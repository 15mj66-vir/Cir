"""What came after each word of the engine on NIFTY, in usual daily moves (ATR), signed by the engine's side. Overlapping hours: the error comes from resampling weeks."""
import pickle,json,numpy as np
L=pickle.load(open('nh.pkl','rb'));Y=np.array([x[1] for x in L]);b=np.array([x[3] for x in L]);V={k:np.array([x[2][k] for x in L]) for k in L[0][2]};F={n:np.array([x[i] for x in L]) for n,i in((7,6),(35,7),('eod',8))};wk=np.array([int(np.datetime64(y,'D').astype(int)+3)//7 for y in Y]);rng=np.random.default_rng(2);out={}
def st(k,s,f):
    x=(f*s)[k];w=wk[k];g=~np.isnan(x);x,w=x[g],w[g]
    if len(x)<150:return None
    u,i=np.unique(w,return_inverse=True);S,N=np.bincount(i,x),np.bincount(i);J=rng.integers(0,len(u),(1000,len(u)));q=S[J].sum(1)/N[J].sum(1);return dict(n=len(x),avg=round(float(x.mean()),3),hit=int(round(100*(x>0).mean())),lo=round(float(np.percentile(q,5)),3),hi=round(float(np.percentile(q,95)),3))
one=np.ones(len(b));A={'सब घंटे, ख़रीद':(one>0,one),'Bullish':(b==1,one),'Neutral':(b==0,one),'Bearish (गिरावट)':(b==-1,-one)}
for n,s in(('Bullish',1),('Bearish',-1)):A[f'{n}+1H साथ']=((b==s)&(V['h1']==s),s*one);A[f'{n}+1H ख़िलाफ़']=((b==s)&(V['h1']==-s),s*one);A[f'{n}+4H,1H साथ']=((b==s)&(V['h1']==s)&(V['h4']==s),s*one)
for k in V:
    for s in(1,-1):A[f'{k} {s:+d}']=(V[k]==s,s*one)
for n,(k,s) in A.items():
    r=[[st(k&t,s,F[h]) for t in(Y<'2023-01-01',Y>='2023-01-01')] for h in F];out[n]=dict(zip(map(str,F),r));f=lambda q:'      -       ' if q is None else f"{q['n']:5d} {q['hit']}% {q['avg']:+.3f} [{q['lo']:+.2f},{q['hi']:+.2f}]";print(n.ljust(22),' || '.join(f'{h}: {f(q[0])} | {f(q[1])}' for h,q in zip(F,r)))
json.dump(out,open('na.json','w'),ensure_ascii=False)
