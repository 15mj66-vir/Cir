import numpy as np,pickle,bt,warnings;warnings.filterwarnings('ignore')
from sklearn.ensemble import HistGradientBoostingRegressor as GB
from sklearn.linear_model import RidgeCV
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
FN=['pday','p5','day','gap','z','ema','eff','atr','ivr','div','oi','strad','exp','tm','dist','used','edge','vs','mom30','inPD','iv_rv']
def feats(q,G,F):
    S=q['S'];n=len(S);h,l,c,A,o=(F[k] for k in'hlcAo');dr=(h.max(1)-l.min(1));adr=np.array([dr[max(d-14,0):d].mean() if d>4 else dr[:5].mean() for d in range(n)]);cl=c[:,-1];X=np.zeros((len(G),len(FN)))
    IV0=q['IV'][:,30];st=float(q['step']);m=360;j=np.round((S-q['K0'][:,None])/st).astype(int).clip(0,63);aa=np.arange(n)[:,None];mm=np.arange(375)[None];C=q['C'];sd=np.nan_to_num(C[aa,0,j,mm]+C[aa,1,j,mm])/S;V=q['V'];vv=np.cumsum(V,1)
    exp=np.array([dt_exp(sd[d]) for d in range(n)])
    for a in range(len(G)):
        d,b,s=int(G[a,1]),int(G[a,2]),G[a,3];i=(b+1)*5-1;x=S[d,i];at=A[d,b];u=adr[d]
        w=np.abs(np.diff(c[d,max(b-12,0):b+1])).sum();w0=IV0[max(d-250,0):d];iv=q['IV'][d,i]
        X[a]=[s*(cl[d-1]-cl[d-2])/u if d>1 else 0,s*(cl[d-1]-cl[d-6])/u if d>6 else 0,s*(x-o[d,0])/u,s*(o[d,0]-cl[d-1])/u if d else 0,s*F['z'][d,b],s*(F['e9'][d,b]-F['e21'][d,b])/at,abs(x-c[d,max(b-12,0)])/max(w,1e-9),at/u,(w0<IV0[d]).mean() if len(w0)>40 else .5,iv/max(q['IV'][d,max(i-30,0)],1)-1,s*(q['OI'][d,1,i]-q['OI'][d,0,i]),sd[d,i]*100,exp[d],b,G[a,4]/at,(h[d,:b+1].max()-l[d,:b+1].min())/u,((h[d,:b+1].max()-x) if s>0 else (x-l[d,:b+1].min()))/at,(vv[d,i]-vv[d,max(i-15,0)])/max(vv[d,i]/(i+1)*15,1),s*(x-S[d,max(i-30,0)])/at,s*np.clip((x-(h[d-1].max()+l[d-1].min())/2)/dr[d-1],-3,3) if d else 0,iv/100*x/16/u]
    return X
def dt_exp(s): v=s[355:366];v=v[v>0];return float(len(v)>0 and np.median(v)<.0025)
if __name__=='__main__':
    D={}
    for ix in('NIFTY','SENSEX'):
        q=bt.load(ix);day,G,TH,F,R,T,P=pickle.load(open(ix+'_r.pkl','rb'));X=feats(q,G,F);D[ix]=(day,G,R,T,X,P);print(ix,X.shape,'expiry days',X[:,12].mean())
    pickle.dump(D,open('learn.pkl','wb'),4)
