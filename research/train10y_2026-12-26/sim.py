import numpy as np,numba as nb,sys,itertools
W='/home/claude/w/'
z=np.load(W+'pan.npz');A=z['A'];FF=z['F'];IX=z['IX'];S=z['s'];DS=z['d'];N,T=A.shape[1:];O,H,L,C=A[:4]
X=np.load(W+'X.npy',mmap_mode='r')
NM='atr e20 e50 e200 hh20 ll20 hh55 ll55 hh250 ll250 vr pos r2 r14 comp cw bh bl er nr to ret1 ret20 ret60 ret120 gap'.split();K={n:i for i,n in enumerate(NM)}
x=lambda n:np.asarray(X[K[n]])
def lag(a,n=1):
    r=np.full_like(a,np.nan);r[:,n:]=a[:,:-n];return r
a=x('atr');c=C;o=O;h=H;l=L;fno=~np.isnan(FF[3]);liq=x('to')>5e7
ok=liq&(c>20)&~np.isnan(a)
up=(c>x('e200'))&(x('e20')>x('e50'));dn=(c<x('e200'))&(x('e20')<x('e50'));vr=x('vr');pos=x('pos');r1=x('ret1');comp=x('comp')
rd=(c>o);pc=lag(c);ph=lag(h);pl=lag(l)
SU={}
SU['CB']=(comp<.75)&(c>x('bh'))&(vr>1.5)&(pos>.6), (comp<.75)&(c<x('bl'))&(vr>1.5)&(pos<.4)
SU['B20']=(c>x('hh20'))&(vr>1.5)&(pos>.7)&up, (c<x('ll20'))&(vr>1.5)&(pos<.3)&dn
SU['B55']=(c>x('hh55'))&(vr>1.5)&(pos>.7), (c<x('ll55'))&(vr>1.5)&(pos<.3)
SU['B250']=(c>x('hh250'))&(vr>1.5)&(pos>.6), (c<x('ll250'))&(vr>1.5)&(pos<.4)
SU['FAKE']=(l<x('ll20'))&(c>x('ll20'))&(pos>.6)&rd, (h>x('hh20'))&(c<x('hh20'))&(pos<.4)&~rd
SU['PULL']=up&(pl<=lag(x('e20')))&(c>ph)&(pos>.6), dn&(ph>=lag(x('e20')))&(c<pl)&(pos<.4)
SU['RSI2']=(lag(x('r2'))<10)&(c>x('e200'))&(c>ph), (lag(x('r2'))>90)&(c<x('e200'))&(c<pl)
SU['FAST']=(r1>.05)&(r1<.16)&(vr>3)&(pos>.7), (r1<-.05)&(r1>-.16)&(vr>3)&(pos<.3)
SU['CRASH']=(r1<-.07)&(vr>3)&(pos>.5), (r1>.07)&(vr>3)&(pos<.5)
SU['NR7']=(x('nr')>0)&(c>ph)&(pos>.7)&up, (x('nr')>0)&(c<pl)&(pos<.3)&dn
SU['SIDE']=(x('er')<.2)&(np.abs(x('e20')/x('e50')-1)<.015)&(c<x('ll20')+.2*(x('hh20')-x('ll20')))&rd&(c>x('ll20')), (x('er')<.2)&(np.abs(x('e20')/x('e50')-1)<.015)&(c>x('hh20')-.2*(x('hh20')-x('ll20')))&~rd&(c<x('hh20'))
# retest: broke the 20-day level 2 to 10 days ago, came back to it today, held
rt=np.zeros((N,T),bool);rs=np.zeros((N,T),bool)
hh,ll=x('hh20'),x('ll20')
for q in range(2,11):
    LV=lag(hh,q);bk=lag(c,q)>LV;rt|=bk&(np.abs(l-LV)<.4*a)&(c>LV)&rd&(pos>.55)
    LV=lag(ll,q);bk=lag(c,q)<LV;rs|=bk&(np.abs(h-LV)<.4*a)&(c<LV)&~rd&(pos<.45)
