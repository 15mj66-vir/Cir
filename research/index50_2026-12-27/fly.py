# hedged selling inside the day: iron fly, sold straddle at the money with bought wings; real premiums, costs, result per rupee of largest loss
import numpy as np,bt,pickle,warnings;warnings.filterwarnings('ignore')
def carry(X):
    i=np.where(np.isfinite(X),np.arange(X.shape[-1]),0);np.maximum.accumulate(i,-1,out=i);return np.take_along_axis(X,i,-1)
res={}
for ix in('NIFTY','SENSEX'):
    q=bt.load(ix);S=q['S'];st=float(q['step']);n=len(S);day=q['day'];K0=q['K0'];C=q['C'];rows=[]
    for t0 in(5,15,30,60,105,165,225):
        for w in(3,4,6,8):
            Y=[]
            for d in range(n):
                j=int(round((S[d,t0]-K0[d])/st))
                if j-w<0 or j+w>63:continue
                L=carry(np.stack([C[d,0,j],C[d,1,j],C[d,0,j+w],C[d,1,j-w]]).astype(float))[:,t0+1:361]
                if not np.isfinite(L[:,0]).all():continue
                v=L[0]+L[1]-L[2]-L[3];cr=v[0];risk=w*st-cr
                if risk<st*.3:continue
                cost=lambda e:.00175*(L[:,0]+L[:,e]).sum()+sum(np.maximum(.05,.0025*L[:,0]))+sum(np.maximum(.05,.0025*L[:,e]))
                g=cr-v;out={}
                for nm,hit in(('end',np.zeros(len(g),bool)),('half',g<=-.5*risk),('quarter',g<=-.25*risk),('move',np.abs(S[d,t0+1:361]-(K0[d]+j*st))>=.8*cr)):
                    e=int(hit.argmax()) if hit.any() else len(g)-1;e2=min(e+1,len(g)-1);out[nm]=(g[e2]-cost(e2))/(risk+cost(e2))-.0095*4
                Y.append((d,cr/risk,out['end'],out['half'],out['quarter'],out['move']))
            Y=np.array(Y);res[ix,t0,w]=Y;late=day[Y[:,0].astype(int)]>='2025-01-01'
            for k,nm in((2,'end'),(3,'half'),(4,'quarter'),(5,'move')):
                a,b=Y[~late,k],Y[late,k];rows.append((a.mean()/a.std()*len(a)**.5,t0,w,nm,np.median(Y[:,1]),len(a),a.mean(),(a>0).mean(),len(b),b.mean(),(b>0).mean(),b.mean()/b.std()*len(b)**.5))
    rows.sort(reverse=True);print(ix,'positive before/after 2025',sum(r[6]>0 for r in rows),sum(r[9]>0 for r in rows),'of',len(rows))
    for r in rows[:14]:print('t%5.2f at +%3d wings%d %-8s gain/loss %.1f | n%4d %+.3f w%.2f | n%4d %+.3f w%.2f t%5.2f'%r)
pickle.dump(res,open('fly.pkl','wb'))
