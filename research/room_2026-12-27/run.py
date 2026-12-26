"""Momentum agents of the app on NSE prices 2018-26 (dead shares too), with the chart report of the signal day beside each trade. 2018-22 chooses, 2023-26 judges."""
import sys,time,json,pickle,numpy as np
from multiprocessing import Pool
R='/home/claude/15mj66-vir/cir';sys.path[:0]=[R]
import room,quant as Q,rank,tactics as K,microsig as MS,chartx as X
z=np.load('panel.npz')
class H:pass
H=H();H.names=list(map(str,z['n']));H.days=list(map(str,z['d']));H.X=z['x'];n=len(H.days);t0=time.time()
C,T,U,B,RS=rank.cross(H);kk=U.any(1);XX=H.X[:,kk];N=[s for s,k in zip(H.names,kk) if k];C,U,RS=C[kk],U[kk],RS[kk]
SEC=json.load(open(R+'/sector.json'));M=K.market(C,U,RS,[SEC.get(s) for s in N]);RR=MS.residual(C,U);print('ready',len(C),n,H.days[0],H.days[-1],round(time.time()-t0),flush=True)
EX=Q.EXIT['EQ'];S0=next(i for i,d in enumerate(H.days) if d>='2018-01-01')
def chart(f,i):
    a=max(0,i-429);h,l,c=f['h'][a:i+1],f['l'][a:i+1],f['c'][a:i+1];g=Q.features(f['o'][a:i+1],h,l,c,np.maximum(f['v'][a:i+1],1));S=X.swings(h,l,g['atr']);L,E,tr=X.structure(S,c);m=np.zeros(len(c),bool);sd=np.array([c[max(0,j-19):j+1].std() for j in range(len(c)-250,len(c))])/c[-250:];j=len(c)-1
    m[-1]=(sd<=sd[-1]).mean()<=.2 and h[-10:].max()-l[-10:].min()<.6*(h[-50:].max()-l[-50:].min());ph=X.phase(g,m,f['v'][a:i+1]);r=g['rsi'][-1];lo,hi=X.levels(S,g['atr'][-1],c[-1]);up=(hi[0]['p']-c[-1])/g['atr'][-1] if hi else 99
    return tr,E[-1]['s'] if E else 0,1 if ph=='mom' else -1 if ph=='dn' else 0,1 if r>55 else -1 if r<45 else 0,ph,round(float(up),2)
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
                    g=lambda px:(px*.9987-e*1.0013)/(e-st);b,px,w,mae=Q.walk(1,o,h,l,c,f['atr'],f['e20'],f['ll10'],i+1,e,st,.001,EX['trail'],EX['be'],EX['slow'],EX['hold']);res=dict(trail=(g(px),int(ix[min(b,len(ix)-1)]),w))
                    for tg in (1.,2.,3.):          # fixed target, stop first when both are touched
                        for b in range(i+1,min(len(c),i+61)):
                            if l[b]<=st:r=(g(min(o[b],st)*.999),int(ix[b]),0);break
                            if h[b]>=e+tg*(e-st):r=(g(max(o[b],e+tg*(e-st))),int(ix[b]),1);break
                        else:b=min(len(c)-1,i+60);r=(g(c[b]*.999),int(ix[b]),3)
                        res[f't{tg:g}']=r
                    tc[i]=(res,room.facts(*(f[q][max(0,i-429):i+1] for q in 'ohlcv')),e,st,float(f['atr'][i]/c[i]),float(f['mom'][i]))
            if tc[i]:out.append((k,j,t,float(np.nan_to_num(RS[j,t],nan=.5)),*tc[i]))
    return out
if __name__=='__main__':
    with Pool(2) as p:L=[r for q in p.imap_unordered(one,range(len(N)),8) for r in q]
    pickle.dump((L,N,H.days),open('sig2.pkl','wb'));print('done',len(L),round(time.time()-t0))
