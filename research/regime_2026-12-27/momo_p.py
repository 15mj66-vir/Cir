"""A paper account of ten lakh that takes 5- and 10-day momentum under the regime rule: two new a day, thirty in all, 5,000 at risk, a tenth of the account in one share. Marked every day."""
import numpy as np,pickle,sys
from momo_s import K,X,IX,D,Y,NU,G,Q,run
from multiprocessing import Pool
N=len(D);nf=K['e'][0]
def one(s):
    x=X[:,IX[s]];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<320:return []
    o,h,l,c=[x[q,ix].astype(float) for q in range(4)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));to=x[5,ix].astype(float);g=G.series(h,l,c);liq=np.array([np.median(to[max(0,i-59):i+1])>5e7 for i in range(len(c))])&(c>20);liq[:260]=False;up=liq&(c>Q.ema(c,200))&NU[ix];lr=np.log(c/np.r_[c[0],c[:-1]]);O=[]
    for k in(5,10,21):
        for w,f in(('N',up),('B',up&(g['st']>=0)&(g['pc']<=.85)),('A',up&(g['ts']>=75)&(g['pc']<=.85))):
            R,P,I,S,L=run(o,h,l,c,ix,k=k,z=2.,day=0,cost=0,f=f)
            for r,p,i,q,n in zip(R,P,I,S,L):
                if q>0 and i+1<len(ix):sd=lr[i-k-59:i-k+1].std()*k**.5;e=min(i+n+1,len(ix)-1);O.append((k,w,int(ix[i+1]),int(ix[e]),s,float(o[i+1]),1.5*sd,float(p),float(np.log(c[i]/c[i-k])/sd),float(g['ts'][i])))
    return O
def port(T,rank,new=2,mx=30,risk=5000.,wt=.1):
    by={}
    for t in T:by.setdefault(t[2],[]).append(t)
    cash=1e6;P=[];eq=np.full(N,np.nan);n=0;W=[];last={}
    for d in range(N):
        for p in P[:]:
            if p[1]<=d:cash+=p[2]*p[3]*(1+p[4])*(1-.0018);W.append(p[2]*p[3]*(p[4]-.0036));P.remove(p)
        E=cash+sum(p[2]*p[5] for p in P);
        for t in sorted(by.get(d,[]),key=lambda t:-t[rank])[:new] if D[d]>='2017-01-01' else []:
            if len(P)>=mx or any(p[0]==t[4] for p in P):continue
            q=min(risk/(t[5]*t[6]),wt*E/t[5],cash/(t[5]*1.002))
            if q*t[5]*t[6]<.1*risk:continue
            cash-=q*t[5]*(1+.0018);P.append([t[4],t[3],q,t[5],t[7],t[5]])
        for p in P:
            z=X[3,IX[p[0]],d]
            if z==z:p[5]=float(z)
        eq[d]=cash+sum(p[2]*p[5] for p in P)
    return eq,np.array(W)
def say(nm,eq,W):
    r=[]
    for a,b in(('2017-01-01','2021-12-31'),('2022-01-01','2026-12-31')):
        i=[k for k,d in enumerate(D) if a<=d<=b];e=eq[i];r.append(f'{100*((e[-1]/e[0])**(1/((len(i))/248))-1):5.1f}% dd{100*(1-e/np.maximum.accumulate(e)).max():4.1f}')
    y=[f'{100*(eq[[k for k in range(N) if Y[k]==u][-1]]/eq[[k for k in range(N) if Y[k]==u][0]]-1):.0f}' for u in range(2017,2027)];print(nm.ljust(16),*r,f'n{len(W)} win{100*(W>0).mean():.0f}' if len(W) else '',y)
if __name__=='__main__':
    with Pool(2) as p:A=[r for q in p.imap_unordered(one,K['N'],8) for r in q]
    pickle.dump(A,open('momo_p.pkl','wb'));say('NIFTY',nf.copy(),[])
    for ks in((5,),(10,),(5,10),(21,),(5,10,21)):
        for w in 'NBA':
            for rk,r in((8,'z'),(9,'ts')):T=[t for t in A if t[0] in ks and t[1]==w];say(f'{ks} {w} {r}',*port(T,rk))
