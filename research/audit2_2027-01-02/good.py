"""His order, 16:26: a very good trade is not to be left for its premium. What is 'very good', by readings that earned before in the other teams (index a whole range from the middle of yesterday; a level or a spring broken), and up to which premium."""
from s2 import *
F=lambda G:(G[:,0]<=1)&(c('far',G)>1);Q=lambda G:(G[:,3]<0)|((c('gap',G)<.3)&(c('lastday',G)<.6))
VG=lambda G:GOOD(G)&F(G)&Q(G)
rp('now (with the new stop)',book2(CH,be=4.))
print('-- only the refused dear ones, be 4')
for hi in(1.,1.25,1.5,9):
    rp(f'very good, premium .75-{hi}',book2(lambda G:DR(G)&F(G)&(c('strad',G)<hi),be=4.));rp(f'   and CALL only after a quiet open',book2(lambda G:DR(G)&VG(G)&(c('strad',G)<hi),be=4.))
    for itm in(2,):rp(f'   the same, {itm} in the money',book2(lambda G:DR(G)&VG(G)&(c('strad',G)<hi),be=4.,itm=itm))
print('-- cheap all + dear when very good, one account')
for hi in(1.,1.25,1.5,9):rp(f'rule new, up to {hi}',book2(lambda G:CH(G)|(VG(G)&(c('strad',G)<hi)),be=4.))
rp('premium not asked at all',book2(GOOD,be=4.))
def yr(T):y=np.array([t[4] for t in T]);d=np.array([t[0][:4] for t in T]);return {str(a):(int((d==a).sum()),int(y[d==a].sum())) for a in sorted(set(d))}
print(yr(book2(lambda G:DR(G)&VG(G),be=4.)));print(yr(book2(lambda G:CH(G)|VG(G),be=4.)))
