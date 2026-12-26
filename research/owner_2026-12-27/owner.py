"""The owner's rule of 27 Dec 05:03. A level breaks and a strong decision candle closes beyond it; in the minute the next candle passes its high (low), CALL (PUT); stop behind the newest demand (supply); out when the momentum is confirmed to be over."""
import numpy as np,numba as nb,itertools,pickle
from brk import prep,LOT,LEV,W
FIL=['हर','compression','accum','comp+acc','engine','engine+comp'];STP=['decision candle','recent zone','nearer of both','half ATR'];EXN=['hold 3:15','1 small candle','2 small candles','3 no new high','prev low broken','strong opposite','2 of 4 signs','3 of 4 signs','zone trail','2of4 after 1R + zone trail','perfect (hindsight)']
def extra(P,q=None):
    h,l,c,o,A=(P[k] for k in'hlcoA');n,B=c.shape;tf=P['tf'];w=12 if tf<15 else 6;z=np.load(P['ix']+'.npz');V=z['V'].reshape(n,B,tf).sum(2);oi=(z['OI'][:,1]-z['OI'][:,0]);R=np.full((n,B),np.nan);up=np.zeros((n,B),int);dn=up.copy()
    for b in range(w,B):
        H,L=h[:,b-w:b],l[:,b-w:b];a=w//2;R[:,b]=(H.max(1)-L.min(1))/A[:,b-1]
        x=oi[:,b*tf-1];v=(V[:,b]>1.3*V[:,b-w:b].mean(1)).astype(int)
        lo,hi=L[:,:a].min(1),H[:,:a].max(1);sp=((L[:,a:]<lo[:,None])&(c[:,b-w+a:b]>lo[:,None])).any(1);ut=((H[:,a:]>hi[:,None])&(c[:,b-w+a:b]<hi[:,None])).any(1)
        up[:,b]=(x>0).astype(int)+v+sp+(L[:,a:].min(1)>=lo);dn[:,b]=(x<0).astype(int)+v+ut+(H[:,a:].max(1)<=hi)
    if q is None:q=np.nanquantile(R[P['day']<'2025'],.25)
    P.update(comp=R<=q,up=up>=3,dn=dn>=3,V=V,q=q);
    # newest confirmed swing low and high (two candles each side) by candle
    SL=np.full((n,B),np.nan);SH=SL.copy()
    for d in range(n):
        a=b_=np.nan
        for b in range(4,B):
            j=b-2
            if l[d,j]==l[d,j-2:j+3].min():a=l[d,j]
            if h[d,j]==h[d,j-2:j+3].max():b_=h[d,j]
            SL[d,b],SH[d,b]=a,b_
    P['SL'],P['SH']=SL,SH;return P
@nb.njit(cache=True)
def sim(S,O,C,K0,step,lot,tf,o,h,l,c,A,V,SL,SH,cu,cd,PH,PL,PC,PC2,adr,ctx,watch,stop,ex,mx,risk):
    n,B=c.shape;R=[]
    for d in range(15,n):
        free=0;k=0
        for b in range(2,B-1):
            i=(b+1)*tf-1
            if i>=320 or k>=mx:break
            if i<free:continue
            s=1 if cu[d,b] else -1 if cd[d,b] else 0
            if s==0:continue
            trig=h[d,b] if s>0 else l[d,b];inv=l[d,b] if s>0 else h[d,b];m0=-1
            for m in range(i+1,min(i+1+watch*tf,330)):
                if (S[d,m]-inv)*s<0:break
                if (S[d,m]-trig)*s>0:m0=m;break
            if m0<0:continue
            x0=S[d,m0];a=A[d,b];at=np.round(x0/step)*step
            if ctx:
                if not (x0-(PH[d]+PL[d])/2)/max(PH[d]-PL[d],1e-9)*s>1:continue
                if s>0 and not((o[d,0]-PC[d])/adr[d]<.3 and (PC[d]-PC2[d])/adr[d]<.6):continue
                j=int(round((at-K0[d])/step))
                if j<0 or j>63 or not (C[d,0,j,m0]+C[d,1,j,m0])/x0*100<1:continue
            q1=inv-s*.05*a;zz=SL[d,b] if s>0 else SH[d,b];q2=zz-s*.05*a if np.isfinite(zz) and (x0-zz)*s>0 else q1
            q=q1 if stop==0 else q2 if stop==1 else (max(q1,q2) if s>0 else min(q1,q2)) if stop==2 else x0-s*.5*a
            dist=min(max((x0-q)*s,.3*a),4*a);K=at-s*2*step;j=int(round((K-K0[d])/step));cp=0 if s>0 else 1;t=m0+1
            if j<0 or j>63:continue
            e=O[d,cp,j,t]
            if not np.isfinite(e):e=C[d,cp,j,m0]
            if not np.isfinite(e) or e<3:continue
            sl=max(.05,.0025*e);e2=e+sl;per=min(.65*dist,e)+2*sl+.0035*e;N=int(risk/(per*lot+47.2/3))
            if N<1:continue
            st=x0-s*dist;top=x0;m=t;best=e2;bm=t;small=noh=0;br=h[d,b]-l[d,b];sr=br;nr=1;sv=V[d,b];hit=0
            while m<360:
                y=S[d,m];iv=(y-K)*s;p=C[d,cp,j,m]
                if not p>iv:p=max(iv,p if np.isfinite(p) else 0.)
                if p>best:best=p;bm=m
                if (y-top)*s>0:top=y
                if (y-st)*s<=0 and ex!=10:hit=1;break
                if ex==10 and (y-st)*s<=0:hit=1;break
                g=(top-x0)*s
                if m%tf==tf-1 and m//tf>b+1:
                    z=m//tf;r=h[d,z]-l[d,z];av=sr/nr;av2=sv/nr;sm=r<.5*av;small=small+1 if sm else 0
                    new=((h[d,z]-h[d,z-1]) if s>0 else (l[d,z-1]-l[d,z]))>0;noh=0 if new else noh+1
                    pb=((c[d,z]-l[d,z-1]) if s>0 else (h[d,z-1]-c[d,z]))<0;op=(c[d,z]-o[d,z])*s<-.6*a
                    sg=int(sm)+int(noh>=2)+int(V[d,z]<.6*av2)+int((c[d,z]-c[d,z-1])*s<0)
                    if g>0 and new:sr+=r;nr+=1;sv+=V[d,z]
                    if ex in(8,9):
                        zz=SL[d,z] if s>0 else SH[d,z];v=zz-s*.05*a
                        if np.isfinite(zz) and (v-st)*s>0 and (y-v)*s>0:st=v
                    out=(ex==1 and sm) or (ex==2 and small>=2) or (ex==3 and noh>=3) or (ex==4 and pb) or (ex==5 and op) or (ex==6 and sg>=2) or (ex==7 and sg>=3) or (ex==9 and sg>=2 and g>=dist)
                    if out:hit=3;break
                m+=1
            if ex==10 and best>e2:x=best;z=bm+1
            else:
                z=min(m+1,374);x=O[d,cp,j,z]
                if not np.isfinite(x):x=C[d,cp,j,z]
                iv=(S[d,z-1]-K)*s
                if not x>iv:x=max(iv,x if np.isfinite(x) else 0.)
            qty=N*lot;pnl=(x-max(.05,.0025*x)-e2)*qty-.00175*(e+x)*qty-47.2
            R.append((float(d),float(s),pnl,(best-e2)*qty,float(t),float(z),float(hit),(S[d,z-1]-x0)*s,(top-x0)*s,dist,(x0-inv)*s));free=z;k+=1
    return R
