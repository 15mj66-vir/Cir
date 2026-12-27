import pickle,sys,glob,numpy as np,os
sys.path.insert(0,'../..');import algor as AR
W='/home/claude/w/';IX=["NIFTY","BANKNIFTY","FINNIFTY","MIDCPNIFTY","SENSEX"]
T={s:pickle.load(open(W+f't_{s}.pkl','rb')) for s in [os.path.basename(f)[2:-4] for f in glob.glob(W+'t_*.pkl')]}
def st(v):
    r=np.array([x[4] for x in v]);n=len(r)
    if n<3:return dict(n=n)
    # weeks, not trades, are independent: names move together
    wk={};[wk.setdefault(x[2][:7],[]).append(x[4]) for x in v];w=np.array([np.mean(a) for a in wk.values()]);l=-r[r<0].sum()
    return dict(n=n,win=round(100*(r>0).mean()),avg=round(r.mean(),3),rs=round(np.mean([x[5] for x in v])),pf=round(r[r>0].sum()/l,2) if l>0 else 99.,t=round(w.mean()/max(w.std(ddof=1),1e-9)*len(w)**.5,1),w=round(r[r>0].mean()/max(-r[r<=0].mean(),1e-9),1) if (r>0).any() and (r<=0).any() else 0)
CUT="2023-01-01"
if __name__=='__main__':
    for tag,N in(("NIFTY",["NIFTY"]),("IX",IX),("ST",[s for s in T if s not in IX])):
        X=[x for s in N for x in T[s]];R=[]
        for no in AR.A:
            v=[x for x in X if x[0]==no]
            if v:R.append((no,st([x for x in v if x[2]<CUT]),st([x for x in v if x[2]>=CUT]),st(v)))
        R.sort(key=lambda r:-r[3].get('t',-9));print(tag,len(R))
        for no,a,b,c in R[:16]+R[-3:]:print(no,AR.A[no]['n'][:34],'|',a,'|',b,'|t',c.get('t'))
