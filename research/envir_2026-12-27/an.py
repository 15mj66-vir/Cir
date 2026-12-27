"""Redundancy of the ten parameters (2018-22), then what NIFTY and the average liquid share did after each environment, in 2018-22 and 2023-26."""
import sys,json,pickle,numpy as np
sys.path[:0]=['/home/claude/cir'];import envir as V
Z=pickle.load(open('hist.pkl','rb'));O=Z['out'];D=Z['days'];T=np.array([o[0] for o in O]);A=np.array([[np.nan if o[1][k] is None else o[1][k] for k in V.DIRS] for o in O]);yr=np.array([D[t][:4] for t in T]);old=(yr>='2018')&(yr<'2023');new=yr>='2023'
M=np.nan_to_num(A[old]);rho=np.corrcoef(M.T);w=V.weights(rho);W=dict(zip(V.DIRS,w));print({k:round(100*v,1) for k,v in W.items()});print(np.round(rho,2));print('later',np.round(np.corrcoef(np.nan_to_num(A[new]).T),2))
o_,h,l,c=Z['nf'];ew=np.cumprod(1+Z['ew']);n=len(c)
f={'day':lambda t:c[t+1]/o_[t+1]-1 if t+1<n else np.nan}
for k in(1,5,20):f[f'nf{k}']=lambda t,k=k:c[t+k]/c[t]-1 if t+k<n else np.nan
for k in(5,20):f[f'ew{k}']=lambda t,k=k:ew[t+k]/ew[t]-1 if t+k<n else np.nan
f['abs1']=lambda t:abs(c[t+1]/c[t]-1) if t+1<n else np.nan
Y={k:100*np.array([g(t) for t in T]) for k,g in f.items()}
V.EV=dict(rho={a:{b:round(float(rho[i,j]),2) for j,b in enumerate(V.DIRS) if j!=i} for i,a in enumerate(V.DIRS)},w=W);J=[V.judge({k:(None if (o[1][k] is None and o[2][k] is None) else dict(sc=o[1][k],x=o[2][k])) for k in V.P},W) for o in O]
E=np.array([j['env'] for j in J]);S=np.array([j['s'] for j in J]);CF=np.array([j['conf'] for j in J]);pickle.dump(dict(E=E,S=S,CF=CF,T=T,J=J,A=A,Y=Y),open('env.pkl','wb'))
fm=lambda x:f'{np.nanmean(x):+.2f}/{100*np.nanmean(x>0):.0f}%'
for m,nm in((old,'2018-22'),(new,'2023-26')):
    print('==',nm)
    for e in V.ENV:q=m&(E==e);print(e,q.sum(),{k:fm(y[q]) if k!='abs1' else round(float(np.nanmean(y[q])),2) for k,y in Y.items()})
    print('all',m.sum(),{k:fm(y[m]) for k,y in Y.items()})
    for q,nm2 in((m&(S>.2)&(CF>=60),'s>.2 conf60'),(m&(S<-.2)&(CF>=60),'s<-.2 conf60')):print(nm2,q.sum(),{k:fm(y[q]) for k,y in Y.items()})
    print('IC',{k:{p:round(float(np.corrcoef(np.nan_to_num(A[m][:,i]),np.nan_to_num(Y[k][m]))[0,1]),2) for i,p in enumerate(V.DIRS)}|{'S':round(float(np.corrcoef(S[m],np.nan_to_num(Y[k][m]))[0,1]),2)} for k in('nf1','day','nf5','nf20','ew5','ew20')})
run=np.diff(np.r_[0,np.where(E[1:]!=E[:-1])[0]+1,len(E)]);print('median days an environment lasts',np.median(run),'changes a year',round(250*len(run)/len(E)))
