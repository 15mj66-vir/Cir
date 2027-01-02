# last week, 28 Dec to 1 Jan, NIFTY: the app's own three teams on the real index minutes; option prices rebuilt from the exchange's closing files (estimate)
import sys,json,types,datetime as dt,time,zipfile,csv,io,math;sys.path.insert(0,'/home/claude/cir')
import numpy as np,index50 as X,hunter as H,decide as Z,data as D,council,opt
def bh(d):
    z=zipfile.ZipFile(f'fo/{d:%Y%m%d}.zip');R=[r for r in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r['TckrSymb']=='NIFTY' and r['OptnTp'] in('CE','PE')];return R
j=json.load(open('last_NSEI.json'));M={}
for t,c in zip(j['timestamp'],j['indicators']['quote'][0]['close']):
    z=dt.datetime.fromtimestamp(t,D.IST);i=z.hour*60+z.minute-555
    if 0<=i<375 and c:M.setdefault(z.date(),np.full(375,np.nan))[i]=c
M={d:X.fill(v) for d,v in M.items()};days=[dt.date(2026,12,28),dt.date(2026,12,29),dt.date(2026,12,30),dt.date(2026,12,31),dt.date(2027,1,1)]
def strad(d,e):
    R=[r for r in bh(d) if r['XpryDt']==e.isoformat()];S=float(R[0]['UndrlygPric']);K=round(S/50)*50;q={r['OptnTp']:float(r['ClsPric']) for r in R if float(r['StrkPric'])==K};return S,K,q
INFO={}
for d in days:
    L=sorted({r['XpryDt'] for r in bh(d)});e=dt.date.fromisoformat(next(x for x in L if x>=d.isoformat()));pv=max(x for x in [dt.date(2026,12,24)]+days if x<d);S,K,q=strad(pv,e);T=opt.years(e,dt.datetime(pv.year,pv.month,pv.day,15,29,tzinfo=D.IST));iv=(opt.iv(q['CE'],S,K,T,1) or .1)/2+(opt.iv(q['PE'],S,K,T,-1) or .1)/2;INFO[d]=(e,iv);print(d,'expiry',e,'IV %.1f%%'%(100*iv),'open %.0f high %.0f low %.0f close %.0f'%(M[d][0],M[d].max(),M[d].min(),M[d][-1]))
class St(dict):
    def __init__(s):s.p=[]
    def set(s,k,v):s[k]=v
    def log(s,*a):pass
    def pos(s,b,st):return [dict(p) for p in s.p if p['status']==st and p['book']==b]
    def addpos(s,p,b,st):s.p.append(dict(json.loads(json.dumps(p,default=float)),status=st,book=b,id=len(s.p)+1))
    def put(s,p):s.p[p['id']-1]={**s.p[p['id']-1],**p}
s=St();cl=[None];E=types.SimpleNamespace(s=s,err={},dn=types.SimpleNamespace(on=lambda:False),dh=types.SimpleNamespace(lot=lambda a,b:None),room=None,arena=types.SimpleNamespace(R={}),emergency=lambda:None,halted=lambda:None,note=lambda a,b:None);I=E.i50=X.Index50(E);D.nse_open=lambda n=None:True;real=D.now;D.now=lambda:cl[0] or real()
def mins(a,n):m=n.hour*60+n.minute-555;I.at[a]=m-1;return M[n.date()][:m].copy()
from math import erf
N=lambda x:.5*(1+erf(x/2**.5))
def chain(a,n,age=10):
    e,iv=INFO[n.date()];S=float(M[n.date()][n.hour*60+n.minute-556]);T=max(opt.years(e,n),1e-6);C={};k0=round(S/50)*50
    for K in range(k0-600,k0+650,50):
        d1=(math.log(S/K)+iv*iv*T/2)/(iv*T**.5);c=S*N(d1)-K*N(d1-iv*T**.5)
        for cp,v in((1,c),(-1,c-S+K)):
            v=max(v,.05);h=max(.05,.0025*v);C[float(K),cp]=dict(p=v,bid=max(v-h,.05),ask=v+h,oi=1.,v=1.,iv=0.)
    I.ch[a]=(S,C,e,time.time());return I.ch[a]
I.minutes,I.chain=mins,chain;h=H.Hunter(E);f=Z.Fast(E);h.tell=f.tell=I.tell=lambda a,b:None
for d in days:
    L={}
    for m in range(5,370):
        cl[0]=dt.datetime(d.year,d.month,d.day,9,15,2,tzinfo=D.IST)+dt.timedelta(minutes=m)
        for T in(I,f,h):
            T.one('NIFTY',cl[0]);w=T.look.get('NIFTY')
            if w!=L.get(T.BOOK) and ('छोड़ा' in w or ', पर ' in w or 'हद' in w):print('  ',d,f'{(555+m)//60}:{(555+m)%60:02d}',T.BOOK,w)
            L[T.BOOK]=w
    k=I.k['NIFTY'];print(d,'setups',len(H.setups(k,H.TH['NIFTY'])))
for p in s.p:print(p['book'],p['day'],p['label'],'m',p['m'],'Rs',round(p.get('pnl',0)),p.get('xw'))
