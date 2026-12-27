# Anything that wins 55-95% AND earns: credit spreads, debit spreads, bought options and futures on every setup, in the direction of the setup. Chosen on the years before 2025, judged on 2025-26.
import numpy as np,pickle,bt,itertools,warnings;warnings.filterwarnings('ignore')
import numba as nb
from learn import FN
from side import carry,LOT
I={n:i for i,n in enumerate(FN)};NM=bt.NAMES;D=pickle.load(open('learn.pkl','rb'))
FORM=[('cr',m,w) for m in(-2,0,2,4) for w in(2,4)]+[('db',m,w) for m in(-2,0) for w in(2,4)]+[('buy',-2,0),('buy',0,0),('fut',0,0)]
EXN=('end','stop','trail6','trail3','t.5','t1','t.3+trail6')
def build():
    out={}
    for ix in D:
        q=bt.load(ix);S=q['S'];C=q['C'];K0=q['K0'];st=float(q['step']);day,G,R,T,X,P=D[ix];g=np.where((X[:,I['inPD']]>0)&~np.isin(G[:,0],[NM.index(n) for n in('sweep','fade2','fade25','choch','last')]+[i for i,n in enumerate(NM) if n.endswith('_m')]))[0];g=g[np.lexsort((G[g,0],G[g,2],G[g,1]))]
        V=np.full((len(g),len(FORM),len(EXN)),np.nan,np.float32);Z=np.full(V.shape,360,np.int16);ML=np.full((len(g),len(FORM)),np.nan,np.float32)
        for a,r in enumerate(g):
            d,b,s=int(G[r,1]),int(G[r,2]),int(G[r,3]);A=G[r,5];dist=max(G[r,4],2*A);m0=(b+1)*5;x0=S[d,m0-1];Y=S[d,m0:361]*1.;n=len(Y);u=(Y-x0)*s;top=np.maximum(np.maximum.accumulate(u),0);tp=np.r_[0,top[:-1]];stp=u<=-dist;t6=u<=np.maximum(-dist,tp-6*A);t3=u<=np.maximum(-dist,tp-3*A);j=int(round((x0-K0[d])/st))
            for f,(k,m,w) in enumerate(FORM):
                if k=='fut':g_=u*LOT[ix];cost=np.full(n,.00064*x0*LOT[ix]+47.2);ml=dist*LOT[ix]+cost[0];ref=ml
                else:
                    if k=='cr':cp=1 if s>0 else 0;a1=j-s*m;a2=a1-s*w;sg=-1          # sold on the far side of the move, bought further out
                    elif k=='db':cp=0 if s>0 else 1;a1=j+s*m;a2=a1+s*w;sg=1
                    else:cp=0 if s>0 else 1;a1=j+s*m;a2=None;sg=1
                    if not(0<=a1<64 and(a2 is None or 0<=a2<64)):continue
                    L=carry(np.stack([C[d,cp,a1]]+([C[d,cp,a2]] if a2 is not None else [])).astype(float)[:,max(m0-10,0):361])[:,min(m0,10):]
                    if not np.isfinite(L[:,0]).all():continue
                    v=L[0]-(L[1] if a2 is not None else 0);c0=v[0]
                    if c0<=1:continue
                    ml=(w*st-c0 if k=='cr' else c0)*LOT[ix]
                    if ml<=0:continue
                    g_=sg*(v-c0)*LOT[ix];cost=(.00175*(L[:,:1]+L)+np.maximum(.05,.0025*L[:,:1])+np.maximum(.05,.0025*L)).sum(0)*LOT[ix]+47.2*len(L);ref=c0*LOT[ix]
                ML[a,f]=ml
                for e,h in enumerate((None,stp,t6,t3,stp|(g_>=.5*ref),stp|(g_>=ref),t6|(g_>=.3*ref))):
                    z=int(h.argmax()) if h is not None and h.any() else n-1;z=min(z+1,n-1);V[a,f,e]=g_[z]-cost[z];Z[a,f,e]=m0+z
        out[ix]=(day,G[g],X[g],V,Z,ML);print(ix,len(g),flush=True)
    pickle.dump(out,open('win.pkl','wb'),4)
