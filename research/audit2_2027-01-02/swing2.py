from swing import *
import re
def z(nm,T):rp(nm,T);y=np.array([t[4] for t in T]);print('      worst',round(y.min()),'below -5000:',(y<-5000).sum(),'of',len(y),{a:int(y[[t[0][:4]==a for t in T]].sum()) for a in('2022','2023','2024','2025','2026')})
print('#####')
for L in(3000,3750,4200,5000):z(f'swing 3, loss {L}',bs(VG,'V',0,piv=3,loss=L))
for b in(0.,.25,.5):rp(f'swing 3, room {b}',bs(VG,'V',0,piv=3,buf=b))
rp('swing 3, stop at entry after 4 candles',bs(VG,'V',0,piv=3,safe=4.))
rp('swing 3, slippage twice',bs(VG,'V',0,piv=3,slip=.005))
