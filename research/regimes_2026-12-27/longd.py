import sys;sys.path.insert(0,'/home/claude/cir')
import ride as R,requests,numpy as np,datetime as dt
for y in('^NSEI','^NSEBANK','^BSESN'):
    q=requests.get('https://query1.finance.yahoo.com/v8/finance/chart/'+y,params=dict(period1=0,period2=1798300000,interval='1d'),headers={'User-Agent':'Mozilla/5.0'},timeout=40).json()['chart']['result'][0];u=q['indicators']['quote'][0];X=np.array([q['timestamp']]+[u[k] for k in('open','high','low','close')],float);X=X[:,np.isfinite(X).all(0)&(X[1]>0)]
    x=R.line(*X,day=1);n=len(X[0]);print(y,R.when(x,0),n)
    for m in(1,2,5,10,21):
        f=R.change(x,m);L=[]
        for z in(1.,1.5,2.):
            for ex in R.EX:
                for s in(0,1,-1):t=R.play(x,m,z,ex,s,f=f);a=t[:,0]<n//2;L.append((R.st(t[a,5]),R.st(t[~a,5]),z,ex,s,(t[:,1]-t[:,0]).mean()))
        for r in sorted((r for r in L if r[0]['n']>=20),key=lambda r:-r[0]['t'])[:2]:print(m,r[2:5],'hold',round(r[5],1),r[0],r[1])
