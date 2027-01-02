"""17:14: do not enter when the setup forms; wait until the move has begun to pay, then enter. k usual candles in our direction within w minutes."""
from hundred import *
def moved(G,ix,k,w):
    P=PP[ix];S=P['S'];H=G.copy();keep=np.zeros(len(G),bool);M=np.zeros(len(G),int)
    for g in range(len(G)):
        d=int(G[g,1]);i=int(G[g,2])*5+4;s=G[g,3];a=G[g,5];x0=S[d,i]
        for m in range(i+1,min(i+1+w,328)):
            y=(S[d,m]-x0)*s
            if y<-.5*a:break
            if y>=k*a:keep[g]=True;M[g]=m;break
    return keep,M
@nb.njit(cache=True)
def sim5(G,M,S,F,O,C,K0,step,lot,loss,back,risk,tr,be):
    N=len(G);R=np.full((N,8),np.nan)
    for g in range(N):
        i=int(M[g])
        if i<=0:continue
        d=int(G[g,1]);s=int(G[g,3]);a=G[g,5];m0=i+1;x0=S[d,i];i0=int(G[g,2])*5+4;dist=min(max(G[g,4]+(x0-S[d,i0])*s,.6*a),3.5*a);at=np.round(x0/step)*step;j=int(round((at-K0[d])/step));cp=0 if s>0 else 1
        if j<0 or j>63 or not np.isfinite(C[d,cp,j,i]):continue
        e=px(C,O,F,d,cp,j,m0,at,s,True)
        if e<3:continue
        f=max(.05,.0025*e);e2=e+f;per=min(.5*dist,e2)+2*f+.0035*e;q=int(risk/(per*lot+47.2/3))
        if q<1:continue
        Q=q*lot;st=x0-s*dist;tp=x0;top=e;m=m0
        while m<360:
            y=S[d,m];p=px(C,O,F,d,cp,j,m,at,s,False);top=max(top,p)
            if (y-tp)*s>0:tp=y
            if (y-st)*s<=0 or (p-e)*Q<=-loss or ((top-p)*Q>=back and top>e):break
            v=tp-s*tr*a
            if (tp-x0)*s>=be*a and (x0-v)*s>0:v=x0
            if (v-st)*s>0:st=v
            m+=1
        z=min(m+1,374);x=px(C,O,F,d,cp,j,z,at,s,True);pnl=(x-max(.05,.0025*x)-e2)*Q-.00175*(e+x)*Q-47.2
        for w,v in enumerate((pnl,0.,float(m0),float(z),0.,0.,per*Q,float(Q))):R[g,w]=v
    return R
def bc(mask,k,w,loss,back,mx=4,risk=5000.):
    T=[]
    for i,ix in enumerate(LOT):
        P=PP[ix];G=D[ix]['G'];m=mask(G);H=G[m];kp,M=moved(H,ix,k,w);Z=sim5(H,M,P['S'],FW[ix],*[P[q] for q in KEY[1:]],LOT[ix],loss,back,risk,6.,4.);ok=np.isfinite(Z[:,0]);day=D[ix]['day'];last=-1;o=np.lexsort((Z[:,2],H[:,1]))
        for g in o:
            if not ok[g]:continue
            d=int(H[g,1])
            if d!=last:last=d;free=0;n=0
            if Z[g,2]<free or n>=mx:continue
            free=Z[g,3];n+=1;T.append((day[d],i,*H[g,[0,3]],*Z[g]))
    return T
if __name__=='__main__':
    print('#####')
    for k in(.25,.5,1.,1.5,2.):
        for loss in(500,1500,2500):rp(f'enter after {k} candle in gain (20 min), loss {loss}',bc(VG,k,20,loss,1e9))
    for k,w in((.5,10),(1,10),(1,40)):rp(f'enter after {k}, {w} min, loss 2500',bc(VG,k,w,2500,1e9))
    for k in(.5,1.):rp(f'enter after {k}, his 100/100',bc(VG,k,20,100,100))
