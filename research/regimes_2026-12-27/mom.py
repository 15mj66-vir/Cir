"""Momentum in shares and in the indices on daily prices: come in at the next opening, hold while it lasts. Chosen on the early half, judged on the later one."""
import sys;sys.path.insert(0,'/home/claude/cir')
import ride as R,numpy as np,datetime as dt,pickle
P=np.load('pan.npz',allow_pickle=True);A,I,S,D=P['A'],P['I'],P['s'],P['d'];ts=np.array([dt.datetime.strptime(x,'%Y%m%d').replace(tzinfo=R.IST,hour=15).timestamp() for x in D])
nf=I[3];ma=np.convolve(nf,np.ones(200)/200)[:len(nf)];up=nf>ma;cut=int(np.searchsorted(D,'20220101'));T={}
for i in range(len(S)):
    X=A[:,i].astype(float);ok=np.isfinite(X[3])&(X[3]>0)&(X[0]>0)
    if ok.sum()<330:continue
    ix=np.where(ok)[0];o,h,l,c,v,t=X[:,ok];x=R.line(ts[ix],o,h,l,c,day=1);n=len(c);med=np.full(n,0.)
    w=np.lib.stride_tricks.sliding_window_view(np.nan_to_num(t),60);med[59:]=np.median(w,1);r1=np.r_[0,c[1:]/c[:-1]-1]
    e200=np.convolve(c,np.ones(200)/200)[:n]
    for m in(1,5,21):
        f=R.change(x,m)
        for z in(2.,3.):
            for ex in R.EX:
                for t_ in R.play(x,m,z,ex,1,.003,f):
                    a,b=int(t_[0]),int(t_[1]);s=a-1
                    if s<260 or med[s]<5e7 or c[s]<20 or o[a]/c[s]>1.08:continue
                    ga,gb=ix[a],ix[b]
                    T.setdefault((m,z,ex),[]).append((ga,gb,t_[5],100*(nf[gb]/nf[ga-1]-1),up[ga-1],c[s]>e200[s],r1[s],i,t_[7]))
T={k:np.array(v,float) for k,v in T.items()};pickle.dump(T,open('mom.pkl','wb'))
def st(q):
    if len(q)<100:return None
    r,e=q[:,2],q[:,2]-q[:,3];mo=(q[:,0]//21).astype(int);g=np.array([e[mo==k].mean() for k in np.unique(mo)]);return len(q),round(r.mean(),2),int(round(100*(r>0).mean())),round(r[r>0].sum()/-r[r<=0].sum(),2),round(e.mean(),2),round(g.mean()/g.std(ddof=1)*len(g)**.5,1),round((q[:,1]-q[:,0]).mean(),1)
print('n avg win pf excess t hold')
for k,q in sorted(T.items()):
    for nm,w in(('all',np.ones(len(q),bool)),('mkt up',q[:,4]==1),('both up',(q[:,4]==1)&(q[:,5]==1))):
        a=q[:,0]<cut;print(k,nm,st(q[w&a]),st(q[w&~a]))
