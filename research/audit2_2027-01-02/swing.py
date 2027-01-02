"""17:16, the owner's rule as he means it: while the market makes higher highs and higher lows (lower lows and lower highs) a pullback is healthy and the trade stays; the moment the structure breaks (the last higher low goes) it is left at once; if the trend goes on, in again."""
from confirm import *
@nb.njit(cache=True)
def sim6(G,M,S,F,O,C,K0,step,lot,h,l,c5,A,risk,loss,piv,onclose,rein,buf,safe,slip):
    """piv: candles on each side that make a swing. onclose: break judged by the candle's close, else by the minute. rein: how many times to go in again when the old top is passed"""
    N=len(G);R=np.full((N,8),np.nan)
    for g in range(N):
        i=int(M[g])
        if i<=0:continue
        d=int(G[g,1]);s=int(G[g,3]);a=G[g,5];tot=0.;first=i+1;left=rein;last=i;nT=0;ok=False;Q0=0.
        while True:
            m0=i+1;x0=S[d,i];b=i//5
            # newest confirmed swing against us
            st=np.nan
            for q in range(b-piv if (i%5==4) else b-1-piv,piv-1,-1):
                good=True
                for k in range(q-piv,q+piv+1):
                    if (s>0 and l[d,k]<l[d,q]) or (s<0 and h[d,k]>h[d,q]):good=False;break
                if good:
                    v=l[d,q] if s>0 else h[d,q]
                    if (x0-v)*s>0:st=v
                    break
            if not np.isfinite(st) or (x0-st)*s>3.5*a:st=x0-s*min(max(G[g,4],.6*a),3.5*a)
            st=st-s*buf*a;dist=max((x0-st)*s,.6*a)
            at=np.round(x0/step)*step;j=int(round((at-K0[d])/step));cp=0 if s>0 else 1
            if j<0 or j>63 or not np.isfinite(C[d,cp,j,i]):break
            e=px(C,O,F,d,cp,j,m0,at,s,True)
            if e<3:break
            f=max(.05,slip*e);e2=e+f;per=min(.5*dist,e2)+2*f+.0035*e;q_=int(risk/(per*lot+47.2/3))
            if q_<1:break
            Q=q_*lot;Q0=max(Q0,Q);tp=x0;m=m0;broke=False;ok=True;nT+=1
            while m<360:
                y=S[d,m];p=px(C,O,F,d,cp,j,m,at,s,False)
                if (y-tp)*s>0:tp=y
                if (p-e)*Q<=-loss:break
                if (not onclose or m%5==4) and (y-st)*s<0:broke=True;break
                if safe>0 and (tp-x0)*s>=safe*a and (x0-st)*s>0:st=x0
                if m%5==4:
                    b=m//5;q=b-piv
                    if q*5+4>=i-10 and q>=piv:
                        good=True
                        for k in range(q-piv,b+1):
                            if (s>0 and l[d,k]<l[d,q]) or (s<0 and h[d,k]>h[d,q]):good=False;break
                        v=(l[d,q] if s>0 else h[d,q])-s*buf*a
                        if good and (v-st)*s>0 and (y-v)*s>0:st=v
                m+=1
            z=min(m+1,374);x=px(C,O,F,d,cp,j,z,at,s,True);tot+=(x-max(.05,slip*x)-e2)*Q-.00175*(e+x)*Q-47.2;last=z
            if left<=0 or z>=320:break
            # in again when a candle closes beyond the best price of the trade just left
            t=-1
            for w in range(z,min(z+90,324)):
                if w%5==4 and (S[d,w]-tp)*s>0:t=w;break
            if t<0:break
            i=t;left-=1
        if ok:
            for w,v in enumerate((tot,0.,float(first),float(last),float(nT),0.,0.,Q0)):R[g,w]=v
    return R
MV={}
def bs(mask,nm,k=1.,w=40,risk=5000.,loss=5000.,piv=2,onclose=0,rein=0,buf=.1,safe=0.,mx=4,slip=.0025):
    T=[]
    for i,ix in enumerate(LOT):
        P=PP[ix];G=D[ix]['G'];m=mask(G);H=G[m]
        if (nm,ix,k,w) not in MV:
            MV[nm,ix,k,w]=(H[:,2]*5+4).astype(int) if k==0 else moved(H,ix,k,w)[1]
        Z=sim6(H,MV[nm,ix,k,w],P['S'],FW[ix],*[P[q] for q in KEY[1:]],LOT[ix],P['h'],P['l'],P['c'],P['A'],risk,loss,piv,onclose,rein,buf,safe,slip);ok=np.isfinite(Z[:,0]);day=D[ix]['day'];last=-1;o=np.lexsort((Z[:,2],H[:,1]))
        for g in o:
            if not ok[g]:continue
            d=int(H[g,1])
            if d!=last:last=d;free=0;n=0
            if Z[g,2]<free or n>=mx:continue
            free=Z[g,3];n+=1;T.append((day[d],i,*H[g,[0,3]],*Z[g]))
    return T
if __name__=='__main__':
    print('#####  very good setups; risk plan 5,000')
    for k in(0,1.):
        for piv in(1,2,3,4):
            for oc in(0,1):rp(f'entry {"at setup" if k==0 else "when moving"}, swing {piv}, {"close" if oc else "touch"}',bs(VG,'V',k,piv=piv,onclose=oc))
    print('-- and in again when it goes on')
    for k in(0,1.):
        for piv in(2,3):
            for r in(1,2,4):rp(f'entry {"at setup" if k==0 else "when moving"}, swing {piv}, again {r}',bs(VG,'V',k,piv=piv,rein=r))
    print('-- loss limit')
    for L in(1500,2500,3750):rp(f'when moving, swing 2, again 2, loss {L}',bs(VG,'V',1.,piv=2,rein=2,loss=L));rp(f'at setup,   swing 2, again 2, loss {L}',bs(VG,'V',0,piv=2,rein=2,loss=L))
    print('-- every good setup, not only the very good')
    for piv in(2,3):rp(f'all, when moving, swing {piv}, again 2',bs(GOOD,'G',1.,piv=piv,rein=2))
