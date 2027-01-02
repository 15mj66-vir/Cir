from port import *
E=lambda G,s=.75:((G[:,J['volx']]>=.84)&((G[:,J['dayp']]>-.08)|(G[:,0]==3)))&(G[:,J['strad']]<s)
K=dict(ex=0,cut=.75,nf=0,itm=0)
T=book(E,**K);rep('चुना हुआ नियम',T,1)
for mx in(1,2,3,6):rep(f'mx{mx}',book(E,mx,**K))
for v in(.7,1.,1.2):rep(f'volx {v}',book(lambda G:(G[:,J['volx']]>=v)&((G[:,J['dayp']]>-.08)|(G[:,0]==3))&(G[:,J['strad']]<.75),**K))
rep('no volx/day filter',book(lambda G:G[:,J['strad']]<.75,**K))
rep('no reversal',book(lambda G:E(G)&(G[:,0]!=3),**K))
rep('reversal only when premium<.5',book(lambda G:E(G)&((G[:,0]!=3)|(G[:,J['strad']]<.5)),**K))
for cut in(.6,.7,.8,.9,1.):rep(f'cut {cut}',book(E,**{**K,'cut':cut}))
for ex in(1,3,6):rep(EX[ex],book(E,**{**K,'ex':ex}))
# control: same candles' count, side by coin
rg=np.random.default_rng(5);V=[]
for _ in range(30):
    D2={ix:dict(D[ix]) for ix in D}
    for ix in D2:
        g=D2[ix]['G'].copy();B=rg.permutation(len(g));g[:,2]=np.clip(g[:,2]+rg.integers(-12,13,len(g)),3,64);g[:,3]=rg.choice([-1,1],len(g));o=np.lexsort((g[:,2],g[:,1]));D2[ix]['G']=g[o]
    sv=dict(D);D.update(D2);V.append(sum(x[4] for x in book(E,**K)));D.update(sv)
print('random time and side: median',int(np.median(V)),'best',int(max(V)),'beats',np.mean(np.array(V)>sum(x[4] for x in T)))
