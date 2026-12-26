# the team as it will trade: PUT full risk, CALL only after a quiet open at half risk, whole lots, 5-ATR trail, optional cut at the planned loss
from rob import *;import json
T_=[i for i in good if not bt.NAMES[i].endswith('_m') and 'retest' not in bt.NAMES[i]]
def carry(x):
    i=np.where(np.isfinite(x),np.arange(len(x)),0);np.maximum.accumulate(i,out=i);return x[i]
Q={ix:bt.load(ix) for ix in D};LOT=dict(NIFTY=65,SENSEX=20)
def go(cut=1.,risk=5000,mx=2,callrisk=.5,verbose=0,gap=.3,pd=.6,ip=1.,sd=1.,ds=2.,trail=6.):
    out=[]
    for ix in D:
        day,G,R,T,X,P=D[ix];q=Q[ix];st=float(q['step']);k=(X[:,I['inPD']]>ip)&(X[:,I['strad']]<sd)&(X[:,I['dist']]>ds)&np.isin(G[:,0],T_)&((G[:,3]<0)|((X[:,I['gap']]<gap)&(X[:,I['pday']]<pd)));k=np.where(k)[0];k=k[np.lexsort((G[k,0],G[k,2],G[k,1]))];ld=-1
        for a in k:
            _,d,b,s,dist,A=G[a];d,b,s=int(d),int(b),int(s)
            if d!=ld:ld=d;free=0;n=0
            m0=(b+1)*5
            if m0<free or n>=mx:continue
            x0=q['S'][d,m0-1];K=np.round(x0/st)*st-s*2*st;j=int(round((K-q['K0'][d])/st));cp=0 if s>0 else 1
            if not 0<=j<64:continue
            p=carry(q['C'][d,cp,j].astype(float));o=q['O'][d,cp,j].astype(float);S=q['S'][d];p=np.fmax(p,np.r_[S[0],S[:-1]]*0+np.maximum((S-K)*s,0));e=o[m0] if np.isfinite(o[m0]) else p[m0-1]
            if not np.isfinite(e) or e<3:continue
            f=max(.05,.0025*e);e2=e+f;per=min(.65*dist,e)+f*2+.0035*e;N=int(risk*(1 if s<0 else callrisk)/(per*LOT[ix]+47.2/3))
            if N<1:out.append((day[d],ix,s,None,0,0,0,0));continue
            stp=x0-s*dist;top=x0;m=m0;w='समय'
            while m<360:
                y=S[m];top=max(top,y) if s>0 else min(top,y)
                if (y-stp)*s<=0:w='stop';break
                if cut and p[m]-e2<=-cut*per:w='कटा';break
                v=top-s*trail*A;stp=max(stp,v) if s>0 else min(stp,v);m+=1
            z=m+1 if m<360 else 360;x=o[z] if np.isfinite(o[z]) else p[z];x2=x-max(.05,.0025*x);qty=N*LOT[ix];pnl=(x2-e2)*qty-.00175*(e+x)*qty-47.2;out.append((day[d],ix,s,int(G[a,0]),pnl,pnl/risk,N,z-m0));free=z;n+=1
    return out
def rep(o,t=''):
    y=np.array([x[5] for x in o if x[3] is not None]);sk=sum(x[3] is None for x in o);dd={}
    for x in o:
        if x[3] is not None:dd[x[0]]=dd.get(x[0],0)+x[4]
    e=np.cumsum([dd[d] for d in sorted(dd)]);pk=np.maximum.accumulate(np.r_[0,e]);fall=(pk[1:]-e).max();yr={}
    for d,v in dd.items():yr[d[:4]]=yr.get(d[:4],0)+v
    v=np.array(list(dd.values()));print(t,s(y),'skipped',sk,'worst',y.min().round(2),'1%',np.quantile(y,.01).round(2),'total Rs %d fall %d'%(e[-1],fall),'t/day %.2f'%(v.mean()/v.std()*len(v)**.5),{k:round(x/1e4,1) for k,x in sorted(yr.items())})
if __name__=='__main__':
    for c in(0,1,1.25,1.5):rep(go(c),f'cut {c}')
    o=go(1.)
    for ix in D:
        for sd in(-1,1):
            for l in(False,True):z=[x for x in o if x[1]==ix and x[2]==sd and (x[0]>='2025')==l and x[3] is not None];print(ix,sd,'2025-26' if l else 'before ',s([x[4]/(5000 if sd<0 else 2500) for x in z]))
    rep(go(1.,mx=1),'one a day');rep(go(1.,mx=3),'three a day');rep(go(1.,callrisk=1),'CALL full');rep(go(1.,callrisk=0.0001),'PUT only')
    pickle.dump(o,open('last.pkl','wb'))
