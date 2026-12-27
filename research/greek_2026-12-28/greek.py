# Trading each Greek inside the day on real one-minute premiums, costs off, rupees of one lot. LONG GAMMA / LONG VEGA: ATM straddle or strangle bought, plain or kept delta-neutral with the future (gamma scalping). SHORT THETA / SHORT VEGA: the same sold with wings. When: time, how dear the premium is against its own last 60 days at that minute, compression, expiry day.
import numpy as np,bt,warnings,pickle,math;warnings.filterwarnings('ignore')
import numba as nb
from learn import dt_exp
from side import carry
LOT=dict(NIFTY=65,SENSEX=20);T0=(15,30,60,90,120,150,180,225,270);FM=('straddle','strangle2','fly4','condor2_4');EX=('end','trail','t30','s30','s30t60','scalp.15','scalp.3')
@nb.njit
def N(x):return .5*(1+math.erf(x/1.4142135623730951))
@nb.njit
def scalp(S,V,K,sg,h,lot,step):
    # delta of a bought straddle from the price itself (sigma to expiry = premium/0.8S, renewed each 5 minutes); future kept at -delta when it has drifted by h
    n=len(S);f=0.;c=0.;pnl=0.
    for m in range(n-1):
        if m>0:pnl+=f*(S[m]-S[m-1])
        if m%5==0:
            s=max(V[m]/.8,1.)if abs(S[m]-K)<V[m]*.6 else max(sg,1.);d=2*N((S[m]-K)/s)-1
            if abs(-d-f)>=h:c+=abs(-d-f)*S[m]*.00035+0.;f=-d
    pnl+=f*(S[n-1]-S[n-2]);c+=abs(f)*S[n-1]*.00035
    return pnl-c
def build():
    out=[]
    for ix in LOT:
        q=bt.load(ix);S=q['S'];st=float(q['step']);n=len(S);day=q['day'];K0=q['K0'];C=q['C'];o,h,l,c=bt.bars(S);A=bt.atr(h,l,c);dr=h.max(1)-l.min(1);aa=np.arange(n)[:,None];mm=np.arange(375)[None];jj=np.round((S-K0[:,None])/st).astype(int).clip(0,63);sd=(C[aa,0,jj,mm]+C[aa,1,jj,mm])/S*100;ex=np.array([dt_exp(np.nan_to_num(sd[d])/100) for d in range(n)]);R={m:bt.ratio(h,l,A,m) for m in(12,24)};L_=LOT[ix]
        # what the index usually still moves from this minute to 15:15
        left=np.array([[np.abs(S[d,360]-S[d,t])/S[d,t]*100 for t in T0] for d in range(n)])
        for d in range(60,n):
            adr=dr[d-14:d].mean()
            for i,t in enumerate(T0):
                j=jj[d,t];v0=sd[d,t]
                if not 10<=j<=53 or not np.isfinite(v0):continue
                same=ex[d-60:d]==ex[d];z=sd[d-60:d,t][same];z=z[np.isfinite(z)];rk=(z<v0).mean() if len(z)>7 else .5;w=left[d-60:d,i][same];mv=w.mean() if len(w)>7 else np.nan;b=t//5;cp=min(R[12][d,b] if b>=12 else 9,R[24][d,b] if b>=24 else 9);rg=(h[d,:b].max()-l[d,:b].min())/adr;iv=q['IV'][d,t];ivp=q['IV'][d-1,350];div=iv/ivp-1 if ivp>0 else 0
                for f,nm in enumerate(FM):
                    a={'straddle':[(1,0,0),(1,1,0)],'strangle2':[(1,0,2),(1,1,-2)],'fly4':[(-1,0,0),(-1,1,0),(1,0,4),(1,1,-4)],'condor2_4':[(-1,0,2),(-1,1,-2),(1,0,4),(1,1,-4)]}[nm];P=carry(np.stack([C[d,x[1],j+x[2]] for x in a]).astype(float)[:,t-10:361])[:,11:]
                    if not np.isfinite(P[:,0]).all():continue
                    sg=np.array([x[0] for x in a])[:,None];v=(sg*P).sum(0);u=v[0];g=v-u;pr=abs(u);Y=S[d,t+1:361];m=len(g);c0=lambda k:.00175*(P[:,0]+P[:,k]).sum()+np.maximum(.05,.0025*P[:,0]).sum()+np.maximum(.05,.0025*P[:,k]).sum();fee=47.2*len(a);r=[]
                    top=np.maximum.accumulate(np.maximum(g,0))
                    for e in EX:
                        if e.startswith('scalp'):
                            if f>1:r.append(np.nan);continue
                            x=scalp(Y,P.sum(0),K0[d]+j*st,pr/.8,float(e[5:]),L_,st);r.append((g[-1]+x-c0(m-1))*L_-fee-60);continue
                        hit={'end':np.zeros(m,bool),'trail':(top>.15*pr)&(g<top-.15*pr)|(g<=-.25*pr),'t30':g>=.3*pr,'s30':g<=-.3*pr,'s30t60':(g<=-.3*pr)|(g>=.6*pr)}[e];k=int(hit.argmax()) if hit.any() else m-1;k=min(k+1,m-1);r.append((g[k]-c0(k))*L_-fee)
                    ml=(pr if f<2 else (4 if f==2 else 2)*st-pr)*L_;out.append((ix=='SENSEX',d,t,f,rk,v0/mv if mv==mv else 9,cp,rg,div,ex[d],int(day[d][:4]),pr*L_,ml,*r))
        print(ix,len(out),flush=True)
    np.save('greek.npy',np.array(out,float))
