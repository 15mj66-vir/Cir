import pickle,json,sys,numpy as np
sys.path[:0]=['/home/claude/15mj66-vir/cir'];import room
L,N,D=pickle.load(open('sig2.pkl','rb'));cut=next(i for i,d in enumerate(D) if d>='2023-01-01');MO=('momentum','mstate','resmom','tail','impact')
A=list({(x[1],x[2]):x for x in L}.values());AG=list(room.AG);V=np.array([[room.votes(x[5])[k] for k in AG] for x in A]);R=np.array([x[4]['trail'][0] for x in A]);T=np.array([x[2] for x in A]);tr=T<cut;end=np.array([x[4]['trail'][1] for x in A]);trn=tr&(end<cut)
def st(r):
    if len(r)<8:return f'n{len(r)}'
    return f'n{len(r):5d} win{100*(r>0).mean():3.0f} avg{r.mean():+.3f} pf{r[r>0].sum()/-r[r<0].sum():.2f}'
for i,k in enumerate(AG):print(k,' | '.join(f'{w:+d}: {st(R[tr&(V[:,i]==w)])} / {st(R[~tr&(V[:,i]==w)])}' for w in(1,0,-1)))
X=np.concatenate([(V==1),(V==0),(V==-1)],1).astype(float);y=np.clip(R,-2,6);m=y[trn].mean();n0=X[trn].sum(0);a=300.
Xc=X[trn];W=np.linalg.solve(Xc.T@Xc+a*np.eye(X.shape[1]),Xc.T@(y[trn]-m));P=m+X@W
print('mean',m.round(3));qs=np.quantile(P[tr],[.2,.4,.6,.8]);b=np.digitize(P,qs)
for q in range(5):print('quintile',q,st(R[tr&(b==q)]),'|',st(R[~tr&(b==q)]))
cnt=V.sum(1)
for lo,hi in((-10,-1),(0,2),(3,4),(5,6),(7,10)):z=(cnt>=lo)&(cnt<=hi);print('plain sum',lo,hi,st(R[tr&z]),'|',st(R[~tr&z]))
for th in(0,.02,.05,.08):
    z=P>th;print('th',th,'YES',st(R[tr&z]),'|',st(R[~tr&z]),'  NO',st(R[tr&~z]),'|',st(R[~tr&~z]))
S={}
for x in L:S.setdefault(x[0],{})[(x[1],x[2])]=1
ix={(x[1],x[2]):i for i,x in enumerate(A)}
for k in S:
    i=np.array([ix[q] for q in S[k]]);t2=~tr[i];z=P[i]>0;print(k.ljust(11),'26-26 YES',st(R[i][t2&z]),' NO',st(R[i][t2&~z]))
yr=np.array([D[t][:4] for t in T])
for Y in sorted(set(yr)):z=yr==Y;print(Y,'YES',st(R[z&(P>0)]),' NO',st(R[z&(P<=0)]))
print({k:[round(float(W[i+j*10]),3) for j in range(3)] for i,k in enumerate(AG)})
pickle.dump((AG,W,m),open('w.pkl','wb'))
