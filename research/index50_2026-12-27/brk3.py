import brkb as brk;from brkb import *
import brk2;PP=[prep(ix,5) for ix in LOT];brk2.PP=PP;full=brk2.full
def mask(P,ip=1.,sd=1.,gap=.3,pd=.6,lo=None):
    c=P['c'];n,B=c.shape;i=np.arange(B)*5+4;at=np.round(c/P['step'])*P['step'];j=np.round((at-P['K0'][:,None])/P['step']).astype(int);ok=(j>=0)&(j<64);j=j.clip(0,63);aa=np.arange(n)[:,None]
    sr=(P['C'][aa,0,j,i[None]]+P['C'][aa,1,j,i[None]])/c*100;ot=(c-((P['PH']+P['PL'])/2)[:,None])/np.maximum(P['PH']-P['PL'],1e-9)[:,None];q=((P['o'][:,0]-P['PC'])/P['adr']<gap)&((P['PC']-P['PC2'])/P['adr']<pd)
    U=ok&(sr<sd)&(ot>ip)&q[:,None];D=ok&(sr<sd)&(-ot>ip)
    if lo is not None:U&=ot<=lo;D&=-ot<=lo
    return U,D
def g2(P,sig=None,flt=None,**k):
    X=dict(P);u,d=sig if sig else (P['cu'][7]&P['dec'][1],P['cd'][7]&P['dec'][1])
    if flt is not None:a,b=mask(P,**flt);u=u&a;d=d&b
    X['cu']=np.repeat(u[None],8,0);X['cd']=np.repeat(d[None],8,0);return go(X,ctx=0,dec=0,**k)
print('--- stop floor: his decision candle');[full(f'floor {f}A',[g2(P,flt={},ex=6,stop=s) for P in PP]) for f,s in((.6,0),(1.,2),(1.5,3),(2.,4),('2.5 fixed',1))]
print('--- random candle of the right colour, same number of tries')
rg=np.random.default_rng(3)
for s,f in((0,.6),(3,1.5),(4,2.)):
    V=[]
    for _ in range(60):
        L=[]
        for P in PP:
            a,b=mask(P);rate=((P['cu'][7]&P['dec'][1]&a)|(P['cd'][7]&P['dec'][1]&b)).sum()/max(((a&(P['c']>P['o']))|(b&(P['c']<P['o']))).sum(),1);u=rg.random(P['c'].shape)<rate;L.append(g2(P,(u&a&(P['c']>P['o']),u&b&(P['c']<P['o'])),ex=6,stop=s))
        y=np.concatenate(L)[:,2];V.append((y.sum(),len(y),y.mean()))
    V=np.array(V);h=np.concatenate([g2(P,flt={},ex=6,stop=s) for P in PP])[:,2];print('floor',f,'random total median %d  n %d avg %d | his %d n %d avg %d | random beats his total in %.0f%% , avg in %.0f%%'%(*np.median(V,0),h.sum(),len(h),h.mean(),100*(V[:,0]>h.sum()).mean(),100*(V[:,2]>h.mean()).mean()))
print('--- where the money is: distance from the middle of yesterday');[full(f'{a} to {b} ranges',[g2(P,flt=dict(ip=a,lo=b),ex=6,stop=2) for P in PP]) for a,b in((-9,0),(0,.25),(.25,.5),(.5,.75),(.75,1.),(1.,1.5),(1.5,99))]
print('--- premium');[full(f'premium below {x}',[g2(P,flt=dict(sd=x),ex=6,stop=2) for P in PP]) for x in(.6,.8,1.,1.2,1.5,9)]
print('--- no filter');full('all day, no filter',[g2(P,ex=6,stop=0,mx=4) for P in PP])
print('--- size');[full(f'plan {x} floor1',[g2(P,flt={},ex=6,stop=2,risk=float(x)) for P in PP]) for x in(2000,2500,3000)]
