from port import *
E=lambda G,s=.75:((G[:,J['volx']]>=.84)&((G[:,J['dayp']]>-.08)|(G[:,0]==3)))&(G[:,J['strad']]<s)
print('ATM')
for conf in(0,5,10):
    for cut,nf in((1.25,0),(1.25,15),(1.25,30),(.75,0),(.75,15),(.75,30),(.5,0),(.5,15),(.5,30),(.35,0)):rep(f'conf{conf} cut{cut} nf{nf}',book(E,ex=0,cut=cut,nf=nf,itm=0,conf=conf))
print('each family, ATM')
for f in range(5):
    for conf,cut,nf in((0,1.25,0),(0,.5,15),(5,1.25,0),(5,.5,0)):rep(f'{FAM[f]} conf{conf} cut{cut} nf{nf}',book(lambda G:E(G)&(G[:,0]==f),ex=0,cut=cut,nf=nf,itm=0,conf=conf))
print('premium limit')
for s in(.5,.6,.7,.75,.8,.9,1.):rep(f'<{s}',book(lambda G:E(G,s),ex=0,cut=1.25,itm=0))
