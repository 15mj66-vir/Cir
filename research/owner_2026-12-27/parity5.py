import sys,types;sys.path.insert(0,'/home/claude/15mj66-vir/cir')
from brk import *
import decide as Z
F=Z.Fast.__new__(Z.Fast)
for ix in LOT:
    P=prep(ix,5);R=go(P,7,1,1,6,0,4,2000.);S,O,C,K0,st=(P[k] for k in KEY);want={(int(r[0]),int(r[4])):(int(r[1]),int(r[5]),round(r[9],3)) for r in R};got={}
    for d in range(15,len(S)):
        free=cnt=0
        for b in range(2,75):
            i=(b+1)*5-1;m0=i+1
            if i>=324 or cnt>=4:break
            if m0<free:continue
            k=Z.Day(*(np.concatenate([P[q][max(d-20,0):d],np.where(np.arange(75)<=b,P[q][d],np.nan)[None]]) for q in'ohlc'),5);f=k.decision(b)
            if not f:continue
            s=f[0];x=S[d,i];at=np.round(x/st)*st;j=int(round((at-K0[d])/st));sd=(C[d,0,j,i]+C[d,1,j,i])/x*100 if 0<=j<64 else None
            if Z.missing(k,x,s,sd):continue
            dist=F.away(k,x,b,s);K=at-s*2*st;j=int(round((K-K0[d])/st));cp=0 if s>0 else 1
            if not 0<=j<64:continue
            e=O[d,cp,j,m0];e=C[d,cp,j,i] if not np.isfinite(e) else e
            if not e>=3:continue
            n,per=Z.X.size(e,dist,LOT[ix],2000.)
            if n<1:continue
            p=dict(side=s,m=m0,top=x,stop=x-s*dist,a=float(k.A[b]),e=e+max(.05,.0025*e),per=per);z=360
            for t in range(m0,360):
                F.follow(p,S[d,:t+1],None);p['m']=t+1
                if p.get('hit'):z=t;break
                q=C[d,cp,j,t];iv=(S[d,t]-K)*s;p['px']=q if q>iv else max(iv,q if np.isfinite(q) else 0)
                if F.lost(p):z=t;break
            z=min(z+1,374);got[(d,m0)]=(s,z,round(dist,3));free=z;cnt+=1
    dif=[(q,want.get(q),got.get(q)) for q in sorted(set(want)|set(got)) if want.get(q)!=got.get(q)];print(ix,len(want),len(got),'different',len(dif),dif[:5])
