import numpy as np, numba as nb, datetime as dt, json, sys
z=np.load('pan.npz');A=z['A'].astype(np.float64);I=z['I'];ds=z['d'];N,T=A.shape[1:]
# ---- compact each name to its own traded days, compute there, put back
@nb.njit(cache=True)
def ema(x,n):
    r=np.empty(len(x));a=2/(n+1);r[0]=x[0]
    for i in range(1,len(x)):r[i]=r[i-1]+a*(x[i]-r[i-1])
    return r
@nb.njit(cache=True)
def wil(x,n):
    r=np.empty(len(x));r[0]=x[0]
    for i in range(1,len(x)):r[i]=r[i-1]+(x[i]-r[i-1])/n
    return r
@nb.njit(cache=True)
def rmx(x,n,s):                       # max of last n (s=1) or min (s=-1), NaN before n
    r=np.full(len(x),np.nan)
    for i in range(n-1,len(x)):
        m=x[i]
        for j in range(i-n+1,i): 
            if x[j]*s>m*s:m=x[j]
        r[i]=m
    return r
def sm(x,n):
    r=np.full(len(x),np.nan);c=np.cumsum(np.r_[0,x])
    if len(x)>=n:r[n-1:]=(c[n:]-c[:-n])/n
    return r
def sh(x,k=1):
    r=np.full(len(x),np.nan)
    if len(x)>k:r[k:]=x[:-k]
    return r
def rsi(c,n):
    d=np.diff(c,prepend=c[0]);u,w=wil(np.maximum(d,0),n),wil(np.maximum(-d,0),n);return 100*u/np.maximum(u+w,1e-12)
@nb.njit(cache=True)
def supert(h,l,c,a):
    n=len(c);m=(h+l)/2;u=m+3*a;d=m-3*a;r=np.ones(n)
    for i in range(20,n):
        pu,pd,k=u[i-1],d[i-1],c[i-1]
        if not(u[i]<pu or k>pu):u[i]=pu
        if not(d[i]>pd or k<pd):d[i]=pd
        r[i]=1 if c[i]>pu else -1 if c[i]<pd else r[i-1]
    return r
@nb.njit(cache=True)
def sim(o,h,l,c,at,s,cost,ok):
    """R after costs of a trade opened at the next open, for four exits; stop two ATR away."""
    n=len(c);R=np.full((4,n),np.nan)
    for t in range(n-1):
        if not ok[t] or not at[t]>0:continue
        e=o[t+1];r=2*at[t];st=e-s*r
        if r/e>.25 or r/e<.01:continue
        k=cost*e/r
        # 0: target 1:2, 40 days
        for q in range(4):
            mx=(40,120,5,20)[q];p=st;top=e;x=np.nan;last=min(n-1,t+mx)
            for i in range(t+1,last+1):
                lo=l[i] if s>0 else h[i];hi=h[i] if s>0 else l[i]
                if (lo-p)*s<=0:x=o[i] if (o[i]-p)*s<0 and i>t+1 else p;break
                if q==0 and (hi-(e+s*2*r))*s>=0:x=o[i] if (o[i]-(e+s*2*r))*s>0 and i>t+1 else e+s*2*r;break
                if q==1:
                    if (c[i]-top)*s>0:top=c[i]
                    np_=top-s*3*at[i]
                    if (np_-p)*s>0:p=np_
            if x!=x:
                if t+mx>n-1 and n-1-t<mx//2:continue      # too recent to judge
                x=c[last]
            R[q,t]=(x-e)*s/r-k
    return R