@nb.njit
def pick(d,b,Z,m,mx):
    o=np.zeros(len(d),np.bool_);ld=-1;free=0;n=0
    for a in range(len(d)):
        if not m[a]:continue
        if d[a]!=ld:ld=d[a];free=0;n=0
        if (b[a]+1)*5>=free and n<mx:o[a]=True;free=Z[a];n+=1
    return o
SET={'compression':[i for i,n in enumerate(NM) if n.startswith('comp')],'momentum':[i for i,n in enumerate(NM) if n.startswith('mom')],'opening range':[NM.index(n) for n in('orb3','orb6','orb12')],'pullback':[NM.index('pull')],'yesterday broken':[NM.index('pd')],'structure':[NM.index('bos')],'noise band':[NM.index('noise')],'all':list(range(len(NM)))}
if __name__=='__main__':
    build();W=pickle.load(open('win.pkl','rb'));row=[]
    for sn,L in SET.items():
        for ip,(sl,sh),dy,ef,ex in itertools.product((0,.5,1.),((0,99),(0,1.),(1.,99)),(-99,.3),(0,.5),(None,0,1)):
            ms={}
            for ix,(day,G,X,V,Z,ML) in W.items():ms[ix]=np.isin(G[:,0],L)&(X[:,I['inPD']]>ip)&(X[:,I['strad']]>=sl)&(X[:,I['strad']]<sh)&(X[:,I['day']]>dy)&(X[:,I['eff']]>=ef)&((X[:,I['exp']]==ex) if ex is not None else True)
            for f in range(len(FORM)):
                for e in range(len(EXN)):
                    A=[];B=[]
                    for ix,(day,G,X,V,Z,ML) in W.items():
                        m=ms[ix]&np.isfinite(V[:,f,e])&(ML[:,f]<=5000);k=pick(G[:,1],G[:,2],Z[:,f,e],m,1);l=np.array(day)[G[:,1].astype(int)]>='2025';A.append(V[k&~l,f,e]);B.append(V[k&l,f,e])
                    a,b=np.concatenate(A),np.concatenate(B)
                    if len(a)<50 or len(b)<25 or min(map(len,A))<12:continue
                    row.append((a.mean()/a.std()*len(a)**.5,sn,ip,sl,sh,dy,ef,ex,FORM[f],EXN[e],len(a),a.mean(),(a>0).mean(),len(b),b.mean(),(b>0).mean(),b.mean()/b.std()*len(b)**.5,min(x.mean() for x in A),min((x.mean() for x in B if len(x)>5),default=0)))
    pickle.dump(row,open('win_rows.pkl','wb'));print('rules',len(row));H=[r for r in row if r[12]>=.55 and r[11]>0 and r[17]>0];print('55%+ and earning in both indices before 2025:',len(H),'; still earning after:',sum(r[14]>0 for r in H),'; still 55%+ and earning in both:',sum(r[14]>0 and r[15]>=.55 and r[18]>0 for r in H));print('all with 55%+ before 2025:',sum(r[12]>=.55 for r in row),'of which losing',sum(r[12]>=.55 and r[11]<=0 for r in row))
    H.sort(key=lambda r:-r[0])
    for n in(20,100,300):print('best',n,'chosen before 2025: earned after',np.mean([r[14]>0 for r in H[:n]]).round(2),'mean',np.mean([r[14] for r in H[:n]]).round())
    for r in H[:24]:print('t%5.2f %-14s far>%g prem %g-%g day>%g eff>%g exp %s %s %-10s| n%4d %+5.0f w%.2f | n%4d %+5.0f w%.2f t%5.2f'%(*r[:7],r[7],*r[8:17]))
    print('--- by form, best 1');seen={}
    for r in H:
        if r[8][0] not in seen:seen[r[8][0]]=1;print(r[8],r)
