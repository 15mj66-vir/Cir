"""Letting a failing trade go on the first candle, several readings of 'failing'; and turning round when the breakout proves a trap."""
from fake import *
@nb.njit(cache=True)
def sim3(G,LV,S,F,O,C,K0,step,lot,cut,be,mode,nc,rev,slip,c5,risk=2000.):
    """mode 1 first nc candles: out when one closes behind the entry; 2: when one closes back behind the broken level; 3: nc minutes after the entry not in gain; 4: any minute behind the entry by 0.5 candle within nc candles; 5: first candle closes against us with a body. rev: entry is at the failure, other way"""
    N=len(G);R=np.full((N,8),np.nan)
    for g in range(N):
        d=int(G[g,1]);b=int(G[g,2]);s=int(G[g,3]);dist=G[g,4];a=G[g,5];i=b*5+4
        if rev:
            t=-1
            for q in range(b+1,min(b+1+rev,65)):
                if (c5[d,q]-LV[g])*s<-.1*a and (c5[d,q]-c5[d,q-1])*s<0:t=q;break
            if t<0:continue
            hi=S[d,b*5:t*5+5];w=hi.max() if s>0 else hi.min();i=t*5+4;s=-s;dist=min(max((S[d,i]-w)*s+.1*a,.6*a),3.5*a)
        m0=i+1;x0=S[d,i];at=np.round(x0/step)*step;j=int(round((at-K0[d])/step));cp=0 if s>0 else 1
        if j<0 or j>63 or not np.isfinite(C[d,cp,j,i]):continue
        e=px(C,O,F,d,cp,j,m0,at,s,True)
        if e<3:continue
        f=max(.05,slip*e);e2=e+f;per=min(.5*dist,e2)+2*f+.0035*e;q_=int(risk/(per*lot+47.2/3))
        if q_<1:continue
        st=x0-s*dist;top=x0;m=m0
        while m<360:
            y=S[d,m];p=px(C,O,F,d,cp,j,m,at,s,False)
            if (y-top)*s>0:top=y
            if (y-st)*s<=0 or p-e2<=-cut*per:break
            k=(m-i)//5;cl=(m-i)%5==0
            if mode==1 and cl and k<=nc and (y-x0)*s<0:break
            if mode==2 and cl and k<=nc and (y-LV[g])*s<0:break
            if mode==3 and m-i==nc and p-e2<0:break
            if mode==4 and m-i<=nc*5 and (y-x0)*s<-.5*a:break
            if mode==5 and cl and k<=nc and (y-S[d,m-5])*s<-.5*a:break
            v=top-s*6*a
            if (top-x0)*s>=be*a and (x0-v)*s>0:v=x0
            if (v-st)*s>0:st=v
            m+=1
        z=min(m+1,374);x=px(C,O,F,d,cp,j,z,at,s,True);qty=q_*lot;pnl=(x-max(.05,slip*x)-e2)*qty-.00175*(e+x)*qty-47.2
        for w_,v_ in enumerate((pnl,pnl/(per*qty+47.2),float(m0),float(z),(S[d,z-1]-x0)*s,(top-x0)*s,per*qty,float(qty))):R[g,w_]=v_
    return R
def book3(mask,cut=.75,be=4.,mode=0,nc=1,rev=0,slip=.0025,mx=4):
    T=[]
    for i,ix in enumerate(LOT):
        P=PP[ix];G=D[ix]['G'];Z=sim3(G,LV[ix],P['S'],FW[ix],*[P[k] for k in KEY[1:]],LOT[ix],cut,be,mode,nc,rev,slip,P['c']);m=mask(G)&np.isfinite(Z[:,0]);day=D[ix]['day'];last=-1;free=0;n=0;o=np.lexsort((np.array([1,0,2,3,4])[G[:,0].astype(int)],Z[:,2] if rev else G[:,2],G[:,1]))
        for g in o:
            if not m[g]:continue
            d=int(G[g,1])
            if d!=last:last=d;free=0;n=0
            if Z[g,2]<free or n>=mx:continue
            free=Z[g,3];n+=1;T.append((day[d],i,*G[g,[0,3]],*Z[g]))
    return T
rp('rule now',book3(RULE))
for mx in(4,8):
    for mode,ncs,nm in((1,(1,2,3),'candle closes behind entry'),(2,(1,2,3,6),'candle closes back behind the level'),(3,(1,3,5,10),'not in gain after N minutes'),(4,(1,2,3),'half a candle behind entry'),(5,(1,2,3),'one strong candle against')):
        for nc in ncs:rp(f'{nm}, N={nc}, {mx} a day',book3(RULE,mode=mode,nc=nc,mx=mx))
for cut in(.2,.35,.5):rp(f'loss cut at {cut} of plan',book3(RULE,cut=cut,mx=8))
print('-- the trap traded the other way')
for rev in(1,2,3,6):
    rp(f'all broken levels that fail within {rev}',book3(lambda G:G[:,0]<=1,rev=rev));rp(f'   cheap premium only',book3(lambda G:(G[:,0]<=1)&(c("strad",G)<.75),rev=rev));rp(f'   only strong breakouts that failed, cheap',book3(lambda G:(G[:,0]<=1)&GOOD(G)&(c("strad",G)<.75),rev=rev))
