# dress rehearsal: the real engine object, real store, all three index option teams, real recorded days, minute by minute
import sys,os,shutil,datetime as dt,time,types;sys.path[:0]=['/home/claude/15mj66-vir/cir','/home/claude/n50'];os.chdir('/home/claude/n50')
import numpy as np;from brk import prep,go as g5,LOT;import owner
shutil.rmtree('/tmp/reh',ignore_errors=True);os.makedirs('/tmp/reh')
import engine,data as D,index50 as X
Q={ix:prep(ix,5) for ix in LOT};q=None;P15={}
for ix in LOT:P15[ix]=owner.extra(prep(ix,15),q);q=P15[ix]['q']
W5={ix:g5(Q[ix],7,1,1,6,0,4,2000.) for ix in LOT};W15={ix:owner.go(P15[ix],7,1,4,1,2,3) for ix in LOT}
E=engine.Engine('/tmp/reh',live=False);E.room=None;E.every=lambda *a:False;E.halted=lambda:None;E.emergency=lambda:None;E.note=lambda *a:None;now=[None];D.now=lambda:now[0];D.nse_open=lambda n=None:True;rt=time.time
raw={ix:np.load(ix+'.npz',mmap_mode='r') for ix in LOT}
days=sorted(set(Q[ix]['day'][int(r[0])] for ix in LOT for r in W15[ix]))[-14:];E.store=E.s
for day in days:
    ds=dt.date.fromisoformat(str(day));I=E.i50;ids={ix:int(np.where(Q[ix]['day']==day)[0][0]) if (Q[ix]['day']==day).any() else None for ix in LOT}
    I.history=lambda s,d:X.bars(Q[s]['S'][ids[s]-25:ids[s]])
    def minutes(s,n):
        if ids[s] is None:return None
        m=n.hour*60+n.minute-555;I.at[s]=m-1;return Q[s]['S'][ids[s]][:m].copy() if m>0 else None
    def chain(s,n,age=10):
        if ids[s] is None:return None
        m=min(n.hour*60+n.minute-555,374);d=ids[s];u=float(Q[s]['S'][d][m-1]);C={};st=Q[s]['step'];pr=Q[s]
        for j in range(64):
            for c in(0,1):
                p=pr['O'][d,c,j,m];p=pr['C'][d,c,j,m-1] if not np.isfinite(p) else p;K=pr['K0'][d]+j*st;v=(u-K)*(1 if c==0 else -1)
                if np.isfinite(p):p=max(float(p),v);C[(float(K),1 if c==0 else -1)]=dict(p=p,bid=round(p-max(.05,.0025*p),2),ask=round(p+max(.05,.0025*p),2),v=1,oi=1,iv=12,ch=0)
        k=(u,C,ds+dt.timedelta(1),rt());I.ch[s]=k;return k
    I.minutes=minutes;I.chain=chain
    for m in range(1,376):
        now[0]=dt.datetime.combine(ds,dt.time(9,15),D.IST)+dt.timedelta(minutes=m)
        for T in(E.i50,E.dec,E.dec5):T.tick(now[0])
for nm,T,W,PP in(('15m',E.dec,W15,P15),('5m',E.dec5,W5,Q)):
    C=T.P('CLOSED');s=[(str(PP[ix]['day'][int(r[0])]),ix,int(r[1]),round(r[2])) for ix in LOT for r in W[ix] if PP[ix]['day'][int(r[0])] in days];print(nm,'live code',len(C),round(sum(p['pnl'] for p in C)),'study',len(s),sum(x[3] for x in s),'open left',len(T.P()));a={}
    for p in C:a.setdefault((p['day'],p['sym'],p['side']),[]).append(round(p['pnl']))
    b={}
    for x in s:b.setdefault(x[:3],[]).append(x[3])
    for k in sorted(set(a)|set(b)):print('  ',k,a.get(k),b.get(k))
print('i50',len(E.i50.P('CLOSED')),round(sum(p['pnl'] for p in E.i50.P('CLOSED'))),E.err)
