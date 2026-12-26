"""The owner's rule of 27 Dec 04:43: a decision candle breaks out -> in on the very next candle -> out on a rejection candle or where the momentum ends."""
import numpy as np,numba as nb,itertools,pickle,sys
W=375;LOT=dict(NIFTY=65,SENSEX=20)
LEV=['box6','box12','box24','orb15','orb30','pdHL','swing','any'];EXI=['rejection','rej+confirm','ema9','rej or strong opp','prev low broken','3 no new high','trail6','rej after 1R','ema21','rejconf after 2R else trail6','trail3','trail6 till 3:15 +rej 3R']
def candles(S,tf):
    n=len(S);b=W//tf;X=S.reshape(n,b,tf);c=X[:,:,-1];o=np.concatenate([X[:,:1,0],c[:,:-1]],1);return o,np.maximum(X.max(2),o),np.minimum(X.min(2),o),c
def ema(x,k):
    y=x.ravel().copy();a=2/(k+1)
    for i in range(1,len(y)):y[i]=y[i-1]+a*(y[i]-y[i-1])
    return y.reshape(x.shape)
def fill(P):
    P=P.astype(np.float32).copy();idx=np.where(np.isfinite(P),np.arange(P.shape[-1],dtype=np.int32),0);np.maximum.accumulate(idx,-1,out=idx);return np.take_along_axis(P,idx,-1)
