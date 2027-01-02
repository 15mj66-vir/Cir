"""One more simulation of the same signals: how the option is built (strikes in the money, debit spread) and how a gain is protected."""
import warnings;warnings.filterwarnings('ignore')
from port import *
FW={ix:np.load('F_'+ix+'.npy') for ix in LOT}
@nb.njit(cache=True)
def px(C,O,F,d,cp,j,m,K,s,op):
    v=O[d,cp,j,m] if op else C[d,cp,j,m]
    if op and not np.isfinite(v):v=C[d,cp,j,m]
    iv=(F[d,m-1 if op else m]-K)*s
    if not v>iv:v=max(iv,v if np.isfinite(v) else 0.)
    return v
@nb.njit(cache=True)
def sim2(G,S,F,O,C,K0,step,lot,risk,cut,itm,wid,tr,be,lock,slip):
    N=len(G);R=np.full((N,8),np.nan)
    for g in range(N):
        d=int(G[g,1]);b=int(G[g,2]);s=int(G[g,3]);dist=G[g,4];a=G[g,5];i=b*5+4;m0=i+1
        x0=S[d,i];at=np.round(x0/step)*step;K=at-s*itm*step;j=int(round((K-K0[d])/step));cp=0 if s>0 else 1
        if j<0 or j>63 or not np.isfinite(C[d,cp,j,i]):continue
        e=px(C,O,F,d,cp,j,m0,K,s,True)
        if e<3:continue
        f=max(.05,slip*e);e2=e+f;leg=1;k2=0;K2=0.;c2=0.;tv=e
        if wid:
            K2=at+s*(wid-itm)*step;k2=int(round((K2-K0[d])/step))
            if k2<0 or k2>63 or not np.isfinite(C[d,cp,k2,i]):continue
            q=px(C,O,F,d,cp,k2,m0,K2,s,True);h=max(.05,slip*q);e2-=q-h;tv+=q;leg=2;f+=h
        if e2<=1:continue
        dl=min(.5+.05*itm,.95)-(max(.5-.05*(wid-itm),.05) if wid else 0.)
        per=min(dl*dist,e2)+2*f+.0035*tv;fee=47.2*leg;q_=int(risk/(per*lot+fee/3))
        if q_<1:continue
        st=x0-s*dist;top=x0;m=m0
        while m<360:
            y=S[d,m];p=px(C,O,F,d,cp,j,m,K,s,False)
            if wid:p-=px(C,O,F,d,cp,k2,m,K2,s,False)
            if (y-top)*s>0:top=y
            if (y-st)*s<=0:break
            if p-e2<=-cut*per:break
            F=(top-x0)*s;v=top-s*tr*a
            if be>0 and F>=be*a:
                w=x0+s*lock*F
                if (w-v)*s>0:v=w
            if (v-st)*s>0:st=v
            m+=1
        z=min(m+1,374);x=px(C,O,F,d,cp,j,z,K,s,True);tx=x;x2=x-max(.05,slip*x)
        if wid:w=px(C,O,F,d,cp,k2,z,K2,s,True);x2-=w+max(.05,slip*w);tx+=w
        qty=q_*lot;pnl=(x2-e2)*qty-.00175*(tv+tx)*qty-fee
        for w_,v_ in enumerate((pnl,pnl/(per*qty+fee),float(m0),float(z),(S[d,z-1]-x0)*s,(top-x0)*s,per*qty+fee,float(qty))):R[g,w_]=v_
    return R
def run2(P,G,cut=.75,itm=0,wid=0,tr=6.,be=0.,lock=0.,risk=2000.,slip=.0025):return sim2(G,P['S'],FW[P['ix']],*[P[k] for k in KEY[1:]],LOT[P['ix']],risk,cut,itm,wid,tr,be,lock,slip)
def book2(mask,mx=4,**k):
    T=[]
    for i,ix in enumerate(LOT):
        G=D[ix]['G'];Z=run2(PP[ix],G,**k);m=mask(G)&np.isfinite(Z[:,0]);day=D[ix]['day'];last=-1;free=0;n=0;o=np.lexsort((np.array([1,0,2,3,4])[G[:,0].astype(int)],G[:,2],G[:,1]))
        for g in o:
            if not m[g]:continue
            d=int(G[g,1])
            if d!=last:last=d;free=0;n=0
            if Z[g,2]<free or n>=mx:continue
            free=Z[g,3];n+=1;T.append((day[d],i,*G[g,[0,3]],*Z[g]))
    return T
def rp(t,T):
    dy=np.array([x[0] for x in T]).astype(str);y=np.array([x[4] for x in T]);r=[]
    for q in(dy<'2025',dy>='2025'):
        u,v=np.unique(dy[q],return_inverse=True);s=np.bincount(v,y[q]);e=np.cumsum(s);r.append('n%5d win%3.0f tot%8.0f fall%7.0f t%+.1f'%(q.sum(),100*(y[q]>0).mean(),y[q].sum(),(np.maximum.accumulate(np.r_[0,e])[1:]-e).max(),s.mean()/s.std()*len(s)**.5))
    print('%-44s'%t,' || '.join(r),'| avgW %5.0f avgL %5.0f'%(y[y>0].mean(),y[y<=0].mean()),flush=True)
c=lambda n,G:G[:,J[n]];GOOD=lambda G:(c('volx',G)>=.84)&((c('dayp',G)>-.08)|(G[:,0]==3));CH=lambda G:GOOD(G)&(c('strad',G)<.75);DR=lambda G:GOOD(G)&(c('strad',G)>=.75)
if __name__=='__main__':
    print('                                              पहले (2021-24)                                      || बाद में (2025-26)')
    rp('now',book2(CH));print('-- protecting a gain')
    for be in(2,3,4,6,8):
        for lock in(0.,.25,.5):rp(f'after {be}a keep {lock}',book2(CH,be=be,lock=lock))
    for tr in(3,4,5,8,10):rp(f'trail {tr}',book2(CH,tr=tr))
    print('-- dear premium days: other ways to build the trade')
    rp('dear, ATM',book2(DR))
    for itm in(2,4,6,8):rp(f'dear, {itm} in the money',book2(DR,itm=itm))
    for itm,wid in((0,2),(0,4),(0,6),(2,4),(2,6),(4,8)):rp(f'dear, spread itm{itm} width{wid}',book2(DR,itm=itm,wid=wid))
    print('-- cheap days: same')
    for itm,wid in((2,0),(4,0),(0,4),(0,6),(2,6)):rp(f'cheap itm{itm} wid{wid}',book2(CH,itm=itm,wid=wid))
    print('-- raw index points of the signals, no option, no cost (NIFTY pts), by premium')
    for nm,mk in(('cheap',CH),('dear',DR)):
        for per in(0,1):
            v=[]
            for i,ix in enumerate(LOT):
                G=D[ix]['G'];Z=run2(PP[ix],G,cut=9.);q=mk(G)&np.isfinite(Z[:,0])&((D[ix]['day'][G[:,1].astype(int)]>='2025')==bool(per));v.append(Z[q,4]/(1 if i==0 else 3.2))
            v=np.concatenate(v);print(nm,'2025+' if per else '<2025',len(v),'mean pts %.2f'%v.mean(),'win %.0f%%'%(100*(v>0).mean()))
