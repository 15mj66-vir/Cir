import numpy as np
exec(open("ph.py").read().split("LONG=[")[0].replace("cache=True",""))
z=np.load('ph.npz');SG,P,RR,U,sz,S=(z[k] for k in('SG','P','RR','U','sz','S'));S=list(S);cut=int(np.searchsorted(ds,'20220101'))
mon=np.array([int(d[:4])*12+int(d[4:6]) for d in ds]);n=I[3].copy()
for t in range(1,T):
    if np.isnan(n[t]):n[t]=n[t-1]
n[0]=n[~np.isnan(n)][0] if np.isnan(n[0]) else n[0];n=np.nan_to_num(n,nan=n[~np.isnan(n)][0]);a,b,c2=sm(n,10),sm(n,20),sm(n,200)
with np.errstate(invalid='ignore'):
    F=dict(all=np.ones(T,bool),qulla=(a>b)&(a>sh(a))&(b>sh(b)),notq=a<=b,ptj=n>c2,below200=n<c2)
R1=np.full((3,N,T),np.nan,np.float32);dev=np.full((N,T),np.nan,np.float32)
for i in range(N):
    q=np.where(~np.isnan(A[3,i]))[0]
    if len(q)<260:continue
    c=A[3,i,q]
    for k,m in enumerate((21,63,126)):R1[k,i,q]=c/sh(c,m)-1
    dev[i,q]=c/sm(c,25)-1
rk=np.zeros((N,T),bool)
for t in range(T):
    u=np.where(U[:,t])[0]
    if len(u)<60:continue
    for k in range(3):
        x=np.nan_to_num(R1[k,u,t],nan=-9);rk[u[np.argsort(-x)[:max(3,len(u)//50)]],t]=True
lead=np.zeros_like(rk)
for k in range(1,16):lead[:,k:]|=rk[:,:-k]
B=np.array([np.nanmean(np.where(U,RR[0,e],np.nan),0) for e in range(4)])
fresh=lambda m:m&~np.c_[np.zeros((N,1),bool),m[:,:-1]]
with np.errstate(invalid='ignore'):
    M={'kull_breakout(top2%+tight)':(SG[S.index('qulla')]|SG[S.index('vcp')])&lead,'leader+pullback(Luk)':SG[S.index('luk')]&lead,'leader+rsi2dip':SG[S.index('connors')]&lead,'BNF -15%':fresh(U&(dev<-.15)),'BNF -20%':fresh(U&(dev<-.20)),'BNF -25%':fresh(U&(dev<-.25)),'manas(3m 30%+,tight)':SG[S.index('qulla')],'ep':SG[S.index('ep')]}
for k in('turtle20','turtle55','high52','oneil','vcp','connors','minerv','superT','mom12','rsi40','stage2','lowvol'):M[k]=SG[S.index(k)]
E=['1:2','trl','5d','20d']
def st(r,b,m):
    if len(r)<15:return f'n{len(r)}'
    u,k=np.unique(m,return_inverse=True);d=r-b;y=np.bincount(k,d-d.mean());te=d.mean()/max(np.sqrt((y**2).sum())/len(d),1e-9);return f'n{len(r):5d} w{100*(r>0).mean():3.0f} pf{r[r>0].sum()/max(-r[r<0].sum(),1e-9):5.2f} avg{r.mean():+.2f} ed{d.mean():+.2f} te{te:+.1f}'
for k,m in M.items():
    I_,T_=np.where(m)
    for f in('all','qulla','notq','ptj','below200'):
        g=F[f][T_]
        for e in(1,3) if not k.startswith('BNF') else (2,3):
            r=RR[0,e][I_,T_];ok=g&np.isfinite(r);x=ok&(T_<cut-20);y=ok&(T_>=cut);print(f'{k:27s}{f:9s}{E[e]}',st(r[x],B[e][T_[x]],mon[T_[x]]),'|',st(r[y],B[e][T_[y]],mon[T_[y]]))
