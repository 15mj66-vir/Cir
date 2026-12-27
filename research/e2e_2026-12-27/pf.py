"""Portfolio of the answers. Usage: python3 pf.py"""
import pickle,numpy as np,json,sys
from sklearn.ensemble import HistGradientBoostingRegressor as HG
from sklearn.linear_model import Ridge
R,N,D,K=pickle.load(open('rows.pkl','rb'));z=np.load('panel.npz');nm={s:i for i,s in enumerate(map(str,z['n']))};C=z['x'][3][[nm[s] for s in N]].astype(float)
for i in range(1,C.shape[1]):q=np.isnan(C[:,i]);C[q,i]=C[q,i-1]
Y=np.array([D[x['t']][:4] for x in R]);T=np.array([x['t'] for x in R]);r=np.array([x['r'] for x in R]);ex=np.array([x['ex'] for x in R]);yes=np.array([x['yes'] for x in R]);P=np.array([x['P'] for x in R]);rs=np.array([x['m'][6] for x in R]);S0=T.min();nf=K['nf'];n=len(D)
def cagr(e):yr=(len(e))/248.;return 100*((e[-1]/e[0])**(1/yr)-1)
def dd(e):return 100*float((1-e/np.maximum.accumulate(e)).max())
def pf(sel,score,a=S0,b=n,risk=5000.,cap=2e5,slots=20,new=4,seed=0,cash=0.):
    """Next-open entries in order of score. risk in rupees a trade, cap a position, total at most the capital, at most `new` a day, nothing new after a day that lost 1.5%."""
    E0=2e6;real=E0;O=[];eq=[];g=np.random.default_rng(seed);tie=g.random(len(R));by={}
    for i in np.where(sel&(T>=a)&(T<b-1))[0]:by.setdefault(T[i],[]).append(i)
    nT=0;res=[];last=E0
    for t in range(a,b):
        for p in [p for p in O if p[1]<=t]:real+=p[3];O.remove(p);res.append(p[4])
        # answers of the evening before are bought today
        used=sum(p[2]*p[5] for p in O);cur=real+sum(p[2]*(C[p[6],t-1]-p[5]) for p in O);names={p[6] for p in O};k=0
        if len(eq)<2 or eq[-1]/eq[-2]>.985:
            for i in sorted(by.get(t-1,[]),key=lambda i:(-score[i],tie[i])):
                x=R[i]
                if k>=new or len(O)>=slots:break
                if x['j'] in names:continue
                q=int(min(min(risk,.005*cur)/(x['e']-x['st']),cap/x['e'],(cur-used)/x['e'],.01*x['tv']/x['e']))
                if q*x['e']<5000:continue
                O.append((x['e'],max(int(ex[i]),t),q,x['r']*q*(x['e']-x['st']),x['r'],x['e'],x['j']));used+=q*x['e'];names.add(x['j']);k+=1;nT+=1
                if ex[i]<=t:p=O.pop();real+=p[3];res.append(p[4])
        eq.append(real+sum(p[2]*(C[p[6],t]-p[5]) for p in O))
    return np.array(eq),np.array(res)
def yrs(e,a=S0):
    o={};d=[D[t][:4] for t in range(a,a+len(e))];pv=e[0]
    for y in sorted(set(d)):k=max(i for i,q in enumerate(d) if q==y);o[y]=round(100*(e[k]/pv-1),1);pv=e[k]
    return {k:float(v) for k,v in o.items()}
