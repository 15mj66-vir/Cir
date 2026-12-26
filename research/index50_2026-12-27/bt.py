import numpy as np,numba as nb,pickle,sys
W=375;B=75
NAMES=[f'comp{n}_{q}' for n in(6,12,24,36,48) for q in('t','m')]+[f'retest{n}' for n in(12,24)]+['orb3','orb6','orb12','pd','pull','mom6a','mom6b','mom12','mom3','sweep','fade2','fade25','noise','bos','choch','last','gapgo']
EX=['chand1.5','chand3','stop','flip','swing','2R','3R','chand5','2R>ch3','3R>ch1.5','3R>ch3','1R>ch3','2R>ch1.5'];FO=['ATM','ITM2','OTM2','debit','credit'];DEL=np.array([.5,.65,.35,.27,.27])
def bars(S):
    n=len(S);X=S[:,:375].reshape(n,B,5);o=X[:,:,0];h=X.max(2);l=X.min(2);c=X[:,:,4];o=np.concatenate([o[:,:1],c[:,:-1]],1);return o,np.maximum(h,o),np.minimum(l,o),c
def atr(h,l,c):
    n=len(c);pc=np.concatenate([c[:,:1],c[:,:-1]],1);tr=np.maximum(h,pc)-np.minimum(l,pc);f=tr.ravel();q=np.r_[0,np.cumsum(f)];i=np.arange(len(f));a=np.maximum(i-74,0);return((q[i+1]-q[a])/(i+1-a)).reshape(n,B)
def ema(x,n):
    f=x.ravel();y=np.empty_like(f);y[0]=f[0];a=2/(n+1)
    for i in range(1,len(f)):y[i]=y[i-1]+a*(f[i]-y[i-1])
    return y.reshape(x.shape)
def ratio(h,l,A,n):
    R=np.full(h.shape,np.nan)
    for b in range(n,B):R[:,b]=(h[:,b-n:b].max(1)-l[:,b-n:b].min(1))/(A[:,b-1]*n**.5)
    return R
