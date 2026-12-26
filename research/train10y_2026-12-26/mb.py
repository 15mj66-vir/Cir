"""Which shares gave more than 20% in the next year / three years? Every month end 2016-2025, every share alive on that day, the dead ones too."""
from sim import *
import pickle
TO=A[5]
CF=C.copy()
for t in range(1,T):CF[:,t]=np.where(np.isnan(CF[:,t]),CF[:,t-1],CF[:,t])
last=np.array([np.where(~np.isnan(C[i]))[0].max() if (~np.isnan(C[i])).any() else -1 for i in range(N)])
f=lambda k,i,t:np.asarray(X[K[k]])[i,t]
rows=[];TS=list(range(260,T,21));TS[-1]=T-1
HF=np.where(np.isnan(H),-1,H);hiall=np.maximum.accumulate(HF,1)
lr=np.diff(np.log(CF),axis=1,prepend=np.nan);
for t in TS:
    i=np.where(~np.isnan(X[0][:,t])&(C[:,t]>20)&(X[K['to']][:,t]>2e7)&~np.isnan(CF[:,t-252]))[0]
    g=lambda n:CF[i,t]/CF[i,max(0,t-n)]-1
    vol=np.nanstd(lr[i,t-252:t+1],axis=1)*15.87;dw=np.nanstd(np.where(lr[i,t-252:t+1]<0,lr[i,t-252:t+1],0),axis=1)*15.87
    s200=C[i,t]/f('e200',i,t)-1;sl=f('e200',i,t)/f('e200',i,max(t-60,0))-1
    pos12=np.nanmean([CF[i,t-21*k]>CF[i,t-21*k-21] for k in range(12)],0)
    F=np.column_stack([g(21),g(63),g(126),CF[i,t-21]/CF[i,t-252]-1,g(500) if t>=500 else np.full(len(i),np.nan),vol,dw,s200,sl,C[i,t]/hiall[i,t]-1,f('hh250',i,t)/C[i,t]-1,pos12,np.log(f('to',i,t)),f('to',i,t)/np.maximum(np.nanmean(TO[i,max(0,t-250):t-60],1),1),f('r14',i,t),fno[i,t]*1.,g(252)/np.maximum(vol,.05)])
    def fw(n):
        if t+n>=T:return np.full(len(i),np.nan)
        return CF[i,t+n]/CF[i,t]-1
    rows.append((t,i,F,fw(248),fw(744),np.array([ (np.nanmin(CF[k,t+1:t+249])/CF[k,t]-1) if t+249<=T else np.nan for k in i])))
pickle.dump(rows,open(W+'mb.pkl','wb'));a=np.concatenate([r[3] for r in rows]);a=a[~np.isnan(a)];b=np.concatenate([r[4] for r in rows]);b=b[~np.isnan(b)]
print(len(rows),len(a),'1y >20%:',(a>.2).mean(),'median',np.median(a),'| 3y >72.8% (20% CAGR):',(b>.728).mean(),len(b))
from sklearn.ensemble import HistGradientBoostingClassifier as HC, HistGradientBoostingRegressor as HR
yr=np.array([int(d[:4]) for d in DS]);res=[]
def rk(F):
    R=np.empty_like(F)
    for c in range(F.shape[1]):v=F[:,c];o=np.argsort(np.argsort(np.where(np.isnan(v),-9e9,v)));R[:,c]=o/max(1,len(v)-1)
    return R
RK=[rk(r[2]) for r in rows]
def score(tr,te,h):
    P=0
    A=np.concatenate([RK[k] for k in tr]);y=np.concatenate([rows[k][h] for k in tr]);th=.2 if h==3 else .728;q=~np.isnan(y)
    for s in range(3):m=HC(max_iter=120,learning_rate=.04,max_leaf_nodes=8,min_samples_leaf=300,l2_regularization=20,random_state=s,max_features=.5).fit(A[q],y[q]>th);P=P+m.predict_proba(RK[te])[:,1]
    return P/3
simple=lambda k:(RK[k][:,2]+RK[k][:,3]+RK[k][:,16]+RK[k][:,9])/4-9*((rows[k][2][:,7]<0)|(rows[k][2][:,8]<0))
for h,n in((3,248),(4,744)):
    th=.2 if h==3 else .728;out={'model':[],'simple':[],'all':[]};cal=[]
    for k in range(len(rows)):
        t=rows[k][0]
        if t+n>=T or yr[t]<2018+(h==4):continue
        tr=[j for j in range(k) if rows[j][0]+n<=t]
        if len(tr)<10 or k%3:continue
        p=score(tr,k,h);y=rows[k][h];o=np.argsort(-p)[:25];z=np.argsort(-simple(k))[:25];out['model'].append((yr[t],(y[o]>th).mean(),np.nanmean(y[o]),np.nanmedian(y[o])));out['simple'].append((yr[t],(y[z]>th).mean(),np.nanmean(y[z]),np.nanmedian(y[z])));out['all'].append((yr[t],(y>th).mean(),np.nanmean(y),np.nanmedian(y)));cal.append((p,y>th))
    for nm,v in out.items():
        v=np.array(v);print(h,nm,'n',len(v),'hit',round(100*v[:,1].mean(),1),'avg',round(100*v[:,2].mean(),1),'med',round(100*v[:,3].mean(),1),{int(z):round(100*v[v[:,0]==z,1].mean()) for z in np.unique(v[:,0])})
