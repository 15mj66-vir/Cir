"""The month-long momentum in shares as an account: 10 lakh, 5,000 rupees at risk each, costs in. Same signals as mom.py."""
import sys;sys.path.insert(0,'/home/claude/cir')
import ride as R,numpy as np,datetime as dt,warnings;warnings.filterwarnings('ignore')
P=np.load('pan.npz',allow_pickle=True);A,I,S,D=P['A'],P['I'],P['s'],P['d'];ts=np.array([dt.datetime.strptime(x,'%Y%m%d').replace(tzinfo=R.IST,hour=15).timestamp() for x in D]);nf=I[3];up=nf>np.convolve(nf,np.ones(200)/200)[:len(nf)];G=[]
for i in range(len(S)):
    X=A[:,i].astype(float);ok=np.isfinite(X[3])&(X[3]>0)&(X[0]>0)
    if ok.sum()<330:continue
    ix=np.where(ok)[0];o,h,l,c,v,t=X[:,ok];n=len(c);x=R.line(ts[ix],o,h,l,c,day=1);f=R.change(x,21);q=np.nan_to_num(f[0]/f[1]);med=np.zeros(n);med[59:]=np.median(np.lib.stride_tricks.sliding_window_view(np.nan_to_num(t),60),1);e200=np.convolve(c,np.ones(200)/200)[:n]
    for s in np.where((q>3)&(np.r_[0,q[:-1]]<=3)&(med>=5e7)&(c>=20)&(c>e200))[0]:
        if s<260 or s+1>=n or not up[ix[s]] or o[s+1]/c[s]>1.08:continue
        G.append((ix[s+1],i,s+1,o[s+1],f[1][s],q[s],ix,c,o,l))
G.sort(key=lambda g:(g[0],-g[5]));print(len(G),'signals')
def run(new,mx,key=None,cap=.10,risk=5000.):
    cash=1e6;pos={};eq=[];tr=[];by={}
    for g in G:by.setdefault(g[0],[]).append(g)
    for d in range(300,len(D)):
        for i in list(pos):
            p=pos[i];k=np.searchsorted(p['ix'],d)
            if k>=len(p['ix']):
                if d-p['ix'][-1]>25:cash+=p['q']*p['c'][-1]*.95;tr.append((d,p['q']*(p['c'][-1]*.95-p['e'])));del pos[i]
                continue
            if p['ix'][k]!=d:continue
            if p['out']:
                y=p['o'][k]*.9985;cash+=p['q']*y;tr.append((d,p['q']*(y-p['e']),d-p['d'],y/p['e']-1));del pos[i];continue
            if p['l'][k]<=p['st'] and d>p['d']:
                y=min(p['o'][k],p['st'])*.9985;cash+=p['q']*y;tr.append((d,p['q']*(y-p['e']),d-p['d'],y/p['e']-1));del pos[i];continue
            v=p['c'][k]/p['e']-1;p['top']=max(p['top'],v);p['out']=p['top']-v>max(1.5*p['w'],.5*p['top']);p['px']=p['c'][k]
        E=cash+sum(p['q']*p['px'] for p in pos.values());n=0
        for g in by.get(d,[]):
            if n>=new or len(pos)>=mx or g[1] in pos:continue
            e=g[3]*1.0015;q=min(risk*E/1e6/(1.5*g[4]*e),cap*E/e,cash/e)
            if q*e<5000:continue
            cash-=q*e;pos[g[1]]=dict(q=q,e=e,w=g[4],top=0.,ix=g[6],c=g[7],o=g[8],l=g[9],st=e*(1-1.5*g[4]),d=d,px=e,out=False);n+=1
        eq.append(cash+sum(p['q']*p['px'] for p in pos.values()))
    eq=np.array(eq);k=int(np.searchsorted(D,'20220101'))-300;out=[]
    for a,b in((0,k),(k,len(eq)-1)):
        z=eq[a:b+1];yr=(b-a)/248;out.append((round(100*((z[-1]/z[0])**(1/yr)-1),1),round(100*(1-z/np.maximum.accumulate(z)).max(),1)));j=nf[300+a:300+b+1];out.append(('nf',round(100*((j[-1]/j[0])**(1/yr)-1),1)))
    T=[t for t in tr if len(t)>2];Y={};ys=[x[:4] for x in D[300:]]
    for y in sorted(set(ys)):w=[n for n,q in enumerate(ys) if q==y];b=eq[w[0]-1] if w[0] else 1e6;Y[y]=round(100*(eq[w[-1]]/b-1),1)
    print(new,mx,cap,out,'trades',len(T),'win',round(100*np.mean([t[1]>0 for t in T])),'hold',round(np.mean([t[2] for t in T])),Y)
for new,mx in((2,20),(2,30),(2,40),(3,40)):run(new,mx)