def signals(S,V,thr=None):
    n=len(S);o,h,l,c=bars(S);A=atr(h,l,c);e9,e21=ema(c,9),ema(c,21);out=[];TH=thr or {}
    v=V.reshape(n,B,5).sum(2)+1;tp=(h+l+c)/3;vw=np.cumsum(tp*v,1)/np.cumsum(v,1);dv=c-vw;sd=np.sqrt(np.cumsum(dv*dv,1)/np.arange(1,B+1));z=dv/np.maximum(sd,.0003*c)
    PH=np.r_[np.nan,h.max(1)[:-1]];PL=np.r_[np.nan,l.min(1)[:-1]];PC=np.r_[np.nan,c[:-1,-1]];mv=np.abs(c/o[:,:1]-1);NA=np.full((n,B),np.nan)
    for d in range(14,n):NA[d]=mv[d-14:d].mean(0)
    def th(k,X,q):
        if k not in TH:TH[k]=float(np.nanquantile(X[:max(int(n*TRAIN),1)],q))
        return TH[k]
    def add(k,d,b,s,stop):
        x=c[d,b];dist=np.clip((x-stop)*s,A[d,b],3.5*A[d,b]);out.append((NAMES.index(k),d,b,s,dist,A[d,b]))
    MX=range(3,65)
    for m in(6,12,24,36,48):
        R=ratio(h,l,A,m)
        for q,t in(('t',.2),('m',.4)):
            y=th(f'c{m}{q}',R,t)
            for d in range(n):
                k=0;wait=None
                for b in range(m,65):
                    if R[d,b]>y and wait is None:continue
                    if R[d,b]<=y:
                        H=h[d,b-m:b].max();L=l[d,b-m:b].min()
                        for s,g in((1,c[d,b]>H),(-1,c[d,b]<L)):
                            if g and k<3:
                                add(f'comp{m}_{q}',d,b,s,L if s>0 else H);k+=1
                                if q=='m' and m in(12,24):wait=(s,H if s>0 else L,b,L if s>0 else H)
                                break
                    if wait and b>wait[2]+1:
                        s,E,b0,SL=wait
                        if b>b0+12 or (c[d,b]-E)*s<-A[d,b]:wait=None
                        elif min((l[d,b]-E),(l[d,b-1]-E)) <.3*A[d,b] and s>0 and c[d,b]>max(h[d,b-1],E):add(f'retest{m}',d,b,s,min(l[d,b-2:b+1])-.25*A[d,b]);wait=None
                        elif s<0 and max(h[d,b]-E,h[d,b-1]-E)>-.3*A[d,b] and c[d,b]<min(l[d,b-1],E):add(f'retest{m}',d,b,s,max(h[d,b-2:b+1])+.25*A[d,b]);wait=None
    for m in(3,6,12):
        for d in range(n):
            H=h[d,:m].max();L=l[d,:m].min();done=0
            for b in range(m,65):
                s=1 if c[d,b]>H and c[d,b-1]<=H else -1 if c[d,b]<L and c[d,b-1]>=L else 0
                if s:add(f'orb{m}',d,b,s,L if s>0 else H);done+=1
                if done>1:break
    r={}
    for k,m,q in(('mom6a',6,.9),('mom6b',6,.96),('mom12',12,.93),('mom3',3,.95)):
        X=np.full((n,B),np.nan);X[:,m:]=(c[:,m:]-c[:,:-m])/(A[:,m:]*m**.5);r[k]=(X,th(k,np.abs(X),q))
    for d in range(1,n):
        u=[0]*3;hi=[];lo=[]
        for b in range(3,65):
            x,a=c[d,b],A[d,b]
            for s,E in((1,PH[d]),(-1,PL[d])):
                if (x-E)*s>0 and (c[d,b-1]-E)*s<=0:add('pd',d,b,s,x-1.5*a*s)
            s=1 if e9[d,b]>e21[d,b] else -1
            if b>5 and s>0 and l[d,b-3:b].min()<=e21[d,b-1] and x>h[d,b-1] and e21[d,b]>e21[d,b-6]:add('pull',d,b,1,l[d,b-3:b+1].min()-.25*a)
            if b>5 and s<0 and h[d,b-3:b].max()>=e21[d,b-1] and x<l[d,b-1] and e21[d,b]<e21[d,b-6]:add('pull',d,b,-1,h[d,b-3:b+1].max()+.25*a)
            for k,(X,t) in r.items():
                if abs(X[d,b])>t and not abs(X[d,b-1])>t:s=int(np.sign(X[d,b]));add(k,d,b,s,x-1.5*a*s)
            if b>=9:
                H=h[d,:b-2].max();L=l[d,:b-2].min();H2,L2=max(H,PH[d]),min(L,PL[d])
                for E in(H,PH[d]):
                    if h[d,b-2:b+1].max()>E and c[d,b-1]>E-0 and x<E and h[d,:b-2].max()<=max(E,H):add('sweep',d,b,-1,h[d,b-2:b+1].max()+.25*a);break
                for E in(L,PL[d]):
                    if l[d,b-2:b+1].min()<E and c[d,b-1]<E+0 and x>E:add('sweep',d,b,1,l[d,b-2:b+1].min()-.25*a);break
            if b>=12:
                eff=abs(x-c[d,b-12])/max(np.abs(np.diff(c[d,b-12:b+1])).sum(),1e-9)
                for k,t in(('fade2',2.),('fade25',2.5)):
                    if eff<.4 and abs(z[d,b])>t and abs(z[d,b])<abs(z[d,b-1]):s=-int(np.sign(z[d,b]));add(k,d,b,s,x-1.5*a*s)
            if d>=14 and b%6==5:
                up=max(o[d,0],PC[d])*(1+NA[d,b]);dn=min(o[d,0],PC[d])*(1-NA[d,b]);pb=b-6
                if x>up:add('noise',d,b,1,max(vw[d,b],x-3*a))
                elif x<dn:add('noise',d,b,-1,min(vw[d,b],x+3*a))
            j=b-2
            if j>=2:
                if h[d,j]==h[d,j-2:j+3].max():hi.append((j,h[d,j]))
                if l[d,j]==l[d,j-2:j+3].min():lo.append((j,l[d,j]))
            if len(hi)>1 and len(lo)>1:
                UP=hi[-1][1]>hi[-2][1] and lo[-1][1]>lo[-2][1];DN=hi[-1][1]<hi[-2][1] and lo[-1][1]<lo[-2][1]
                if x>hi[-1][1] and c[d,b-1]<=hi[-1][1]:
                    if UP or lo[-1][1]>lo[-2][1]:add('bos',d,b,1,lo[-1][1])
                    elif DN:add('choch',d,b,1,lo[-1][1])
                if x<lo[-1][1] and c[d,b-1]>=lo[-1][1]:
                    if DN or hi[-1][1]<hi[-2][1]:add('bos',d,b,-1,hi[-1][1])
                    elif UP:add('choch',d,b,-1,hi[-1][1])
        b=62;s=int(np.sign(c[d,b]-PC[d]));add('last',d,b,s,c[d,b]-2*A[d,b]*s) if s else None
        g=o[d,0]/PC[d]-1
        if abs(g)>.003 and (c[d,2]-o[d,0])*np.sign(g)>0:s=int(np.sign(g));add('gapgo',d,3,s,l[d,:3].min() if s>0 else h[d,:3].max())
    G=np.array(out);return G[np.lexsort((G[:,2],G[:,1],G[:,0]))],TH,dict(o=o,h=h,l=l,c=c,A=A,vw=vw,e9=e9,e21=e21,z=z,PH=PH,PL=PL,PC=PC)
