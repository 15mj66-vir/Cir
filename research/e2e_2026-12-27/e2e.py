"""The whole app as one trader, 2018-26: every evening the agents read market, chart, regime and reward-to-risk of every signal, say yes or no, and only from those answers are trades taken, with the app's own limits. Then: can a learner that sees every reading (all agents, 200 checks) choose better? It learns only from trades already closed (year by year) and chooses in the next year."""
import pickle,sys,json,datetime as dt,numpy as np
sys.path[:0]=['/home/claude/cir'];import room,regime as GG
from sklearn.ensemble import HistGradientBoostingRegressor as HG
from sklearn.linear_model import Ridge
L,N,D=pickle.load(open('sig.pkl','rb'));K=pickle.load(open('mkt.pkl','rb'));assert K['N']==N;DIP=('meanrev','pullback');OFF=DIP+('supertrend','emacross','choch');c,e20,e50,e200=K['e'];vx=K['vix'];n=len(vx);vm=np.array([np.nanmedian(vx[max(0,t-250):t+1]) for t in range(n)]);B=K['B'];g=room.sgn;nz=lambda q:float(np.nan_to_num(q,nan=.5))
def mk(j,t):return [1 if c[t]>e20[t]>e50[t]>e200[t] or c[t]>e50[t]>e200[t] and e20[t]>e50[t] else -1 if c[t]<e50[t] else 0,g(B[t],.55,.40),g(B[t]-B[t-10],.05,-.05),g(K['hi'][t]-K['lo'][t],.01,-.005),g(-vx[t]/vm[t],-.95,-1.15),g(nz(K['SR'][j,t]),.55,.45),g(nz(K['RS'][j,t]),.8,.5)]
# one row a name and day: k j t r exit e st turn raw V votes rg rr fresh
M={}
for x in L:M.setdefault((x[1],x[2]),[]).append(x)
R=[]
for (j,t),X in M.items():
    ks=[x[0] for x in X];x=X[0];mv=[k for k in ks if k not in OFF];dp=[k for k in ks if k in DIP]
    if not mv and not dp:continue
    k,j,t,r,ex,e,st,tv,raw,V,vo,rg,rr,fr=x;m=mk(j,t);v=[vo[a] for a in room.AG];P=room.BASE+sum(room.W[a][1-vo[a]] for a in room.AG);gr=GG.grade(dict(st=rg[0],pc=rg[1],ts=rg[2])) if rg else 'B'
    ms=sum(q>0 for q in m)>sum(q<0 for q in m);tot=sum(q>0 for q in m+v)>sum(q<0 for q in m+v);yes=gr!='C' and ((bool(mv) and P>0 and ms and tot and rr>=2) or (bool(dp) and vo['wk']>0))
    R.append(dict(j=j,t=t,r=r,ex=ex,e=e,st=st,tv=tv,raw=raw,V=V,v=v,m=m,P=P,rg=rg or (0,.5,0),rr=min(rr,20),mv=bool(mv),dp=bool(dp),nk=len(ks),yes=yes))
R.sort(key=lambda x:(x['t'],x['j']));print('rows',len(R),D[R[0]['t']],D[R[-1]['t']])
pickle.dump((R,N,D,dict(nf=c,B=B,vx=vx,vm=vm)),open('rows.pkl','wb'))
