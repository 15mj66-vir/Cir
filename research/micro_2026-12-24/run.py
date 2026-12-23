import sys,time,json,numpy as np
sys.path[:0]=['../..','.']; import quant as Q,rank,micromath as X,cand as K
z=np.load("panel.npz")
class H: pass
H=H();H.names=list(map(str,z['n']));H.days=list(z['d']);H.X=z['x'];n=len(H.days);t0=time.time()
C,T,U,B,RS=rank.cross(H);kk=U.any(1);H.X=H.X[:,kk];C,U,RS=C[kk],U[kk],RS[kk];XX=H.X;del T
U[:,:260]=False;r=K.mats(C);RM,m=K.residual(r,U);RR=np.zeros(C.shape,np.float32)
for t in range(260,n):
    u=np.where(U[:,t]&np.isfinite(RM[:,t]))[0]
    if len(u)>20:RR[u,t]=np.argsort(np.argsort(RM[u,t]))/(len(u)-1)
calm=np.zeros(n)
for t in range(600,n,10):
    calm[t:t+10]=X.hmm(m[t-400:t+1],25)['calm']
print(len(C),n,time.time()-t0,'calm share',(calm[600:]>.5).mean(),flush=True)
S={};F={};pos={};EX=Q.EXIT['EQ'];tc={}
def trade(j,t):
    if (j,t) in tc:return tc[j,t]
    q=None;f=F.get(j)
    if f:
        i=pos[j].get(t)
        if i is not None and i>=252 and i+1<len(f['c']):
            e=f['o'][i+1]*1.001;st=float(Q.first_stop(f,i,e));top=f['hh250'][i]
            if not(st>=f['o'][i+1] or abs(f['o'][i+1]-f['c'][i])>f['atr'][i] or top>e and (top-e)/(e-st)<1):
                x,px,w,_=Q.walk(1,f['o'],f['h'],f['l'],f['c'],f['atr'],f['e20'],f['ll10'],i+1,e,st,.001,EX['trail'],EX['be'],EX['slow'],EX['hold']);q=((px*.9987-e*1.0013)/(e-st),int(f['ix'][x]))
    tc[j,t]=q;return q
def add(k,j,t,s):S.setdefault(k,{}).setdefault(t,[]).append((float(s),j))
for j in np.where(U.any(1))[0]:
    x=XX[:,j];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<300:continue
    o,h,l,c,v=[x[q,ix].astype(float) for q in range(5)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));f=Q.features(o,h,l,c,v);f['ix']=ix;F[j]=f;pos[j]={int(t):i for i,t in enumerate(ix)};rs=np.nan_to_num(RS[j,ix],nan=.5)
    for k,y in K.signals(f,RR[j,ix]).items():
        for i in np.where(y)[0]:
            if U[j,ix[i]]:add(k,j,int(ix[i]),rs[i])
    for i in np.where(Q.signals(f)['momentum'])[0]:
        if U[j,ix[i]]: add('base_momentum',j,int(ix[i]),rs[i])
        if U[j,ix[i]] and calm[ix[i]]>.5:add('hmm',j,int(ix[i]),rs[i])
D=range(600,n-1);rng=np.random.default_rng(7)
for q in range(5):
    for t in D:
        for j in rng.choice(np.where(U[:,t])[0],3,replace=False):add(f'rand{q}',int(j),t,rng.random())
def book(k):
    held={};out=[]
    for t in D:
        held={j:x for j,x in held.items() if x>t};w=0
        for s,j in sorted(S[k].get(t,[]),reverse=True):
            if w>=3 or len(held)>=10:break
            if j in held:continue
            q=trade(j,t)
            if q is None:continue
            held[j]=q[1];out.append((t,q[0]));w+=1
    return out
P=[('2018-20','2018','2021'),('2021-23','2021','2024'),('2024-26','2024','2027')];res={}
for k in sorted(S):
    b=book(k);R=[a for _,a in b]
    if len(R)<5:print(k,len(R));continue
    d=X.metrics(R);p={a:X.metrics([q for t,q in b if x<=H.days[t]<y] or [0]) for a,x,y in P};res[k]=dict(n=d['n'],win=round(100*d['win']),r=round(d['exp'],3),pf=round(d['pf'],2),t=round(d['t'],2),dd=round(d['dd'],1),**{a:[round(v['exp'],2),round(v['pf'],2),v['n']] for a,v in p.items()});print(k,res[k],flush=True)
json.dump(dict(a=H.days[600],b=H.days[-1],rows=res),open('res.json','w'));print(time.time()-t0)