KEY='S O C K0 step'.split();K2='o h l c A V SL SH'.split();K3='PH PL PC PC2 adr'.split()
def go(P,lev=7,dec=1,fil=0,watch=1,stop=0,ex=4,mx=4,risk=3000.):
    u,v=P['cu'][lev]&P['dec'][dec],P['cd'][lev]&P['dec'][dec]
    if fil in(1,3,5):u,v=u&P['comp'],v&P['comp']
    if fil in(2,3):u,v=u&P['up'],v&P['dn']
    return np.array(sim(*[P[k] for k in KEY],LOT[P['ix']],P['tf'],*[P[k] for k in K2],u,v,*[P[k] for k in K3],int(fil>=4),watch,stop,ex,mx,risk)).reshape(-1,11)
def stat(PP,L):
    R=np.concatenate(L);day=np.concatenate([P['day'][r[:,0].astype(int)] for P,r in zip(PP,L)]);y=R[:,2];out={}
    for n,g in(('all',day>'0'),('old',day<'2025'),('new',day>='2025')):
        x=y[g];u,i=np.unique(day[g],return_inverse=True);z=np.bincount(i,x) if len(x) else np.zeros(1);cu=np.cumsum(z);dd=float((np.maximum.accumulate(np.r_[0,cu])-np.r_[0,cu]).max()) if len(x) else 0
        out[n]=dict(n=len(x),win=round(100*float((x>0).mean())) if len(x) else 0,avg=float(x.mean()) if len(x) else 0,tot=float(x.sum()),t=float(z.mean()/max(z.std(),1e-9)*len(z)**.5),dd=dd,worst=float(x.min()) if len(x) else 0,pts=float(R[g,7].mean()) if len(x) else 0,mpts=float(R[g,8].mean()) if len(x) else 0,dist=float(R[g,9].mean()) if len(x) else 0)
    return out
def f(k,r):tf,lev,dec,fil,w,s,e=k;return '%2dm %-5s d%d %-11s w%d %-15s %-26s'%(tf,LEV[lev],dec,FIL[fil],w,STP[s],EXN[e])+' '.join('| %s n%5d win%3d avg%6.0f tot%9.0f t%5.1f dd%7.0f'%(n,*[r[n][q] for q in('n','win','avg','tot','t','dd')]) for n in('old','new'))
if __name__=='__main__':
    A={}
    for tf in(3,5,15):
        PP=[];q=None
        for ix in LOT:P=extra(prep(ix,tf),q);q=P['q'];PP.append(P)
        for k in itertools.product(range(8),(1,2),range(6),(1,3),range(4),range(11)):A[(tf,)+k]=stat(PP,[go(P,*k) for P in PP])
        print('done',tf,len(A),flush=True)
    pickle.dump(A,open('owner.pkl','wb'))
