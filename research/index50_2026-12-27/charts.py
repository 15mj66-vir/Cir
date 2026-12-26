# every trade of the engine's rule with its day: candles, stop as it moved, premium, and what was right or wrong with it
from last import *
import json,gzip
RISK=3000;TR,CUT=6.,1.25;out=[]
for ix in D:
    day,G,R,T,X,P=D[ix];q=Q[ix];st=float(q['step']);k=(X[:,I['inPD']]>1)&(X[:,I['strad']]<1)&(X[:,I['dist']]>2)&np.isin(G[:,0],T_)&((G[:,3]<0)|((X[:,I['gap']]<.3)&(X[:,I['pday']]<.6)));k=np.where(k)[0];k=k[np.lexsort((G[k,0],G[k,2],G[k,1]))];ld=-1
    for a in k:
        _,d,b,s,dist,A=G[a];d,b,s=int(d),int(b),int(s)
        if d!=ld:ld=d;free=0;n=0
        m0=(b+1)*5
        if m0<free or n>=2:continue
        S=q['S'][d];x0=S[m0-1];K=np.round(x0/st)*st-s*2*st;j=int(round((K-q['K0'][d])/st));cp=0 if s>0 else 1
        if not 0<=j<64:continue
        p=carry(q['C'][d,cp,j].astype(float));o=q['O'][d,cp,j].astype(float);p=np.fmax(p,np.maximum((S-K)*s,0));e=o[m0] if np.isfinite(o[m0]) else p[m0-1]
        if not np.isfinite(e) or e<3:continue
        f=max(.05,.0025*e);e2=e+f;per=min(.65*dist,e)+f*2+.0035*e;N=int(RISK/(per*LOT[ix]+47.2/3))
        if N<1:continue
        sp=x0-s*dist;top=x0;m=m0;path=[[m0,round(sp,1)]];w='day'
        while m<360:
            y=S[m];top=max(top,y) if s>0 else min(top,y)
            if (y-sp)*s<=0:w='stop';break
            if p[m]-e2<=-CUT*per:w='loss';break
            v=top-s*TR*A;z=max(sp,v) if s>0 else min(sp,v)
            if abs(z-sp)>.05:sp=z;path.append([m+1,round(sp,1)])
            m+=1
        z=m+1 if m<360 else 360;x=o[z] if np.isfinite(o[z]) else p[z];x2=x-max(.05,.0025*x);qty=N*LOT[ix];pnl=(x2-e2)*qty-.00175*(e+x)*qty-47.2;free=z;n+=1
        fav=lambda y:(y-x0)*s; hold=S[m0:z];bi=m0+int(np.argmax(fav(hold)));aft=S[z:360] if z<360 else S[z:z+1];ai=z+int(np.argmax(fav(aft))) if len(aft) else z;got=fav(S[z-1]);best=fav(S[bi]);later=fav(S[ai])
        r1=per*qty
        # what the chart says
        if pnl>0:kind='good' if later<=best+.5*dist else 'early'          # sold, and the move then went on by half a stop or more
        elif best<.3*dist:kind='wrong' if later<dist else 'shake'          # never went our way; or was thrown out and then it ran a full stop distance
        elif later>=dist:kind='shake'
        elif best>=dist:kind='gave'          # had been a full stop distance up, and all of it was given back
        else:kind='weak'
        c5=S[:375].reshape(75,5);oo=np.r_[c5[0,0],c5[:-1,4]];hh=np.maximum(c5.max(1),oo);ll=np.minimum(c5.min(1),oo);ds=S[:0];ph,pl=q['S'][d-1].max(),q['S'][d-1].min();mid,rg=(ph+pl)/2,ph-pl
        pp=np.array([x if np.isfinite(x) else np.nan for x in p[4::5]]);t5=[[p0[0],p0[1]] for p0 in path];keep=[t5[0]]
        for u in t5[1:]:
            if u[0]-keep[-1][0]>=5 or u is t5[-1]:keep.append(u)
        out.append(dict(d=str(day[d]),s=ix,sd=s,w=bt.NAMES[int(_)],K=int(K),n=N,q=qty,a=m0,z=int(z),e=round(float(e2),2),x=round(float(x2),2),pnl=round(float(pnl)),out=w,x0=round(float(x0),1),y0=round(float(S[z-1]),1),best=int(bi),later=int(ai),bp=round(float(best),1),lp=round(float(later),1),gp=round(float(got),1),dist=round(float(dist),1),plan=round(float(r1)),k=kind,stop=keep,c=[[round(float(v),1) for v in r] for r in zip(oo,hh,ll,c5[:,4])],p=[None if not np.isfinite(v) else round(float(v),2) for v in pp],ph=round(float(ph),1),pl=round(float(pl),1),lo=round(float(mid-rg),1),hi=round(float(mid+rg),1)))
out.sort(key=lambda t:(t['d'],t['a'],t['s']));y=np.array([t['pnl'] for t in out]);print(len(out),y.sum(),(y>0).mean())
KN=dict(good='सही पकड़ा',early='जल्दी निकले',wrong='entry ग़लत',shake='stop के बाद चला',gave='फ़ायदा लौटाया',weak='चाल कमज़ोर')
for t in('all','60'):
    L=[o for o in out if t=='all' or o['d']>='2026-08-18'];print(t,len(L),sum(o['pnl'] for o in L));[print('  ',v,len(z:=[o for o in L if o['k']==k_]),sum(o['pnl'] for o in z),'caught pts %.0f best pts %.0f'%(np.mean([o['gp'] for o in z] or [0]),np.mean([max(o['bp'],o['lp']) for o in z] or [0]))) for k_,v in KN.items()]
s=json.dumps(out,separators=(',',':'));open('index50_trades.json.gz','wb').write(gzip.compress(s.encode(),9));print(len(s),len(gzip.compress(s.encode(),9)))