def prep(ix,tf):
    z=np.load(ix+'.npz');S=z['S'];o,h,l,c=candles(S,tf);n,B=c.shape;pc=np.concatenate([c[:,:1],c[:,:-1]],1);tr=(np.maximum(h,pc)-np.minimum(l,pc)).ravel();q=np.r_[0,np.cumsum(tr)];i=np.arange(len(tr));a=np.maximum(i-B+1,0);A=((q[i+1]-q[a])/(i+1-a)).reshape(n,B)
    PH=np.r_[np.nan,h.max(1)[:-1]];PL=np.r_[np.nan,l.min(1)[:-1]];PC=np.r_[np.nan,c[:-1,-1]];PC2=np.r_[np.nan,np.nan,c[:-2,-1]];r=h.max(1)-l.min(1);adr=np.array([r[max(d-14,0):d].mean() if d else np.nan for d in range(n)])
    U=np.full((len(LEV),n,B),np.nan);D=U.copy()
    for k,m in((0,6),(1,12),(2,24)):
        for b in range(m,B):U[k,:,b]=h[:,b-m:b].max(1);D[k,:,b]=l[:,b-m:b].min(1)
    for k,m in((3,15//tf),(4,30//tf)):U[k,:,m:]=h[:,:m].max(1)[:,None];D[k,:,m:]=l[:,:m].min(1)[:,None]
    U[5]=PH[:,None];D[5]=PL[:,None]
    for d in range(n):
        H=L=np.nan
        for b in range(4,B):
            j=b-3
            if j>=2 and h[d,j]==h[d,j-2:j+3].max():H=h[d,j]
            if j>=2 and l[d,j]==l[d,j-2:j+3].min():L=l[d,j]
            U[6,d,b]=H;D[6,d,b]=L
    rg=np.maximum(h-l,1e-9);body=np.abs(c-o)
    cu=np.zeros((len(LEV),n,B),bool);cd=cu.copy();p=np.concatenate([o[:,:1],c[:,:-1]],1)
    for k in range(7):cu[k]=(c>U[k])&(p<=U[k]);cd[k]=(c<D[k])&(p>=D[k])
    cu[7]=cu[:7].any(0);cd[7]=cd[:7].any(0)
    dec=[np.ones_like(c,bool),(body>=.6*rg)&(rg>=A),(body>=.7*rg)&(rg>=1.5*A)]
    ru=((h-np.maximum(o,c))>=.5*rg)&(rg>=.7*A);rd=((np.minimum(o,c)-l)>=.5*rg)&(rg>=.7*A)   # rejection at the top, at the bottom
    return dict(ix=ix,tf=tf,day=z['day'],S=S,O=z['O'],C=fill(z['C']),K0=z['K0'],step=float(z['step']),o=o,h=h,l=l,c=c,A=A,cu=cu,cd=cd,dec=dec,ru=ru,rd=rd,e9=ema(c,9),e21=ema(c,21),PH=PH,PL=PL,PC=PC,PC2=PC2,adr=adr)
@nb.njit(cache=True)
def sim(S,O,C,K0,step,lot,tf,o,h,l,c,A,cu,cd,ru,rd,e9,e21,PH,PL,PC,PC2,adr,ctx,ex,stop,mx,risk,cut):
    n,B=c.shape;R=[]
    for d in range(15,n):
        free=0;k=0
        for b in range(2,B):
            i=(b+1)*tf-1;m0=i+1
            if m0>=325 or k>=mx:break
            if m0<free:continue
            s=1 if cu[d,b] else -1 if cd[d,b] else 0
            if s==0:continue
            x0=S[d,i];a=A[d,b];at=np.round(x0/step)*step
            if ctx:
                ot=(x0-(PH[d]+PL[d])/2)/max(PH[d]-PL[d],1e-9)*s
                if not ot>1:continue
                if s>0 and not((o[d,0]-PC[d])/adr[d]<.3 and (PC[d]-PC2[d])/adr[d]<.6):continue
                j=int(round((at-K0[d])/step))
                if j<0 or j>63:continue
                if not (C[d,0,j,i]+C[d,1,j,i])/x0*100<1:continue
            q=(l[d,b] if s>0 else h[d,b])-s*.1*a
            dist=min(max((x0-q)*s,(.6,2.5,1.,1.5,2.)[stop]*a),3.5*a) if stop!=1 else 2.5*a
            K=at-s*2*step;j=int(round((K-K0[d])/step));cp=0 if s>0 else 1
            if j<0 or j>63:continue
            e=O[d,cp,j,m0]
            if not np.isfinite(e):e=C[d,cp,j,i]
            if not np.isfinite(e) or e<3:continue
            e2=e+max(.05,.0025*e);per=min(.65*dist,e)+2*max(.05,.0025*e)+.0035*e;N=int(risk/(per*lot+47.2/3))
            if N<1:continue
            st=x0-s*dist;top=x0;m=m0;rejlev=np.nan;noh=0;best=e2;hit=0
            while m<360:
                y=S[d,m];p=C[d,cp,j,m];iv=(y-K)*s
                if not p>iv:p=max(iv,p if np.isfinite(p) else 0.)
                best=max(best,p);nt=(y-top)*s>0
                if nt:top=y
                if (y-st)*s<=0:hit=1;break
                if p-e2<=-cut*per:hit=2;break
                g=(top-x0)*s
                if ex in(6,9,11):
                    v=top-s*6*a
                    if (v-st)*s>0:st=v
                if ex==10:
                    v=top-s*3*a
                    if (v-st)*s>0:st=v
                if m%tf==tf-1 and m//tf>b:
                    z=m//tf;rej=ru[d,z] if s>0 else rd[d,z];ext=h[d,z] if s>0 else l[d,z]
                    near=(top-ext)*s<.3*a            # the wick is at the end of the move, not somewhere in the middle
                    rej=rej and near;opp=(c[d,z]-o[d,z])*s<-.7*a
                    lowz=l[d,z] if s>0 else h[d,z];prev=l[d,z-1] if s>0 else h[d,z-1]
                    noh=0 if (ext-(h[d,z-1] if s>0 else l[d,z-1]))*s>0 else noh+1
                    conf=np.isfinite(rejlev) and (c[d,z]-rejlev)*s<0
                    out=False
                    if ex==0:out=rej
                    elif ex==1:out=conf
                    elif ex==2:out=(c[d,z]-e9[d,z])*s<0
                    elif ex==3:out=rej or opp
                    elif ex==4:out=(c[d,z]-prev)*s<0
                    elif ex==5:out=noh>=3
                    elif ex==7:out=rej and g>=dist
                    elif ex==8:out=(c[d,z]-e21[d,z])*s<0
                    elif ex==9:out=conf and g>=2*dist
                    elif ex==11:out=rej and g>=3*dist
                    if rej:rejlev=lowz
                    if out:hit=3;break
                m+=1
            z=min(m+1,374);x=O[d,cp,j,z]
            if not np.isfinite(x):x=C[d,cp,j,z]
            iv=(S[d,z-1]-K)*s
            if not x>iv:x=max(iv,x if np.isfinite(x) else 0.)
            qty=N*lot;pnl=(x-max(.05,.0025*x)-e2)*qty-.00175*(e+x)*qty-47.2
            R.append((float(d),float(s),pnl,(best-e2)*qty,float(m0),float(z),float(hit),(S[d,z-1]-x0)*s,(top-x0)*s,dist))
            free=z;k+=1
    return R
KEY='S O C K0 step'.split();KEY2='o h l c A'.split();KEY3='ru rd e9 e21 PH PL PC PC2 adr'.split()
def go(P,lev=7,dec=1,ctx=0,ex=0,stop=0,mx=4,risk=3000.,cut=1.25):
    R=sim(*[P[k] for k in KEY],LOT[P['ix']],P['tf'],*[P[k] for k in KEY2],P['cu'][lev]&P['dec'][dec],P['cd'][lev]&P['dec'][dec],*[P[k] for k in KEY3],ctx,ex,stop,mx,risk,cut)
    return np.array(R).reshape(-1,10)
def line(t,L):
    R=np.concatenate([r for r in L]);day=np.concatenate([P['day'][r[:,0].astype(int)] for P,r in zip(PP,L)]);y=R[:,2]
    a=day<'2025';l6=day>='2026-08-18';w=y>0
    return dict(t=t,n=len(y),win=100*w.mean() if len(y) else 0,avg=y.mean() if len(y) else 0,old=y[a].sum(),new=y[~a].sum(),tot=y.sum(),l60=y[l6].sum(),n60=int(l6.sum()),cap=100*y[w].sum()/max(R[w,3].sum(),1))
def show(r):print('%-62s n%6d win%3.0f avg%6.0f | 21-24 %9.0f  25-26 %9.0f | total %9.0f | 60d %4d %8.0f | winners kept %2.0f%%'%tuple(r[k] for k in('t','n','win','avg','old','new','tot','n60','l60','cap')),flush=True)
if __name__=='__main__':
    allr=[]
    for tf in(3,5,15):
        PP=[prep(ix,tf) for ix in LOT]
        for lev,dec,ctx,ex,stop in itertools.product(range(8),range(3),(0,1),range(12),(0,1)):
            r=line(f'{tf}min {LEV[lev]} dec{dec} {"ctx" if ctx else "all"} {"candle" if stop==0 else "wide"} stop | {EXI[ex]}',[go(P,lev,dec,ctx,ex,stop) for P in PP]);r['k']=(tf,lev,dec,ctx,ex,stop);allr.append(r)
        print('== his rule word for word,',tf,'min')
        for r in allr:
            if r['k'][0]==tf and r['k'][1]==7 and r['k'][2]==1 and r['k'][5]==0:show(r)
    pickle.dump(allr,open('brk.pkl','wb'))
    for c in(0,1):
        Z=[r for r in allr if r['k'][3]==c and r['n']>=150];print('== filter',c,'rules',len(Z),'in gain',sum(r['tot']>0 for r in Z),'both periods',sum(r['old']>0 and r['new']>0 for r in Z))
        for r in sorted(Z,key=lambda r:-r['old'])[:12]:show(r)
