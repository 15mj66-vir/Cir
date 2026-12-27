import sys,types,json,time,datetime as dt;sys.argv=['x'];sys.path.insert(0,'/home/claude/cir')
import numpy as np,index50 as X,greek50 as G,data as D,council,bt
from learn import dt_exp
Q={ix:bt.load(ix) for ix in X.IDX};B={ix:X.bars(Q[ix]['S']) for ix in Q};DI={ix:{str(d):i for i,d in enumerate(Q[ix]['day'])} for ix in Q}
from side import carry
class St(dict):
    def __init__(s):s.p=[]
    def set(s,k,v):s[k]=v
    def log(s,k,t):pass
    def pos(s,b,st):return [dict(p) for p in s.p if p['status']==st]
    def addpos(s,p,b,st):s.p.append(dict(json.loads(json.dumps(p,default=float)),status=st,id=len(s.p)+1))
    def put(s,p):s.p[p['id']-1]={**s.p[p['id']-1],**p}
s=St();cl=[None];E=types.SimpleNamespace(s=s,err={},dn=types.SimpleNamespace(on=lambda:False),dh=types.SimpleNamespace(lot=lambda a,b:None),emergency=lambda:None,halted=lambda:None,note=lambda *a:0);I=X.Index50(E);E.i50=I;g=G.Greeks(E);council.held=lambda E:[];D.nse_open=lambda n=None:True;D.now=lambda:cl[0];P={}
def exd(a,d):q=Q[a];i=DI[a][d.isoformat()];S=q['S'][i];st=float(q['step']);j=np.round((S-q['K0'][i])/st).astype(int).clip(0,63);m=np.arange(375);return dt_exp(np.nan_to_num(q['C'][i,0,j,m]+q['C'][i,1,j,m])/S)==1
EX={}
I.expiry=lambda a,d:d if EX[a] else d+dt.timedelta(1)
I.history=lambda a,day:tuple(x[DI[a][day.isoformat()]-35:DI[a][day.isoformat()]] for x in B[a])
def chain(a,n,age=10):
    d=DI[a][n.date().isoformat()];m=n.hour*60+n.minute-555;q=Q[a];C={};st=X.IDX[a]['step'];x=q['S'][d,m-1];j0=int(round((x-q['K0'][d])/st))
    for cp in(0,1):
        for j in range(64):
            v=P[a][cp,j,m-1]
            if np.isfinite(v) and v>0:h=max(.05,.0025*v);C[float(q['K0'][d]+j*st),1-2*cp]=dict(p=float(v),bid=float(max(v-h,.05)),ask=float(v+h),oi=1.,v=1.,iv=0.)
    return (float(x),C,I.expiry(a,n.date()),time.time())
I.chain=chain
days=sorted(set(DI['NIFTY'])&set(DI['SENSEX']))[-170:]
for x in days:
    y=dt.date.fromisoformat(x);EX={a:exd(a,y) for a in Q};P={a:carry(Q[a]['C'][DI[a][x]].astype(float)) for a in Q}
    for m in range(35,368):
        cl[0]=dt.datetime(y.year,y.month,y.day,9,15,2,tzinfo=D.IST)+dt.timedelta(minutes=m)
        for a in Q:I.S[a]=Q[a]['S'][DI[a][x]][:m];I.at[a]=m-1
        g.tick(cl[0])
from exp import go,NM
r=[z for z in go([i for i,n in enumerate(NM) if not n.startswith('retest')],1.) if z[0]>=days[0]];T=[p for p in s.p if p['algo']=='theta']
print('days',len(days),'err',E.err);print('theta live',len(T),round(sum(p['pnl'] for p in T)),'study',len(r),round(sum(z[2] for z in r)));L={(p['day'],p['sym']):p['pnl'] for p in T};R={(str(z[0]),z[1]):z[2] for z in r};c=set(L)&set(R);print('same days',len(c),'median gap',np.median([abs(L[k]-R[k]) for k in c]),'only live',sorted(set(L)-set(R))[:6],'only study',sorted(set(R)-set(L))[:6])
gk=np.load('greek.npy');J=json.load(open('gk2.json'));from greek import FM,EX as XX
for a in('gamma','vega_buy','vega_sell','theta_side'):T=[p for p in s.p if p['algo']==a];print(a,'live',len(T),round(np.mean([p['pnl'] for p in T])) if T else '', 'study 2025-26',J[a]['b'])