if __name__=='__main__':
    build();X=np.load('greek.npy');row=[]
    Q=lambda y:'n%4d %+5.0f w%2.0f t%5.2f'%(len(y),y.mean(),100*(y>0).mean(),y.mean()/y.std()*len(y)**.5) if len(y)>9 else 'few'
    print('no condition, one lot, both indices: before 2025 | after')
    for f,nm in enumerate(FM):
        for e in(0,1,5,6):
            if f>1 and e>4:continue
            k=(X[:,3]==f)&(X[:,2]==60);a,b=X[k&(X[:,10]<2025),13+e],X[k&(X[:,10]>=2025),13+e];print('  ',nm,EX[e],Q(a),'|',Q(b))
    CN=[('any',lambda Z:Z[:,0]>=0)]+[(f'cheap<{q}',lambda Z,q=q:Z[:,4]<q) for q in(.2,.35)]+[(f'dear>{q}',lambda Z,q=q:Z[:,4]>q) for q in(.65,.8)]+[('prem<%g usual move'%q,lambda Z,q=q:Z[:,5]<q) for q in(1.3,1.8)]
    C2=[('any',lambda Z:Z[:,0]>=0),('tight',lambda Z:Z[:,6]<.85),('range small',lambda Z:Z[:,7]<.5),('range big',lambda Z:Z[:,7]>.8),('IV up',lambda Z:Z[:,8]>.05),('IV down',lambda Z:Z[:,8]<-.05)]
    for t in T0:
        for f in range(4):
            Z=X[(X[:,2]==t)&(X[:,3]==f)]
            for xn,xk in(('all',Z[:,9]>=0),('expiry',Z[:,9]==1),('other',Z[:,9]==0)):
                for n1,k1 in CN:
                    for n2,k2 in C2:
                        W=Z[xk&k1(Z)&k2(Z)];o=W[:,10]<2025
                        if o.sum()<40 or (~o).sum()<20:continue
                        for e in range(len(EX)):
                            a,b=W[o,13+e],W[~o,13+e]
                            if not np.isfinite(a).all():continue
                            i0=[W[o&(W[:,0]==i),13+e] for i in(0,1)];i1=[W[~o&(W[:,0]==i),13+e] for i in(0,1)]
                            if min(map(len,i0+i1))<6:continue
                            row.append((a.mean()/a.std()*len(a)**.5,FM[f],t,xn,n1,n2,EX[e],a,b,min(x.mean() for x in i0),min(x.mean() for x in i1)))
    print('rules',len(row))
    for g,fs in(('GAMMA/VEGA bought',FM[:2]),('THETA/VEGA sold',FM[2:])):
        G=[r for r in row if r[1] in fs];H=sorted([r for r in G if r[9]>0],key=lambda r:-r[0]);print('==',g,len(G),'earned in both indices before',len(H),'and still in both after',sum(r[10]>0 for r in H),'| best 50: after earning',np.mean([r[8].mean()>0 for r in H[:50]]) if H else '')
        for r in H[:14]:print('  %-10s +%3d %-6s %-20s %-11s %-9s'%r[1:7],Q(r[7]),'|',Q(r[8]),'worst idx after %+.0f'%r[10])