@nb.njit
def px(O,C,d,cp,j,m,S,K):
    if j<0 or j>=O.shape[2]:return np.nan
    v=O[d,cp,j,m]
    if not np.isfinite(v):
        for q in range(m-1,max(m-12,-1),-1):
            if np.isfinite(C[d,cp,j,q]):v=C[d,cp,j,q];break
    t=(S-K) if cp==0 else (K-S)
    if np.isfinite(v) and t>v:v=t
    return v
@nb.njit
def sim(G,S,O,C,K0,step,h,l,c,EXN):
    N=len(G);R=np.full((N,EXN,5),np.nan);T=np.zeros((N,EXN),np.int32);P=np.zeros((N,EXN));D=(.5,.65,.35,.27,.27)
    for a in range(N):
        d=int(G[a,1]);b0=int(G[a,2]);s=int(G[a,3]);dist=G[a,4];A=G[a,5];i=(b0+1)*5-1;x0=S[d,i];m0=i+1
        for e in range(EXN):
            st=x0-s*dist;top=x0;out=360
            for m in range(m0,360):
                y=S[d,m];top=max(top,y) if s>0 else min(top,y)
                if (y-st)*s<=0:out=m+1;break
                if e==0:n=top-s*1.5*A;st=max(st,n) if s>0 else min(st,n)
                elif e==1:n=top-s*3*A;st=max(st,n) if s>0 else min(st,n)
                elif e==5 and (y-x0)*s>=2*dist:out=m+1;break
                elif e==6 and (y-x0)*s>=3*dist:out=m+1;break
                elif e==7:n=top-s*5*A;st=max(st,n) if s>0 else min(st,n)
                elif e>=8:
                    g=(2.,3.,3.,1.,2.)[e-8];w=(3.,1.5,3.,3.,1.5)[e-8]
                    if (top-x0)*s>=g*dist:n=top-s*w*A;st=max(st,n) if s>0 else min(st,n)
                if m%5==4:
                    b=m//5
                    if e==3 and b>b0 and (c[d,b]-c[d,b-1])*s<0:out=m+1;break
                    if e==4 and b>=b0+2:
                        if s>0:
                            n=l[d,max(b-5,0):b+1].min()-.25*A;st=max(st,n)
                        else:
                            n=h[d,max(b-5,0):b+1].max()+.25*A;st=min(st,n)
            T[a,e]=out;P[a,e]=(S[d,out]-x0)*s
            at=np.round(x0/step)*step
            for f in range(5):
                cp=0 if s>0 else 1
                if f<3:L=((1,cp,at+s*step*(0,-2,2)[f]),);
                else:L=((1,cp,at),)
                pnl=0.;cost=0.;prem=0.;ok=True;nl=1
                if f<3:
                    K=at+s*step*(0,-2,2)[f];j=int(round((K-K0[d])/step));u=px(O,C,d,cp,j,m0,S[d,i],K);w=px(O,C,d,cp,j,out,S[d,out-1],K)
                    if not(np.isfinite(u) and np.isfinite(w)) or u<3:continue
                    pnl=w-u;cost=.00175*(u+w)+max(.05,.0025*u)+max(.05,.0025*w);prem=u;rk=min(D[f]*dist,u)
                else:
                    nl=2;c1=cp if f==3 else 1-cp;s1=1 if f==3 else -1;far=at+s*4*step if f==3 else at-s*4*step
                    j1=int(round((at-K0[d])/step));j2=int(round((far-K0[d])/step));u1=px(O,C,d,c1,j1,m0,S[d,i],at);w1=px(O,C,d,c1,j1,out,S[d,out-1],at);u2=px(O,C,d,c1,j2,m0,S[d,i],far);w2=px(O,C,d,c1,j2,out,S[d,out-1],far)
                    if not(np.isfinite(u1+w1+u2+w2)) or u1<3:continue
                    pnl=s1*((w1-u1)-(w2-u2));cost=.00175*(u1+w1+u2+w2)+max(.05,.0025*u1)+max(.05,.0025*w1)+max(.05,.0025*u2)+max(.05,.0025*w2);ml=(u1-u2) if f==3 else 4*step-(u1-u2);rk=min(D[f]*dist,max(ml,1.))
                R[a,e,f]=(pnl-cost)/(rk+cost)-.0095*nl
    return R,T,P
