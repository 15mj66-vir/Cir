"""Five families of setups on 5-minute candles of NIFTY and SENSEX, each known at the close of its candle; option two strikes in the money at real minute prices after costs.
Nothing about yesterday's range is asked. What is asked instead are readings of the setup itself, studied before 2025 and judged on 2025-26."""
import numpy as np, numba as nb, pickle, sys
from brk import prep, LOT, W
FAM=['breakout','compression','retest','reversal','pullback']
RD=['mom6','volx','body','tight','space','dayp','vwd','time','gap','strad','far','rng','trend5','lastday']
def ratio(h,l,A,m):
    R=np.full(h.shape,np.nan)
    for b in range(m,h.shape[1]):R[:,b]=(h[:,b-m:b].max(1)-l[:,b-m:b].min(1))/(A[:,b-1]*m**.5)
    return R
def signals(P,TH=None):
    o,h,l,c,A=(P[k] for k in 'o h l c A'.split());n,B=c.shape;tr=(P['day']<'2025-01-01').sum();TH=TH or {};R={m:ratio(h,l,A,m) for m in(6,12,24,48)}
    for m in R:TH.setdefault(m,float(np.nanquantile(R[m][:tr],.3)))
    e21=P['e21'];tp=(h+l+c)/3;vw=np.cumsum(tp,1)/np.arange(1,B+1);rg=np.maximum(h-l,1e-9);mv=c-o;G=[]
    dc=np.r_[np.nan,np.nan,np.nan,np.nan,np.nan,(P['PC'][5:]-P['PC'][:-5])]
    for d in range(15,n):
        H1,L1=P['PH'][d],P['PL'][d];br=[];hi=[];lo=[];H=h[d];L=l[d];C=c[d];Ad=A[d]
        for b in range(3,65):
            j=b-2
            if j>=2:
                if H[j]==H[j-2:j+3].max():hi.append((j,H[j]))
                if L[j]==L[j-2:j+3].min():lo.append((j,L[j]))
            x,a=C[b],Ad[b];p=C[b-1];S=[]
            strong=abs(mv[d,b])>=.5*rg[d,b] and rg[d,b]>=.8*a
            # 1 compression: a spring of 30 min to 4 hours, broken by the close
            for m in(48,24,12,6):
                if b>=m and R[m][d,b]<=TH[m]:
                    u,w=H[b-m:b].max(),L[b-m:b].min()
                    if x>u or x<w:s=1 if x>u else -1;S.append((1,s,w if s>0 else u,(u if s>0 else w)));break
            # 0 breakout / breakdown of a known level by a strong candle
            V=[(H[:b].max(),L[:b].min()),(H1,L1)]
            if b>=6:V.append((H[:6].max(),L[:6].min()))
            if hi and lo:V.append((hi[-1][1],lo[-1][1]))
            if strong:
                for u,w in V:
                    if x>u and p<=u:S.append((0,1,L[max(b-5,0):b+1].min(),u));break
                    if x<w and p>=w:S.append((0,-1,H[max(b-5,0):b+1].max(),w));break
            # 2 retest: a level broken in the last 90 minutes is touched again and holds
            for q in br[:]:
                b0,s,E=q
                if b-b0>18 or (x-E)*s<-.6*a:br.remove(q);continue
                t=(L if s>0 else H)[max(b-2,b0+1):b+1]
                if b>=b0+2 and len(t) and ((t.min() if s>0 else t.max())-E)*s<=.35*a and (x-E)*s>0 and (x-(H[b-1] if s>0 else L[b-1]))*s>0 and mv[d,b]*s>0:
                    S.append((2,s,t.min() if s>0 else t.max(),E));br.remove(q)
            # 3 reversal: a level or the day's end is swept and refused, or the structure turns (CHoCH)
            if b>=6:
                hh,ll=H[:b-2].max(),L[:b-2].min()
                for E in(hh,H1):
                    if H[b-2:b+1].max()>E and x<E and mv[d,b]<0 and x<L[b-1]:S.append((3,-1,H[b-2:b+1].max(),E));break
                for E in(ll,L1):
                    if L[b-2:b+1].min()<E and x>E and mv[d,b]>0 and x>H[b-1]:S.append((3,1,L[b-2:b+1].min(),E));break
                if len(hi)>1 and len(lo)>1:
                    if hi[-1][1]<hi[-2][1] and lo[-1][1]<lo[-2][1] and x>hi[-1][1] and p<=hi[-1][1]:S.append((3,1,lo[-1][1],hi[-1][1]))
                    if hi[-1][1]>hi[-2][1] and lo[-1][1]>lo[-2][1] and x<lo[-1][1] and p>=lo[-1][1]:S.append((3,-1,hi[-1][1],lo[-1][1]))
            # 4 pullback to EMA 21 in a trend
            if b>6:
                if P['e9'][d,b]>e21[d,b]>e21[d,b-6] and L[b-3:b].min()<=e21[d,b-1] and x>H[b-1]:S.append((4,1,L[b-3:b+1].min(),e21[d,b]))
                if P['e9'][d,b]<e21[d,b]<e21[d,b-6] and H[b-3:b].max()>=e21[d,b-1] and x<L[b-1]:S.append((4,-1,H[b-3:b+1].max(),e21[d,b]))
            for f,s,st,E in S:
                if f in(0,1) and not any(q[1]==s and abs(q[2]-E)<.3*a for q in br):br.append((b,s,E))
            if not S:continue
            i=b*5+4;at=round(x/P['step'])*P['step'];k=int(round((at-P['K0'][d])/P['step']));sd=(P['C'][d,0,k,i]+P['C'][d,1,k,i])/x*100 if 0<=k<64 else np.nan
            r=max(H1-L1,1e-9);done=set()
            for f,s,st,E in S:
                if (f,s) in done:continue
                done.add((f,s));nx=[q for q in(H1,L1,H[:b+1].max(),L[:b+1].min()) if (q-x)*s>.05*a];sp=min(((q-x)*s for q in nx),default=9*a)/a
                g=[f,d,b,s,float(np.clip((x-st)*s+.1*a,.6*a,3.5*a)),a,
                 (x-C[max(b-6,0)])*s/(a*6**.5),rg[d,b]/a,mv[d,b]*s/rg[d,b],min((R[m][d,b] for m in R if R[m][d,b]==R[m][d,b]),default=9.),min(sp,9),(x-o[d,0])*s/P['adr'][d],(x-vw[d,b])*s/a,b,(o[d,0]-P['PC'][d])*s/P['adr'][d],sd,(x-(H1+L1)/2)*s/r,(H[:b+1].max()-L[:b+1].min())/P['adr'][d],dc[d]*s/P['adr'][d],(P['PC'][d]-P['PC2'][d])*s/P['adr'][d],E]
                G.append(g)
    return np.array(G),TH