LONG=['turtle20','turtle55','high52','oneil','vcp','qulla','ep','luk','connors','minerv','rsi40','hammer','keltner','superT','mom_dip','mean_rev','sweep','rsi_div','triangle','vol_dry','ema_x','choch','thrust','spring','stage2','capit','mom12','lowvol']
SHORT=['s_brk20','s_brk55','s_rsi2','s_rally','s_upthr','s_climax','s_gap','s_superT','s_stage4','s_break_low52']
S=LONG+SHORT;PH=['compression','accumulation','momentum','exhaustion_up','distribution','markdown','exhaustion_down','range']
SG=np.zeros((len(S),N,T),bool);P=np.full((N,T),-1,np.int8);RR=np.full((2,4,N,T),np.nan,np.float32);U=np.zeros((N,T),bool);MO=np.full((N,T),np.nan,np.float32);VO=MO.copy()
to=np.where(np.isnan(A[5]),0,A[5]);med=np.zeros((N,T),np.float32)
for i in range(N):
    q=np.where(~np.isnan(A[3,i]))[0]
    if len(q)<260:continue
    o,h,l,c,v,tv=(A[k,i,q] for k in range(6));n=len(c);pc=np.r_[c[0],c[:-1]];tr=np.maximum(h-l,np.maximum(abs(h-pc),abs(l-pc)));at=wil(tr,14)
    e20,e50,e200=ema(c,20),ema(c,50),ema(c,200);H=lambda k:sh(rmx(h,k,1));L=lambda k:sh(rmx(l,k,-1));h20,l20,h55,l55,h250,l250=H(20),L(20),H(55),L(55),H(250),L(250);r2,r14=rsi(c,2),rsi(c,14);v20=sh(sm(v,20));vr=v/np.maximum(v20,1);cp=(c-l)/np.maximum(h-l,1e-9);up=c>e200;dn=c<e200
    roc=lambda k:c/sh(c,k)-1;r60=roc(60);sd=np.sqrt(np.maximum(sm(c*c,20)-sm(c,20)**2,0))/c;lo15=np.full(n,np.nan)
    if n>=250:
        w=np.lib.stride_tricks.sliding_window_view(sd,250);lo15[249:]=np.quantile(np.nan_to_num(w,nan=9),.15,axis=1)
    rg=lambda k:(rmx(h,k,1)-rmx(l,k,-1));rng60=rg(60)/c;ud=np.diff(c,prepend=c[0]);uv,dv=sm(v*(ud>0),50),sm(v*(ud<0),50);ad=uv/np.maximum(dv,1);ext=(c-e20)/at;m=np.full(n,np.nan);x12=sh(c,21)/sh(c,250)-1;lr=np.diff(np.log(c),prepend=np.log(c[0]));vol=np.sqrt(np.maximum(sm(lr*lr,60),0))
    with np.errstate(invalid='ignore'):
        comp=(sd<=lo15)&(rg(10)<.6*rg(50))
        p=np.full(n,7,np.int8)
        p[(c<e50)&(e50<e200)&(r60<-.1)]=5
        p[(c>.85*h250)&(abs(r60)<.08)&(ad<.95)]=4
        p[(c<.8*h250)&(rng60<np.minimum(.35,14*at/c))&(ad>1.1)&(c>.97*e50)]=1
        p[(c>e20)&(e20>e50)&(e50>e200)&(r60>.1)]=2
        p[comp]=0
        p[(ext>3.5)&((vr>2)|(r14>80))]=3
        p[(ext<-3.5)|(r14<22)]=6
        cross=lambda a,b:(a>b)&~(sh(a)>sh(b))
        g=c>o;tight=sh(rg(10))<.6*sh(rg(50));st=supert(h,l,c,at.copy());e150=sm(c,150);D={}
        D['turtle20']=cross(c,h20);D['turtle55']=cross(c,h55);D['high52']=cross(c,h250);D['oneil']=cross(c,h55)&(vr>1.5)&up&(cp>.6)
        D['vcp']=cross(c,H(10))&tight&(e50>e200)&up&(vr>1.3);D['qulla']=cross(c,H(10))&tight&(sh(r60)>.3);D['ep']=(o>1.05*pc)&(vr>3)&(cp>.5)
        D['luk']=(e20>e50)&(e50>e200)&(l<=e20)&(c>e20)&g&(c>sh(h));D['connors']=up&(r2<10);D['minerv']=(r2<10)&(c>e50)&(e50>e150)&(e150>e200)&(c>1.3*l250)&(c>.75*h250)
        D['rsi40']=up&(e50>e200)&(r14>40)&(sh(r14)<=40);D['hammer']=up&(np.minimum(o,c)-l>2*abs(c-o))&(h-np.maximum(o,c)<.3*(h-l))&(l<L(10));D['keltner']=up&g&(l<e20-2*at)
        D['superT']=up&(st==1)&(sh(st)==-1);D['mom_dip']=up&(c>.95*h250)&(r2<15);D['mean_rev']=up&(c<.95*pc);D['sweep']=(l<l55)&(c>l55)&g
        D['rsi_div']=(l<l20)&(r14>rmx(r14,20,-1)+3)&g;D['triangle']=up&(c>H(10))&(H(10)<sh(H(10),10))&(L(10)>sh(L(10),10));D['vol_dry']=up&(v<.6*v20)&(c>e50)&(c<e20)
        D['ema_x']=cross(e20,e50)&up;D['choch']=(e20<e50)&cross(c,h20);D['thrust']=c-pc>2*sh(at);D['spring']=(l<L(40))&(c>L(40))&(cp>.6)&(vr>1.2)&(rng60<.35)
        D['stage2']=cross(c,e150)&(e150>=sh(e150,20)*.99)&(vr>1.5);D['capit']=(sh(ext)<-3)&g&(c>sh(h)*.995)
        D['s_brk20']=cross(-c,-l20);D['s_brk55']=cross(-c,-l55);D['s_rsi2']=dn&(r2>90);D['s_rally']=(e20<e50)&(e50<e200)&(h>=e20)&(c<e20)&~g&(c<sh(l));D['s_upthr']=(h>H(40))&(c<H(40))&(cp<.4)&(vr>1.2)
        D['s_climax']=(sh(ext)>3)&~g&(c<sh(l)*1.005);D['s_gap']=(o<.95*pc)&(vr>3)&(cp<.5);D['s_superT']=dn&(st==-1)&(sh(st)==1);D['s_stage4']=cross(-c,-e150)&(e150<=sh(e150,20)*1.01)&(vr>1.5);D['s_break_low52']=cross(-c,-l250)
    age=np.arange(n)>=250;md=np.full(n,0.)
    if n>=60:md[59:]=np.median(np.lib.stride_tricks.sliding_window_view(tv,60),1)
    med[i,q]=md;ok=age&(md>5e7)&(c>20);U[i,q]=ok;P[i,q]=np.where(ok,p,-1);MO[i,q]=x12;VO[i,q]=vol
    for a,k in enumerate(S):
        if k in D:
            y=D[k]&ok;k5=sm(sh(y.astype(float))[np.arange(n)]if 0 else np.r_[0,y[:-1]].astype(float),5);SG[a,i,q]=y&~(np.nan_to_num(k5)>1e-9)
    RR[0][:,i,q]=sim(o,h,l,c,at,1,.0035,ok);RR[1][:,i,q]=sim(o,h,l,c,at,-1,.002,ok)
