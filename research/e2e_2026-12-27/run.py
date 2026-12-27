"""The app's buying signals on NSE 2018-26 (dead shares too) with every check of dept.chart on the signal day. Same trades, costs and exits as research/room_2026-12-27/run.py (dl.py, panel.py, mkt.py from there). Run beside panel.npz."""
import sys,time,json,pickle,datetime as dt,numpy as np
from multiprocessing import Pool
R='/home/claude/cir';sys.path[:0]=[R]
import room,quant as Q,rank,tactics as K,microsig as MS,dept as G2
z=np.load('panel.npz')
class H:pass
H=H();H.names=list(map(str,z['n']));H.days=list(map(str,z['d']));H.X=z['x'];n=len(H.days);t0=time.time();DD=[dt.date.fromisoformat(d) for d in H.days]
C,T,U,B,RS=rank.cross(H);kk=U.any(1);XX=H.X[:,kk];N=[s for s,k in zip(H.names,kk) if k];C,U,RS=C[kk],U[kk],RS[kk]
SEC=json.load(open(R+'/sector.json'));M=K.market(C,U,RS,[SEC.get(s) for s in N]);RR=MS.residual(C,U);print('ready',len(C),n,H.days[0],H.days[-1],round(time.time()-t0),flush=True)
EX=Q.EXIT['EQ'];S0=next(i for i,d in enumerate(H.days) if d>='2018-01-01')
def one(j):
    x=XX[:,j];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<300 or not U[j].any():return []
    o,h,l,c,v=[x[q,ix].astype(float) for q in range(5)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));f=Q.features(o,h,l,c,v);q=Q.signals(f);mi=MS.signals(f,RR[j,ix]);A=dict(q,resmom=mi['resmom'],impact=mi['impact'],tail=mi['tail'],mstate=q['momentum']&(M['st'][ix]==2));out=[];tc={}
    for k,y in A.items():
        for i in np.where(y)[0]:
            t=int(ix[i])
            if t<S0 or not U[j,t] or i<252 or i+1>=len(c):continue
            if i not in tc:
                e=o[i+1]*1.001;st=float(Q.first_stop(f,i,e));top=f['hh250'][i]
                if st>=o[i+1] or abs(o[i+1]-c[i])>f['atr'][i] or top>e and (top-e)/(e-st)<2:tc[i]=None
                else:
                    b,px,w,mae=Q.walk(1,o,h,l,c,f['atr'],f['e20'],f['ll10'],i+1,e,st,.001,EX['trail'],EX['be'],EX['slow'],EX['hold']);r=(px*.9987-e*1.0013)/(e-st);a=max(0,i-429);G=[f[q][a:i+1] for q in 'ohlcv'];x_=room.facts(*G);S,_=G2.chart(*G,[DD[u] for u in ix[a:i+1]],x_);V=np.zeros(201,np.int8)
                    for no,(w_,_t,s_) in S.items():V[no]=w_ if s_=='ok' else 0
                    rr=x_['sv']['rr']['1']['r'];tc[i]=(float(r),int(ix[min(b,len(ix)-1)]),float(e),float(st),float(np.mean(c[i-19:i+1]*v[i-19:i+1])),[float(x_[q]) for q in('rsi','adx','run','vr','ud','pos','body')]+[float(x_['atr']/x_['px'])],V,room.votes(x_),x_['rg'] and (x_['rg']['st'],x_['rg']['pc'],x_['rg']['ts']),99. if rr is None else rr,G2.Grand.fresh(x_,1)[0])
            if tc[i]:out.append((k,j,t,*tc[i]))
    return out
if __name__=='__main__':
    with Pool(2) as p:L=[r for q in p.imap_unordered(one,range(len(N)),8) for r in q]
    pickle.dump((L,N,H.days),open('sig.pkl','wb'));print('done',len(L),round(time.time()-t0))