@nb.njit(cache=True)
def sim(G,S,O,C,K0,step,lot,tf,h,l,c,A,ex,risk,cut,itm,nf,conf):
    """every signal on its own: pnl in rupees for a planned loss of `risk`, R, entry and exit minute, points, best points, planned loss"""
    N=len(G);R=np.full((N,8),np.nan)
    for g in range(N):
        d=int(G[g,1]);b=int(G[g,2]);s=int(G[g,3]);dist=G[g,4];a=G[g,5];i=(b+1)*tf-1
        if conf:
            lv=h[d,b] if s>0 else l[d,b];t=-1
            for q_ in range(i+1,i+1+conf):
                if (S[d,q_]-lv)*s>0 and q_<345:t=q_;break
            if t<0:continue
            dist=min(max(dist+(S[d,t]-S[d,i])*s,.6*a),3.5*a);i=t
        m0=i+1;x0=S[d,i];at=np.round(x0/step)*step;K=at-s*itm*step;j=int(round((K-K0[d])/step));cp=0 if s>0 else 1
        if j<0 or j>63:continue
        e=O[d,cp,j,m0]
        if not np.isfinite(e):e=C[d,cp,j,i]
        if not np.isfinite(e) or e<3:continue
        e2=e+max(.05,.0025*e);per=min((.65 if itm else .5)*dist,e)+2*max(.05,.0025*e)+.0035*e;q=int(risk/(per*lot+47.2/3))
        if q<1:continue
        st=x0-s*dist;top=x0;m=m0;be=False
        while m<360:
            y=S[d,m];p=C[d,cp,j,m];iv=(y-K)*s
            if not p>iv:p=max(iv,p if np.isfinite(p) else 0.)
            if (y-top)*s>0:top=y
            if (y-st)*s<=0:break
            if p-e2<=-cut*per:break
            if nf and m-m0==nf and p*.9975-e2<=0:break
            f=(top-x0)*s;v=st
            if ex==0:v=top-s*6*a
            elif ex==1:v=top-s*4*a
            elif ex==2:v=top-s*3*a
            elif ex==3:                       # room first, nearer once it has paid
                v=top-s*(6*a if f<2*dist else 4*a if f<5*dist else 3*a)
            elif ex==4:                       # even at 1R, then structure of 30 minutes
                if f>=dist:v=x0
                z=m//tf
                if f>=1.5*dist and z-6>=0:
                    w=l[d,z-6:z].min() if s>0 else h[d,z-6:z].max()
                    w=w-s*.25*a
                    if (w-v)*s>0:v=w
            elif ex==5:                       # no lag: a trade that did not move in 30 minutes is let go
                v=top-s*6*a
                if m-m0==30 and f<.5*dist:break
            elif ex==6:
                v=top-s*8*a
            if (v-st)*s>0:st=v
            m+=1
        z=min(m+1,374);x=O[d,cp,j,z]
        if not np.isfinite(x):x=C[d,cp,j,z]
        iv=(S[d,z-1]-K)*s
        if not x>iv:x=max(iv,x if np.isfinite(x) else 0.)
        qty=q*lot;pnl=(x-max(.05,.0025*x)-e2)*qty-.00175*(e+x)*qty-47.2;r0=per*qty+47.2
        
        for w,v in enumerate((pnl,pnl/r0,float(m0),float(z),(S[d,z-1]-x0)*s,(top-x0)*s,r0,float(q))):R[g,w]=v
    return R
KEY='S O C K0 step'.split()
def run(P,G,ex=0,risk=2000.,cut=1.25,itm=2,nf=0,conf=0):return sim(G,*[P[k] for k in KEY],LOT[P['ix']],5,P['h'],P['l'],P['c'],P['A'],ex,risk,cut,itm,nf,conf)
EX=['trail6','trail4','trail3','6>4>3','1R even+structure','trail6, 30 min no move','trail8']
if __name__=='__main__':
    D={}
    for ix in LOT:
        P=prep(ix,5);G,TH=signals(P);Z=np.stack([run(P,G,e) for e in range(7)]);D[ix]=dict(day=P['day'],G=G,TH=TH,Z=Z);print(ix,len(G),TH,flush=True)
        late=P['day'][G[:,1].astype(int)]>='2025'
        for f in range(5):
            for s in(1,-1):
                k=(G[:,0]==f)&(G[:,3]==s);print('%-12s %2d n%5d/%5d '%(FAM[f],s,(k&~late).sum(),(k&late).sum()),' | '.join('%s %+.3f %+.3f'%(EX[e][:12],np.nanmean(Z[e,k&~late,1]),np.nanmean(Z[e,k&late,1])) for e in range(7)))
    pickle.dump(D,open('hunte.pkl','wb'))

