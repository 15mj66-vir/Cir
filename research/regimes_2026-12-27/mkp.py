import zipfile,io,os,glob,numpy as np,pandas as pd,sys
sys.path.insert(0,'/home/claude/cir');import data as D,multiprocessing as mp
def one(d):
    try:
        z=zipfile.ZipFile('cm/'+d);c=pd.read_csv(io.BytesIO(z.read(z.namelist()[0])),low_memory=False);c.columns=[x.strip() for x in c.columns]
    except Exception as e:return d,None
    if 'TckrSymb' in c: c=c[c.SctySrs.astype(str).str.strip().isin(['EQ','BE'])][['TckrSymb','ISIN','OpnPric','HghPric','LwPric','ClsPric','TtlTradgVol','TtlTrfVal']].copy()
    else: c=c[c.SERIES.astype(str).str.strip().isin(['EQ','BE'])][['SYMBOL','ISIN','OPEN','HIGH','LOW','CLOSE','TOTTRDQTY','TOTTRDVAL']].copy()
    c.columns=['s','isin','o','h','l','c','v','t'];c['s']=c.s.astype(str).str.strip();return d,c[(c.t>1e6)&(c.c>0)].drop_duplicates('s')
ds=sorted(x for x in os.listdir('cm') if not x.endswith('.t'))
with mp.Pool(2) as P: Z=[(d,c) for d,c in P.map(one,ds,40) if c is not None and len(c)>500]
ds=[d for d,_ in Z];T=len(ds);R=pd.concat([c.assign(d=t) for t,(d,c) in enumerate(Z)])
g=R.groupby('s').d.agg(['min','max']);q=R.sort_values('d').groupby('s').isin;isl,isf=q.last(),q.first();by={};to={}
for s in g.index:by.setdefault(isl[s],[]).append(s)
for s in g.index:
    if g['min'][s]>5:
        for o in by.get(isf[s],[]):
            if o!=s and 0<g['min'][s]-g['max'][o]<=12:to[o]=s
def rt(s):
    n=0
    while s in to and n<6:s=to[s];n+=1
    return s
R['s']=R.s.map({s:rt(s) for s in g.index});R=R.drop_duplicates(['s','d']);k=sorted(R.s.unique());ix={s:i for i,s in enumerate(k)};N=len(k)
A=np.full((6,N,T),np.nan,np.float64);A[:,R.s.map(ix).values,R.d.values]=R[['o','h','l','c','v','t']].to_numpy(float).T;cuts=0
for i in range(N):
    q=np.where(~np.isnan(A[3,i]))[0]
    for a,b in zip(q[:-1],q[1:]):
        r=A[0,i,b]/A[3,i,a]
        if r<.79 and b-a<=15:
            f=D.split_factor(r);w=A[5,i,q[(q<b)&(q>b-60)]];tr=A[5,i,b]/np.median(w)
            if f==1:f=r
            elif f>.6 and tr>4:continue        # a real crash stays a loss
            A[:4,i,:b]*=f;A[4,i,:b]/=f;cuts+=1
A[1]=np.fmax(A[1],np.fmax(A[0],A[3]));A[2]=np.fmin(A[2],np.fmin(A[0],A[3]))
I=np.full((5,T),np.nan)
for t,d in enumerate(ds):
    try:x=pd.read_csv('ix/'+d)
    except Exception:continue
    x.columns=[y.strip() for y in x.columns];n=x['Index Name'].str.strip().str.upper()
    a=x[n.isin(['NIFTY 50','CNX NIFTY'])];b=x[n=='INDIA VIX']
    if len(a):I[:4,t]=pd.to_numeric(a.iloc[0][['Open Index Value','High Index Value','Low Index Value','Closing Index Value']],errors='coerce')
    if len(b):I[4,t]=float(b.iloc[0]['Closing Index Value'])
np.savez('pan.npz',A=A.astype(np.float32),I=I,s=np.array(k),d=np.array(ds));print(N,T,'renames',len(to),'cuts',cuts,'idx missing',np.isnan(I).sum(1))