SU['RETEST']=rt,rs
e20,e50,e200=x('e20'),x('e50'),x('e200');r20,r60,r120=x('ret20'),x('ret60'),x('ret120');gp=x('gap');r14=x('r14')
SU['BD']=(c>x('hh20'))&(vr>1.5)&(pos>.7), (c<x('ll20'))&(vr>1.5)&(pos<.3)&~((c>e20)&(c>e50))
SU['CROSS']=(e20>e50)&(lag(e20)<=lag(e50))&(c>e200), (e20<e50)&(lag(e20)>=lag(e50))&(c<e200)
SU['GOLDEN']=(e50>e200)&(lag(e50)<=lag(e200)), (e50<e200)&(lag(e50)>=lag(e200))
SU['GAPGO']=(gp>.02)&rd&(vr>2)&(pos>.6), (gp<-.02)&~rd&(vr>2)&(pos<.4)
SU['PB50']=(c>e200)&(e50>e200)&(l<=e50)&(c>e50)&rd&(pos>.6), (c<e200)&(e50<e200)&(h>=e50)&(c<e50)&~rd&(pos<.4)
SU['INSIDE']=(ph<lag(h,2))&(pl>lag(l,2))&(c>ph)&(pos>.7)&up, (ph<lag(h,2))&(pl>lag(l,2))&(c<pl)&(pos<.3)&dn
SU['RSI60']=(r14>60)&(lag(r14)<=60)&up, (r14<40)&(lag(r14)>=40)&dn
SU['MOM6']=(r120>.4)&(c>x('hh20'))&(pos>.6), (r120<-.3)&(c<x('ll20'))&(pos<.4)
SU['VCP']=(r120>.2)&(comp<.6)&(c>x('bh'))&(c>.85*x('hh250'))&(vr>1.3), (r120<-.2)&(comp<.6)&(c<x('bl'))&(c<1.15*x('ll250'))&(vr>1.3)
SU['LOWBASE']=(c<1.3*x('ll250'))&(c>x('hh55'))&(vr>2)&(pos>.6), (c>.8*x('hh250'))&(c<x('ll55'))&(vr>2)&(pos<.4)
SU['EXH']=(c/e20-1<-.12)&rd&(pos>.6)&(c>ph), (c/e20-1>.15)&~rd&(pos<.4)&(c<pl)
SU['RAND']=(np.random.default_rng(0).random((N,T))<.012), (np.random.default_rng(1).random((N,T))<.03)
KEYS=list(SU)
CB=[(1.,0,0,1),(2.,0,0,1),(1.,0,1.5,3),(2.,0,1.,3),(2.,0,0,3),(1.,0,2.,5),(2.,0,2.,5),(2.,0,0,5),(3.,0,0,5),(1.5,2.,0,10),(1.5,0,2.,10),(2.,0,2.,10),(3.,0,0,10),(3.,0,1.5,10),(1.5,2.,3.,20),(2.,2.,0,20),(2.,0,2.,20),(2.,0,3.,20),(3.,3.,0,20),(3.,0,0,20),(3.,0,1.5,20),(3.,0,2.,20),
(2.,3.,0,40),(2.,0,3.,40),(2.,0,0,40),(3.,3.,0,40),(3.,4.,0,40),(3.,0,0,40),(3.,0,2.,40),(3.,0,3.,40),(4.,4.,0,40),(4.,0,0,40),(3.,3.,0,90),(3.,4.,0,90),(3.,5.,0,90),(3.,0,3.,90),(3.,0,0,90),(4.,5.,0,90),(4.,6.,0,90),(4.,0,0,90),(5.,6.,0,90),(5.,0,0,90),(4.,5.,0,200),(4.,7.,0,200),(5.,7.,0,200)]
@nb.njit(parallel=True)
def sim(I,J,D,O,H,L,C,AT,CB,cost):
    n=len(I);m=len(CB);T=C.shape[1];R=np.full((n,m),np.nan,np.float32);X=np.full((n,m),-1,np.int16)
    for e in nb.prange(n):
        i,j,d=I[e],J[e],D[e];t=j+1
        while t<T and np.isnan(O[i,t]) and t<j+4:t+=1
        if t>=T or np.isnan(O[i,t]):continue
        en=O[i,t];a=AT[i,j]
        if (en-C[i,j])*d>1.*a or (en-C[i,j])*d<-1.*a:continue
        for q in range(m):
            s,tr,tg,hd=CB[q];per=s*a;st=en-d*per;best=en;nd=0;ex=np.nan;u=t;last=t
            tgp=en+d*tg*per if tg>0 else np.nan
            while u<T:
                if np.isnan(C[i,u]):
                    u+=1
                    if u-last>15:ex=C[i,last]*(1-d*.05);break    # stopped trading: leave 5% worse
                    continue
                last=u
                if (O[i,u]-st)*d<=0 and u>t:ex=O[i,u];break
                lo=L[i,u] if d>0 else H[i,u];hi=H[i,u] if d>0 else L[i,u]
                if (lo-st)*d<=0:ex=st;break
                if tg>0 and (hi-tgp)*d>=0:ex=tgp if (O[i,u]-tgp)*d<0 else O[i,u];break
                nd+=1
                if nd>=hd:ex=C[i,u];break
                if (C[i,u]-best)*d>0:best=C[i,u]
                if tr>0:
                    ns=best-d*tr*a
                    if (ns-st)*d>0:st=ns
                u+=1
            if np.isnan(ex):continue
            R[e,q]=((ex-en)*d-cost[e]*en)/per;X[e,q]=min(u,T-1)
    return R,X
def events():
    I,J,D,Q=[],[],[],[]
    for q,k in enumerate(KEYS):
        for d,m in zip((1,-1),SU[k]):
            g=m&ok&(fno if d<0 else True)
            i,j=np.where(g);I.append(i);J.append(j);D.append(np.full(len(i),d));Q.append(np.full(len(i),q))
    return tuple(np.concatenate(v) for v in (I,J,D,Q))
if __name__=='__main__':
    I,J,D,Q=events();cost=np.where(D>0,.0045,.0018);R,XD=sim(I,J,D,O,H,L,C,a.astype(float),np.array(CB,float),cost)
    np.savez(W+'ev.npz',I=I,J=J,D=D,Q=Q,R=R,XD=XD,fno=fno[I,J]);yr=np.array([int(d[:4]) for d in DS])[J];print(len(I),len(CB))
    for q,k in enumerate(KEYS):
        for d in(1,-1):
            g=(Q==q)&(D==d);r=R[g];tr=yr[g]<=2019
            if g.sum()<50:print(k,d,g.sum());continue
            b=np.nanargmax(np.nanmean(r[tr],0));p=r[~tr][:,b];p=p[~np.isnan(p)];al=np.nanmean(r[~tr],0)
            print(f"{k:7s}{d:+d} n={g.sum():6d} best on 2016-19 {CB[b]} train {np.nanmean(r[tr][:,b]):+.3f} test {p.mean():+.3f} win {100*(p>0).mean():.0f}% pf {p[p>0].sum()/-p[p<0].sum():.2f} median exit {np.median(al):+.3f}")
