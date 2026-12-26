import pickle,glob,os,numpy as np,pandas as pd,sys
W='/home/claude/w/';sys.path.insert(0,'/home/claude/cir')
import data as D
ds=sorted(os.path.basename(p) for p in glob.glob(W+'day/*') if not p.endswith('.t'));T=len(ds)
R=[];FU=[]
for t,d in enumerate(ds):
    z=pickle.load(open(W+'day/'+d,'rb'));c=z['C'];c=c.assign(d=t);R.append(c);f=z['F'];f=f.assign(d=t);FU.append(f)
R=pd.concat(R);FU=pd.concat(FU)
# one name for a company through its renames: same ISIN, new symbol starts within 12 days after the old one ended
g=R.groupby('s').d.agg(['min','max']);isl=R.sort_values('d').groupby('s').isin.last();isf=R.sort_values('d').groupby('s').isin.first();to={}
byl={}
for s in g.index:byl.setdefault(isl[s],[]).append(s)
for s in g.index:
    if g['min'][s]>5:
        for o in byl.get(isf[s],[]):
            if o!=s and 0<g['min'][s]-g['max'][o]<=12:to[o]=s
def rt(s):
    n=0
    while s in to and n<6:s=to[s];n+=1
    return s
m={s:rt(s) for s in g.index};R['s']=R.s.map(m);FU['s']=FU.s.map(lambda s:rt(s));print('renames',len(to),list(to.items())[:12])
R=R.drop_duplicates(['s','d']);k=sorted(R.s.unique());ix={s:i for i,s in enumerate(k)};N=len(k)
A=np.full((7,N,T),np.nan)
i=R.s.map(ix).values;A[:,i,R.d.values]=R[['o','h','l','c','v','t','pc']].to_numpy(float).T
cuts=[]
for i in range(N):
    q=np.where(~np.isnan(A[3,i]))[0]
    for a,b in zip(q[:-1],q[1:]):
        r=A[0,i,b]/A[3,i,a]
        if r<.79 and b-a<=15:
            f=D.split_factor(r);w=A[5,i,q[(q<b)&(q>b-60)]];tr=A[5,i,b]/np.median(w)
            if f==1:f=r;kind='other'
            else:kind='crash' if f>.6 and tr>4 else 'ok'
            A[:4,i,:b]*=f;A[4,i,:b]/=f;cuts.append((k[i],ds[b],round(r,3),kind,round(tr,1)))
print(N,T,len(cuts));fo=set(FU.s);fc=[x for x in cuts if x[3]!='ok' and x[0] in fo];print(len(fc),[(a,b,float(c),e,float(f)) for a,b,c,e,f in fc])
FU=FU.drop_duplicates(['s','d','e']);near=FU[FU.dte>=3].sort_values('dte').groupby(['s','d']).first().reset_index()
F=np.full((7,N,T),np.nan)
q=near[near.s.isin(ix)];F[:,q.s.map(ix).values,q.d.values]=q[['o','h','l','c','oi','lot','dte']].to_numpy(float).T
IX=np.full((2,5,T),np.nan)
for a,s in enumerate(['NIFTY','BANKNIFTY']):
    q=near[near.s==s];IX[a][:,q.d.values]=q[['o','h','l','c','dte']].to_numpy(float).T
A[1]=np.fmax(A[1],np.fmax(A[0],A[3]));A[2]=np.fmin(A[2],np.fmin(A[0],A[3]))
np.savez(W+'pan.npz',A=A,F=F,IX=IX,s=np.array(k),d=np.array(ds));pickle.dump((to,cuts),open(W+'cuts.pkl','wb'))
print('fno names per day',[(ds[t],int((~np.isnan(F[3,:,t])).sum())) for t in range(0,T,250)])