TRAIN=.6
def load(ix):
    z=np.load(f'{ix}.npz');return {k:z[k] for k in z.files}
def run(ix):
    global TRAIN
    q=load(ix);TRAIN=(q['day']<'2025-01-01').mean();G,TH,F=signals(q['S'],np.ones_like(q['S']));R,T,P=sim(G,q['S'],q['O'].astype(np.float32),q['C'],q['K0'],float(q['step']),F['h'],F['l'],F['c'],13);return q,G,TH,F,R,T,P
def nonover(G,T):
    """one position at a time per setup, at most two a day"""
    k=np.zeros(len(G),bool);last=(-1,-1);free=0;n=0
    for a in range(len(G)):
        key=(G[a,0],G[a,1])
        if key!=last:last=key;free=0;n=0
        if (G[a,2]+1)*5>=free and n<2:k[a]=True;free=T[a];n+=1
    return k
if __name__=='__main__':
    for ix in('NIFTY','SENSEX'):
        q,G,TH,F,R,T,P=run(ix);pickle.dump((q['day'],G,TH,F,R,T,P),open(f'{ix}_r.pkl','wb'),4);late=q['day'][G[:,1].astype(int)]>='2025-01-01';row=[]
        for s in range(len(NAMES)):
            for e in range(13):
                k0=(G[:,0]==s)&nonover(G,T[:,e])
                for f in range(5):
                    for sd in(0,1,-1):
                        k=k0&np.isfinite(R[:,e,f])&((G[:,3]==sd)|(sd==0));a,b=R[k&~late,e,f],R[k&late,e,f]
                        if len(a)>60 and len(b)>30:row.append((a.mean()/a.std()*len(a)**.5,NAMES[s],EX[e],FO[f],sd,len(a),a.mean(),(a>0).mean(),len(b),b.mean(),(b>0).mean(),b.mean()/b.std()*len(b)**.5))
        row.sort(reverse=True);print(ix,'signals',len(G),'rules',len(row),'gain before 2025:',sum(r[6]>0 for r in row),' of 2025-26:',sum(r[9]>0 for r in row))
        for r in row[:25]:print('t%5.2f %-9s %-8s %-6s %2d  n%4d %+.3f w%.2f | n%4d %+.3f w%.2f t%5.2f'%r)
        print('by setup, ATM, best-train exit'); 
        for s in NAMES:
            z=[r for r in row if r[1]==s and r[3]=='ATM' and r[4]==0]
            if z:r=z[0];print('   %-9s %-8s n%4d %+.3f | n%4d %+.3f'%(s,r[2],r[5],r[6],r[8],r[9]), ' index pts (stop exit) %.1f'%P[(G[:,0]==NAMES.index(s)),2].mean())