# month-end ranks and the shortable names (the 200 most traded)
mon=np.array([d[:6] for d in ds]);me=np.r_[mon[1:]!=mon[:-1],False];sz=np.zeros((N,T),bool)
for t in range(T):
    u=np.where(U[:,t])[0]
    if len(u)<60:continue
    sz[u[np.argsort(-med[u,t])[:200]],t]=True
    if me[t]:
        x=u[np.isfinite(MO[u,t])];SG[S.index('mom12'),x[np.argsort(-MO[x,t])[:30]],t]=True;x=u[np.isfinite(VO[u,t])];SG[S.index('lowvol'),x[np.argsort(VO[x,t])[:30]],t]=True
SG[len(LONG):]&=sz[None]
# market state known at the close of the signal day
n=I[3].copy();v=I[4].copy()
for a in(n,v):
    for t in range(1,T):
        if np.isnan(a[t]):a[t]=a[t-1]
f=np.where(~np.isnan(n))[0][0];n[:f]=n[f];s50,s200=sm(n,50),sm(n,200);tr=np.where((n>s50)&(s50>s200),0,np.where((n<s50)&(n<s200),2,1));tr[np.isnan(s200)]=-1
v[np.isnan(v)]=np.nanmedian(v);hv=np.array([v[t]>np.median(v[max(0,t-250):t+1])for t in range(T)]).astype(int)
np.savez_compressed('ph.npz',SG=SG,P=P,RR=RR,U=U,sz=sz,tr=tr,hv=hv,d=ds,S=np.array(S),PH=np.array(PH),nl=len(LONG))
print('names/day',U.sum(0)[260::400],'phase share',{PH[k]:round(float((P==k).sum()/(P>=0).sum()),3)for k in range(8)});print('days: up,side,down',[(tr==k).sum()for k in range(3)],'high vix',hv.mean());print({k:int(SG[a].sum())for a,k in enumerate(S)})
