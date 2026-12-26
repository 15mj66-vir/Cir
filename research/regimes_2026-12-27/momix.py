import sys;sys.path.insert(0,'/home/claude/cir')
import ride as R,requests,numpy as np
X={}
for y in('^NSEI','^NSEBANK'):
    q=requests.get('https://query1.finance.yahoo.com/v8/finance/chart/'+y,params=dict(period1=0,period2=1798300000,interval='1d'),headers={'User-Agent':'Mozilla/5.0'},timeout=40).json()['chart']['result'][0];u=q['indicators']['quote'][0];Z=np.array([q['timestamp']]+[u[k] for k in('open','high','low','close')],float);Z=Z[:,np.isfinite(Z).all(0)&(Z[1]>0)];X[y]=R.line(*Z,day=1);print(y,len(Z[0]),R.when(X[y],0))
cut=__import__('datetime').datetime(2017,1,1).timestamp();L=[]
for m in(1,2,5,10,21):
    for z in(1.,1.5,2.):
        for ex in R.EX:
            a,b,h=[],[],[]
            for y,x in X.items():
                t=R.play(x,m,z,ex,1,.003,R.change(x,m));e=x['T'][t[:,0].astype(int)]<cut;a+=list(t[e,5]);b+=list(t[~e,5]);h+=list(t[:,1]-t[:,0])
            L.append((R.st(np.array(a)),R.st(np.array(b)),m,z,ex,round(np.mean(h),1)))
for r in sorted(L,key=lambda r:-r[0]['t'])[:14]:print(r[2:],r[0],'|',r[1])
