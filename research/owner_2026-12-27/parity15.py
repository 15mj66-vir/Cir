# the live module against the study: same trades, candle by candle, on every session
import sys;sys.path.insert(0,'/home/claude/15mj66-vir/cir')
from owner import *
import decide as Z,json
json_ok=0;bad=[];tot=0
for ix in LOT:
    P=extra(prep(ix,15));R=go(P,7,1,4,1,2,3);S=P['S'];n=len(S);st=P['step'];O=P['O'];C=P['C'];want={(int(r[0]),int(r[4])):(int(r[1]),int(r[5]),round(r[9],3)) for r in R};got={}
    for d in range(15,n):
        free=0;cnt=0
        for b in range(2,24):
            i=(b+1)*15-1
            if i>=320 or cnt>=4:break
            if i<free:continue
            o,h,l,c=(P[q][max(d-20,0):d+1].copy() for q in'ohlc')
            for q in(o,h,l,c):q[-1,b+1:]=np.nan
            k=Z.Day(o,h,l,c);f=k.decision(b)
            if not f:continue
            s=f[0];m=Z.trigger(k,S[d],b,s)
            if m is None:continue
            x=S[d,m];at=np.round(x/st)*st;j=int(round((at-P['K0'][d])/st));sd=(C[d,0,j,m]+C[d,1,j,m])/x*100 if 0<=j<64 else None
            if Z.missing(k,x,s,sd):continue
            a=k.A[b];dist=float(np.clip((x-k.stop(b,s))*s,.3*a,4*a));K=at-s*2*st;jj=int(round((K-P['K0'][d])/st));cp=0 if s>0 else 1;e=O[d,cp,jj,m+1] if 0<=jj<64 else np.nan
            if not np.isfinite(e):e=C[d,cp,jj,m] if 0<=jj<64 else np.nan
            if not e>=3 or Z.X.size(e,dist,LOT[ix],3000.)[0]<1:continue
            stp=x-s*dist;z=None
            for t in range(m+1,360):
                if (S[d,t]-stp)*s<=0:z=t+1;break
                if t%15==14 and t//15>b+1:
                    kk=Z.Day(*(np.concatenate([P[q][max(d-20,0):d],np.where(np.arange(25)<=t//15,P[q][d],np.nan)[None]]) for q in'ohlc'))
                    if min(kk.tired(t//15,s),t//15-b-1)>=3:z=t+1;break
            z=z or 361;z=min(z,374);got[(d,m+1)]=(s,z,round(dist,3));free=z;cnt+=1
    dif=[(q,want.get(q),got.get(q)) for q in set(want)|set(got) if want.get(q)!=got.get(q)];print(ix,len(want),len(got),'different',len(dif),dif[:6])
