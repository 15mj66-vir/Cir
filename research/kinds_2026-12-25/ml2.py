import numpy as np,collections,warnings,sys,pickle; warnings.filterwarnings("ignore")
from sklearn.ensemble import HistGradientBoostingClassifier as H
from sklearn.metrics import roc_auc_score as auc
z=np.load('/home/claude/w/R7.npz'); k,x,X,ml,t,Y,s=[z[a] for a in("k","x","X","ml","t","Y","s")]; FE=list(z["FE"]); mo=np.array([a[:7] for a in Y]); M=sorted(set(mo)); rr=X[:,FE.index("rr")]; cost=X[:,FE.index("cost")]; di=X[:,-1]
x=np.minimum(x,10); base=(cost<=.2)&((k=="fut")|(ml>=1500)); OUT={}
def rep(nm,m):
    v=x[m]; y=collections.defaultdict(list); [y[a].append(b) for a,b in zip(mo[m],v)]; u=[(f"{q}:{v[np.char.startswith(mo[m],q)].mean():+.2f}/{100*(v[np.char.startswith(mo[m],q)]>0).mean():.0f}%") for q in("2025","2026") if np.char.startswith(mo[m],q).any()]
    print(f"  {nm:26} n{m.sum():6} win{100*(v>0).mean():3.0f} avg{v.mean():+.3f} pf{v[v>0].sum()/max(-v[v<0].sum(),1e-9):.2f} rr{np.median(rr[m]):.2f} months+{sum(np.mean(q)>0 for q in y.values())}/{len(y)}",*u)
G={"option buy PUT":(k=="buy2")&(di<0),"option buy CALL":(k=="buy2")&(di>0),"option buy PUT 1:5":(k=="buy5")&(di<0),"option sell CALL":np.isin(k,["sell2","sell4"])&(di<0),"option sell PUT":np.isin(k,["sell2","sell4"])&(di>0),"condor":k=="condor","fut buy":(k=="fut")&(di>0),"fut sell":(k=="fut")&(di<0)}
for nm,g in G.items():
    sel=np.where(g&base)[0]; P=np.full(len(x),np.nan)
    for i in range(8,len(M),3):
        te=sel[np.isin(mo[sel],M[i:i+3])]
        if not len(te): continue
        tr=sel[t[sel]<t[te].min()-25]; P[te]=0
        for q in range(2): P[te]+=H(max_iter=120,learning_rate=.05,max_leaf_nodes=12,min_samples_leaf=500,l2_regularization=10,max_features=.5,random_state=q).fit(X[tr],x[tr]>0).predict_proba(X[te])[:,1]/2
    ok=~np.isnan(P); print(f"\n{nm}: unseen {ok.sum()} AUC {auc(x[ok]>0,P[ok]):.3f}"); rep("sab (bina chunaav)",ok); OUT[nm]=P
    for q in (.9,.97,.99):
        m=np.zeros(len(x),bool)
        for a in range(8,len(M),3):
            w=ok&np.isin(mo,M[a:a+3]); 
            if w.sum()>50: m|=w&(P>=np.quantile(P[w],q))
        rep(f"top {100-100*q:.0f}%",m)
    for th in (.55,.6,.65,.7,.8):
        m=ok&(P>th)
        if m.sum()>=40: rep(f"P>{th}",m)
pickle.dump(OUT,open('/home/claude/w/P.pkl','wb'))
