import sys,os,pickle,datetime as dt,numpy as np
sys.path[:0]=['/home/claude/15mj66-vir/cir','.']; import data as D
fs=sorted(os.listdir('raw'));days=[];R=[]
for f in fs:
    o=pickle.load(open('raw/'+f,'rb'))
    if len(o)>=500: days.append(dt.date.fromisoformat(f[:10]));R.append(o)
S=sorted({s for o in R for s in o});ix={s:i for i,s in enumerate(S)};n=len(days);X=np.full((6,len(S),n),np.nan);
for t,o in enumerate(R):
    for s,(i,v) in o.items(): X[:,ix[s],t]=v
cuts=0
for i in range(len(S)):
    k=np.where(~np.isnan(X[3,i]))[0]
    for a,b in zip(k[:-1],k[1:]):
        if b-a<=15:
            f=D.split_factor(X[0,i,b]/X[3,i,a])
            if f!=1: X[:4,i,:b]*=f;X[4,i,:b]/=f;cuts+=1
np.savez('panel.npz',x=X.astype(np.float32),n=np.array(S),d=np.array([d.isoformat() for d in days]));print(X.shape,cuts,days[0],days[-1])
