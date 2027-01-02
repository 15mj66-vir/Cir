"""17:13: out as soon as the gain falls back by 100 rupees from its best, or the trade is 100 in loss. Minute prices; the spread and tax of the entry are not counted as loss, or no trade could live a minute."""
from patient import *
@nb.njit(cache=True)
def sim4(G,LV,S,F,O,C,K0,step,lot,loss,back,risk,c5):
    N=len(G);R=np.full((N,8),np.nan)
    for g in range(N):
        d=int(G[g,1]);b=int(G[g,2]);s=int(G[g,3]);dist=G[g,4];a=G[g,5];i=b*5+4;m0=i+1;x0=S[d,i];at=np.round(x0/step)*step;j=int(round((at-K0[d])/step));cp=0 if s>0 else 1
        if j<0 or j>63 or not np.isfinite(C[d,cp,j,i]):continue
        e=px(C,O,F,d,cp,j,m0,at,s,True)
        if e<3:continue
        f=max(.05,.0025*e);e2=e+f;per=min(.5*dist,e2)+2*f+.0035*e;q=int(risk/(per*lot+47.2/3))
        if q<1:continue
        Q=q*lot;st=x0-s*dist;top=e;m=m0
        while m<360:
            p=px(C,O,F,d,cp,j,m,at,s,False);top=max(top,p)
            if (S[d,m]-st)*s<=0 or (p-e)*Q<=-loss or ((top-p)*Q>=back and top>e):break
            m+=1
        z=min(m+1,374);x=px(C,O,F,d,cp,j,z,at,s,True);pnl=(x-max(.05,.0025*x)-e2)*Q-.00175*(e+x)*Q-47.2
        for w,v in enumerate((pnl,0.,float(m0),float(z),0.,0.,per*Q,float(Q))):R[g,w]=v
    return R
def bk(mask,loss,back,mx=4,risk=5000.):
    T=[]
    for i,ix in enumerate(LOT):
        P=PP[ix];G=D[ix]['G'];Z=sim4(G,Q3.LV[ix],P['S'],FW[ix],*[P[q] for q in KEY[1:]],LOT[ix],loss,back,risk,P['c']);m=mask(G)&np.isfinite(Z[:,0]);day=D[ix]['day'];last=-1;o=np.lexsort((np.array([1,0,2,3,4])[G[:,0].astype(int)],G[:,2],G[:,1]))
        for g in o:
            if not m[g]:continue
            d=int(G[g,1])
            if d!=last:last=d;free=0;n=0
            if Z[g,2]<free or n>=mx:continue
            free=Z[g,3];n+=1;T.append((day[d],i,*G[g,[0,3]],*Z[g]))
    return T
print('=====')
for l,k in((100,100),(300,300),(500,500),(1000,1000),(2500,2500),(100,1e9),(500,1e9),(100,2500),(500,5000)):
    T=bk(VG,l,k);rp(f'loss {l:.0f}, give back {k:.0f}',T)
T=bk(VG,100,100);y=np.array([t[4] for t in T]);print('100/100: trades',len(y),'in net gain',(y>0).sum(),'total',round(y.sum()),'minutes held median',np.median([t[7]-t[6] for t in T]),'cost of a trade',round(np.median([t[11] for t in T])),'biggest win',round(y.max()),'biggest loss',round(y.min()))
T=bk(lambda G:GOOD(G),100,100,99);rp('every setup, 100/100',T)
