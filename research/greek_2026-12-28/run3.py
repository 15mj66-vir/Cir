# One run, rupees, whole lots, one position per index at a time, two a day per index: COMPRESSION and MOMENTUM setups. Same exit, size and costs as the live engine (last.py).
import last,numpy as np,bt,pickle
from last import *
C_=[i for i,n in enumerate(bt.NAMES) if n.startswith('comp') and n.endswith('_t')];M_=[i for i,n in enumerate(bt.NAMES) if n.startswith('mom')];O_=[i for i in T_ if i not in C_+M_]
def st(o):
    z=[x for x in o if x[3] is not None];dd={}
    for x in z:dd[x[0]]=dd.get(x[0],0)+x[4]
    e=np.cumsum([dd[d] for d in sorted(dd)]);y=np.array([x[4] for x in z])
    if len(y)<5:return 'few'
    pk=np.maximum.accumulate(np.r_[0,e]);f=(pk[1:]-e).max();v=np.array(list(dd.values()));r='n%4d win%3.0f%% avg%+6.0f tot%+9.0f fall%8.0f worst%7.0f t%5.2f'%(len(y),100*(y>0).mean(),y.mean(),e[-1],f,y.min(),v.mean()/v.std()*len(v)**.5);return r
def two(o,t):
    print(t);print('   all  ',st(o));print('   -2024',st([x for x in o if x[0]<'2025']));print('   2025-',st([x for x in o if x[0]>='2025']))
B=dict(risk=3000,callrisk=1)
def g(S,**k):last.T_=S;return go(1.25,**B,**k)
if __name__=='__main__':
    bare=dict(ip=-99,sd=99,ds=0,gap=99,pd=99)
    two(g(C_,**bare),'compression, every breakout');two(g(M_,**bare),'momentum, every one');two(g(C_+M_,**bare),'both, every one')
    two(g(C_),'compression, live rule');two(g(M_,ds=0.),'momentum, live rule without the wide stop');two(g(C_+M_,ds=0.),'both, live rule, any stop')
    two(g(O_),'other setups, live rule');two(g(C_+M_+O_),'live engine now')
    # momentum with the engine's room for the stop: distance set to 2.5 usual candles
    sv={ix:D[ix] for ix in D};
    for w in(2.,2.5,3.):
        for ix in D:
            day,G,R,T,X,P=sv[ix];G=G.copy();X=X.copy();k=np.isin(G[:,0],M_);G[k,4]=w*G[k,5];X[k,I['dist']]=w+.01;D[ix]=(day,G,R,T,X,P)
        two(g(M_),f'momentum, live rule, stop {w} candles')
        if w==2.5:
            a=g(C_+M_);two(a,'COMPRESSION + MOMENTUM, stop 2.5');two(g(C_+M_+O_),'all with that momentum')
            for ix in D:two([x for x in a if x[1]==ix],'   '+ix)
            two([x for x in a if x[2]>0],'   up');two([x for x in a if x[2]<0],'   down')