def line(nme,sel,score,**k):
    X=[pf(sel,score,seed=s,**k) for s in range(5)];a=k.get('a',S0);e=np.mean([x[0] for x in X],0);res=np.concatenate([x[1] for x in X]);w=100*(res>0).mean();print(f"{nme:34s} trades {len(res)//5:5d} win {w:3.0f} avgR {res.mean():+.3f} CAGR {np.mean([cagr(x[0]) for x in X]):+5.1f} ({min(cagr(x[0]) for x in X):+.1f}..{max(cagr(x[0]) for x in X):+.1f}) maxDD {np.mean([dd(x[0]) for x in X]):4.1f}",yrs(e,a),flush=True);return dict(n=len(res)//5,win=round(w),avg=round(float(res.mean()),3),cagr=round(float(np.mean([cagr(x[0]) for x in X])),1),lo=round(min(cagr(x[0]) for x in X),1),hi=round(max(cagr(x[0]) for x in X),1),dd=round(float(np.mean([dd(x[0]) for x in X])),1),y=yrs(e,a))
if __name__=='__main__':
    OUT={};one=np.zeros(len(R));print('signals',len(R),'yes',yes.sum(),'avg all',r.mean().round(3),'yes',r[yes].mean().round(3),'no',r[~yes].mean().round(3))
    OUT['nifty']=dict(cagr=round(cagr(nf[S0:]),1),dd=round(dd(nf[S0:]),1),y=yrs(nf[S0:]));print('NIFTY',OUT['nifty'])
    OUT['blind']=line('no analysis, any signal',np.ones(len(R),bool),one);OUT['agents']=line('agents say yes',yes,one);OUT['agents_rank']=line('agents yes, best P first',yes,P);OUT['no']=line('agents say no',~yes,one)
    # learner: every reading of the evening; year by year, only trades closed before the year began
    F=np.array([[*x['m'],*x['v'],x['P'],*x['rg'],x['rr'],x['mv'],x['dp'],x['nk'],*x['raw'],np.log(x['tv']),(x['e']-x['st'])/x['e'],K['B'][x['t']],K['vx'][x['t']]/K['vm'][x['t']],nf[x['t']]/nf[max(0,x['t']-50):x['t']+1].mean()-1,nf[x['t']]/nf[max(0,x['t']-200):x['t']+1].mean()-1,nf[x['t']]/nf[x['t']-20]-1] for x in R],float);F=np.c_[F,np.array([x['V'] for x in R],float)[:,1:]];F=np.nan_to_num(F);print('readings',F.shape)
    yv=np.clip(r,-1.5,6);w=np.array([1/(T==t).sum() for t in range(n) if (T==t).any()]);cnt=dict(zip(*np.unique(T,return_counts=True)));sw=np.array([1/np.sqrt(cnt[t]) for t in T]);pr={k:np.full(len(R),np.nan) for k in('tree','ridge')};qt={k:np.full(len(R),np.nan) for k in pr}
    for y in range(2020,2027):
        a=next(i for i,d in enumerate(D) if d>=f'{y}-01-01');tr=ex<a;te=Y==str(y);mu,sd=F[tr].mean(0),F[tr].std(0)+1e-9
        m1=HG(max_iter=150,learning_rate=.04,max_leaf_nodes=8,min_samples_leaf=300,l2_regularization=50,random_state=0).fit(F[tr],yv[tr],sample_weight=sw[tr]);m2=Ridge(alpha=3000).fit((F[tr]-mu)/sd,yv[tr],sample_weight=sw[tr])
        for k,f in(('tree',m1.predict),('ridge',lambda q:m2.predict((q-mu)/sd))):
            pr[k][te]=f(F[te]);qt[k][te]=np.quantile(f(F[tr]),.5)
        print(y,'trained',tr.sum(),{k:[round(float(np.corrcoef(pr[k][te],yv[te])[0,1]),3)] for k in pr},flush=True)
    A=next(i for i,d in enumerate(D) if d>='2020-01-01');OUT['nifty20']=dict(cagr=round(cagr(nf[A:]),1),dd=round(dd(nf[A:]),1));print('from 2020: NIFTY',OUT['nifty20'])
    OUT['agents20']=line('agents yes (2020+)',yes,one,a=A);OUT['blind20']=line('any signal (2020+)',np.ones(len(R),bool),one,a=A)
    for k in pr:
        p=np.nan_to_num(pr[k],nan=-9);ok=p>np.maximum(0,qt[k]);OUT[k]=line(f'{k}: learned alone',ok,p,a=A);OUT[k+'_ag']=line(f'{k}: agents yes and learned yes',ok&yes,p,a=A);OUT[k+'_rank']=line(f'{k}: agents yes, learner ranks',yes,p,a=A)
    # market first: new purchases only while NIFTY is above its 200-day mean / breadth over half
    t2=np.array([nf[t]>nf[t-199:t+1].mean() for t in T]);t3=np.array([K['B'][t]>.5 for t in T]);OUT['trend']=line('agents yes + NIFTY over 200d',yes&t2,one,a=A);OUT['breadth']=line('agents yes + breadth>50%',yes&t3,one,a=A)
    np.savez('pred.npz',**pr,**{'q_'+k:v for k,v in qt.items()});json.dump(OUT,open('e2e.json','w'),indent=0)
