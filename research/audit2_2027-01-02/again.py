from quick_ import *
print('                                              2021-24                                             || 2025-26')
for nm,mk in(('old premium rule',CH),('very good at any premium',RULE)):
    for be in(99.,4.):
        for mode in(0,2,1):rp(f'{nm}, be {be:g}, '+{0:'-',2:'next candle behind level: out',1:'next candle behind entry: out'}[mode],book3(mk,be=be,mode=mode,nc=1))
F_=lambda G:(G[:,0]<=1)&(c('far',G)>1)
for hi in(1.,1.25,1.5,9):rp(f'very good up to {hi}',book3(lambda G:CH(G)|(VG(G)&(c('strad',G)<hi)),be=4.))
rp('only very good, any premium',book3(VG,be=4.));rp('only very good, next candle rule',book3(VG,be=4.,mode=2));rp('only far>1, all kinds',book3(lambda G:GOOD(G)&(c('far',G)>1),be=4.))
for s in(.5,.6,.7,.75):rp(f'premium<{s}',book3(lambda G:GOOD(G)&(c('strad',G)<s),be=4.))
for f in range(5):rp('kind '+FAM[f],book3(lambda G:CH(G)&(G[:,0]==f),be=4.))
rp('cheap, near yesterday (not far)',book3(lambda G:CH(G)&(c('far',G)<=1),be=4.))
