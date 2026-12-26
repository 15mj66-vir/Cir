# the live engine itself (tick, buy, manage) driven minute by minute over real sessions with real premiums, against the study's trades
import sys,json,types,pickle,datetime as dt,time;sys.path.insert(0,'/home/claude/cir')
import numpy as np,index50 as X,data as D,council,bt
N=int(sys.argv[1]);Q={ix:bt.load(ix) for ix in X.IDX};B={ix:X.bars(Q[ix]['S']) for ix in Q};DI={ix:{str(d):i for i,d in enumerate(Q[ix]['day'])} for ix in Q}
def carry(C):
    i=np.where(np.isfinite(C),np.arange(C.shape[-1]),0);np.maximum.accumulate(i,-1,out=i);return np.take_along_axis(C,i,-1)
class St(dict):
    def __init__(s):s.p=[];s.w=[]
    def set(s,k,v):s[k]=v
    def log(s,k,t):s.w.append(t)
    def pos(s,b,st):return [dict(p) for p in s.p if p['status']==st]
    def addpos(s,p,b,st):s.p.append(dict(json.loads(json.dumps(p,default=float)),status=st,id=len(s.p)+1))
    def put(s,p):s.p[p['id']-1]={**s.p[p['id']-1],**p}
s=St();E=types.SimpleNamespace(s=s,err={},dn=types.SimpleNamespace(on=lambda:False),dh=types.SimpleNamespace(lot=lambda a,b:None),room=None,emergency=lambda:None,halted=lambda:None);I=X.Index50(E);cl=[None];council.held=lambda E:[];D.nse_open=lambda n=None:True;D.now=lambda:cl[0];P={}
def mins(a,n):
    d=DI[a].get(n.date().isoformat())
    if d is None:raise ValueError('no day')
    m=n.hour*60+n.minute-555;I.at[a]=m-1;return Q[a]['S'][d][:m].copy()
def hist(a,day):d=DI[a][day.isoformat()];return tuple(x[d-35:d] for x in B[a])
def chain(a,n,age=10):
    d=DI[a][n.date().isoformat()];m=n.hour*60+n.minute-555;q=Q[a];C={};st=X.IDX[a]['step'];c=P[a]
    for cp in(0,1):
        for j in range(64):
            v=q['O'][d,cp,j,m] if np.isfinite(q['O'][d,cp,j,m]) else c[cp,j,m-1]
            if np.isfinite(v) and v>0:h=max(.05,.0025*v);C[float(q['K0'][d]+j*st),1-2*cp]=dict(p=float(v),bid=float(max(v-h,.05)),ask=float(v+h),oi=1.,v=1.,iv=0.)
    I.ch[a]=(float(q['S'][d,m-1]),C,n.date()+dt.timedelta(1),time.time());return I.ch[a]
I.minutes,I.history,I.chain=mins,hist,chain
days=sorted(set(DI['NIFTY'])&set(DI['SENSEX']))[-N:]
for x in days:
    y,mo,da=map(int,x.split('-'));P={a:carry(Q[a]['C'][DI[a][x]].astype(float)) for a in Q}
    for m in range(5,370):cl[0]=dt.datetime(y,mo,da,9,15,2,tzinfo=D.IST)+dt.timedelta(minutes=m);I.tick(cl[0])
z=[t for t in pickle.load(open('final_tr.pkl','rb')) if t[0]>=days[0]];g=lambda ix,L:sorted(L)
A={(p['day'],p['sym'],p['side'],round((p['m'] and 0))):p for p in s.p}
print('days',len(days),days[0],days[-1],'engine trades',len(s.p),'study',len(z),'errors',E.err,'open',len(I.P()))
print('engine Rs',round(sum(p['pnl'] for p in s.p)),'study Rs',round(sum(t[4] for t in z)),'worst',round(min(p['pnl'] for p in s.p)))
ea={};sa={}
for p in s.p:ea.setdefault((p['day'],p['sym'],p['side']),[]).append((p['setup'],p['lots'],round(p['pnl']),p['xw']))
for t in z:sa.setdefault((str(t[0]),t[1],t[2]),[]).append((bt.NAMES[t[3]],t[6],round(t[4])))
only=[(k,ea.get(k),sa.get(k)) for k in sorted(set(ea)|set(sa)) if len(ea.get(k,[]))!=len(sa.get(k,[]))];print('different days',len(only),'of',len(set(ea)|set(sa)));[print(' ',o) for o in only[:12]]
same=[(sum(a[2] for a in ea[k]),sum(b[2] for b in sa[k])) for k in ea if k in sa and len(ea[k])==len(sa[k])];print('same days',len(same),'median gap Rs',np.median([abs(a-b) for a,b in same]),'max',max(abs(a-b) for a,b in same))
pickle.dump(s.p,open('replay.pkl','wb'))
