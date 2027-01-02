# the three live NIFTY-SENSEX teams of the app itself, driven together minute by minute over real sessions; writes every trade and every refusal
import sys,json,types,pickle,datetime as dt,time;sys.path.insert(0,'/home/claude/cir')
import numpy as np,index50 as X,hunter as H,decide as Z,data as D,council,bt,logging
a0,a1,tag,block=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3],sys.argv[4]=='1'
Q={ix:bt.load(ix) for ix in X.IDX};FW={ix:np.load('F_'+ix+'.npy') for ix in X.IDX};B={ix:X.bars(Q[ix]['S']) for ix in Q};DI={ix:{str(d):i for i,d in enumerate(Q[ix]['day'])} for ix in Q}
def carry(C):
    i=np.where(np.isfinite(C),np.arange(C.shape[-1]),0);np.maximum.accumulate(i,-1,out=i);return np.take_along_axis(C,i,-1)
class St(dict):
    def __init__(s):s.p=[];s.o=[]
    def set(s,k,v):s[k]=v
    def log(s,k,t):pass
    def pos(s,b,st):return [dict(p) for p in (s.p if st!='OPEN' else [s.p[i] for i in s.o]) if p['status']==st and p['book']==b and (st=='OPEN' or p['day']==cl[0].date().isoformat())]
    def addpos(s,p,b,st):s.p.append(dict(json.loads(json.dumps(p,default=float)),status=st,book=b,id=len(s.p)+1));s.o.append(len(s.p)-1)
    def put(s,p):
        i=p['id']-1;s.p[i]={**s.p[i],**p}
        if s.p[i]['status']!='OPEN' and i in s.o:s.o.remove(i)
s=St();cl=[None];E=types.SimpleNamespace(s=s,err={},dn=types.SimpleNamespace(on=lambda:False),dh=types.SimpleNamespace(lot=lambda a,b:None),room=None,arena=types.SimpleNamespace(R={}),emergency=lambda:None,halted=lambda:None,note=lambda a,b:None)
I=E.i50=X.Index50(E);D.nse_open=lambda n=None:True;D.now=lambda:cl[0];P={}
if not block:council.held=lambda E:[]
def mins(a,n):
    d=DI[a].get(n.date().isoformat())
    if d is None:raise ValueError('no day')
    m=n.hour*60+n.minute-555;I.at[a]=m-1;return Q[a]['S'][d][:m].copy()
def hist(a,day):d=DI[a][day.isoformat()];return tuple(x[d-35:d] for x in B[a])
CC={}
def chain(a,n,age=10):
    if CC.get(a,(0,))[0]==n:return CC[a][1]
    d=DI[a][n.date().isoformat()];m=n.hour*60+n.minute-555;q=Q[a];C={};st=X.IDX[a]['step'];c=P[a];o=q['O'][d,:,:,m];KK=q['K0'][d]+np.arange(64)*st;FF=FW[a][d,m-1];v=np.where(np.isfinite(o),o,c[:,:,m-1]);v=np.where(np.isfinite(v),np.maximum(v,np.stack([FF-KK,KK-FF])),v);h=np.maximum(.05,.0025*v)
    for cp,j in zip(*np.where(v>0)):w=float(v[cp,j]);g=float(h[cp,j]);C[float(q['K0'][d]+j*st),int(1-2*cp)]=dict(p=w,bid=max(w-g,.05),ask=w+g,oi=1.,v=1.,iv=0.)
    k=I.ch[a]=(float(q['S'][d,m-1]),C,n.date()+dt.timedelta(1),time.time());CC[a]=(n,k);return k
I.minutes,I.history,I.chain=mins,hist,chain;I.tell=lambda a,b:None
h=H.Hunter(E);f=Z.Fast(E);h.tell=f.tell=I.tell
days=sorted(d for d in DI['NIFTY'] if DI['NIFTY'][d]>=36)[a0:a1];W=[];t0=time.time()
for n_,x in enumerate(days):
    y,mo,da=map(int,x.split('-'));A=[a for a in Q if x in DI[a] and DI[a][x]>=36];P={a:carry(Q[a]['C'][DI[a][x]].astype(float)) for a in A};L={}
    for m in range(5,370):
        cl[0]=dt.datetime(y,mo,da,9,15,2,tzinfo=D.IST)+dt.timedelta(minutes=m)
        I.S={a:mins(a,cl[0]) for a in A}
        for T in(h,):
            for a in A:
                try:T.one(a,cl[0])
                except Exception as e:E.err[T.BOOK,a]=repr(e)[:200]
                w=T.look.get(a)
                if w and w!=L.get((T.BOOK,a)) and ('छोड़ा' in w or 'पर ' in w or 'हद' in w or 'सौदे हो चुके' in w or 'निकल चुका' in w):W.append((x,m,T.BOOK,a,w))
                L[T.BOOK,a]=w
    if n_%50==49:print(tag,n_+1,round(time.time()-t0),len(s.p),E.err,flush=True)
pickle.dump((s.p,W,days,E.err),open(f'rep3_{tag}.pkl','wb'));p=s.p;print(tag,'done',len(p),{b:(sum(q['book']==b for q in p),round(sum(q.get('pnl',0) for q in p if q['book']==b))) for b in('HUNT','DEC5','IDX50')},E.err)
