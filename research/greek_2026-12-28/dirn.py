# COMPRESSION breakout/breakdown and MOMENTUM: bare, and with "only good momentum" filters chosen before 2025, judged on 2025-26
import pickle,numpy as np,itertools,bt
from learn import FN
D=pickle.load(open('learn.pkl','rb'));I={n:i for i,n in enumerate(FN)};NM=bt.NAMES
BK=dict(comp=[i for i,n in enumerate(NM) if n.startswith('comp') and n.endswith('_t')],mom=[i for i,n in enumerate(NM) if n.startswith('mom')])
P={}
for b,L in BK.items():
    for ix in D:
        day,G,R,T,X,_=D[ix];k=np.where(np.isin(G[:,0],L))[0];k=k[np.lexsort((G[k,2],G[k,1]))];P[b,ix]=(np.array(day),G[k],R[k],T[k],X[k])
import numba as nb
@nb.njit
def pick(d,b,T,m,mx=2):
    o=np.zeros(len(d),np.bool_);ld=-1;free=0;n=0
    for a in range(len(d)):
        if not m[a]:continue
        if d[a]!=ld:ld=d[a];free=0;n=0
        if (b[a]+1)*5>=free and n<mx:o[a]=True;free=T[a];n+=1
    return o
def res(b,f,e,fo):
    A=[];B=[]
    for ix in D:
        day,G,R,T,X=P[b,ix];ip,sd,ef,vs,dy,ds=f;m=(X[:,I['inPD']]>ip)&(X[:,I['strad']]<sd)&(X[:,I['eff']]>=ef)&(X[:,I['mom30']]>=vs)&(X[:,I['day']]>dy)&(X[:,I['dist']]>ds)&np.isfinite(R[:,e,fo]);k=pick(G[:,1],G[:,2],T[:,e],m);l=day[G[:,1].astype(int)]>='2025';A.append(R[k&~l,e,fo]);B.append(R[k&l,e,fo])
    return A,B
q=lambda y:'n%4d %+.3f w%2.0f'%(len(y),y.mean(),100*(y>0).mean()) if len(y) else 'none'
for b in BK:
    print('==',b,'bare');
    for e in(2,1,7,6):
        A,B=res(b,(-9,99,0,-99,-99,0),e,1);print('  ',bt.EX[e],'ITM2 NIFTY',q(A[0]),'|',q(B[0]),' SENSEX',q(A[1]),'|',q(B[1]))
    row=[]
    for f in itertools.product((-9,.5,1.),(99,1.2,1.),(0,.4,.6),(-99,1.,3.),(-99,.3),(0,2.)):
        for e in(2,1,7,4,10):
            for fo in(0,1,3):
                A,B=res(b,f,e,fo);a=np.concatenate(A);u=np.concatenate(B)
                if len(a)<60 or len(u)<25 or min(len(A[0]),len(A[1]))<15:continue
                row.append((a.mean()/a.std()*len(a)**.5 if min(A[0].mean(),A[1].mean())>0 else -9,f,bt.EX[e],bt.FO[fo],len(a),a.mean(),(a>0).mean(),len(u),u.mean(),(u>0).mean(),u.mean()/u.std()*len(u)**.5))
    row.sort(key=lambda r:-r[0]);print(len(row),'filters; earned before',sum(r[5]>0 for r in row),'after',sum(r[8]>0 for r in row));T=row[:50];print('best 50 by the years before 2025: after, share earning',np.mean([r[8]>0 for r in T]),'mean',np.mean([r[8] for r in T]).round(3))
    for r in row[:15]:print('t%5.2f inPD>%g prem<%g eff>%g mom>%g day>%g stop>%g %-7s %-6s| n%4d %+.3f w%.2f | n%4d %+.3f w%.2f t%5.2f'%(r[0],*r[1],*r[2:]))
