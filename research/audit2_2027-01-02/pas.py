"""17:19: in only when the candle after the breakout candle passes its end; out when the trend turns."""
from swing import *
def passed(mask,n):
    for ix in LOT:
        P=PP[ix];H=D[ix]['G'];H=H[mask(H)];M=np.zeros(len(H),int)
        for g in range(len(H)):
            d=int(H[g,1]);b=int(H[g,2]);s=H[g,3];i=b*5+4;e=P['h'][d,b] if s>0 else P['l'][d,b]
            for m in range(i+1,min(i+1+5*n,328)):
                if (P['S'][d,m]-e)*s>0:M[g]=m;break
        MV['P%d'%n,ix,9,9]=M
print('#####')
rp('in at the close of the breakout candle',bs(VG,'V',0,piv=3,loss=3000))
for n in(1,2,3):
    passed(VG,n)
    for L in(1000,2000,3000):rp(f'in when passed within {n} candle(s), loss {L}',bs(VG,'P%d'%n,9,9,piv=3,loss=L))
for n in(1,):
    T=bs(VG,'P1',9,9,piv=3,loss=3000);y=np.array([t[4] for t in T]);du=np.array([t[7]-t[6] for t in T]);L_=y<=0;print('losers',L_.sum(),'median',np.median(y[L_]),'minutes held median',np.median(du[L_]),'winners',(~L_).sum(),'median',np.median(y[~L_]),'held',np.median(du[~L_]),{a:int(y[[t[0][:4]==a for t in T]].sum()) for a in('2022','2023','2024','2025','2026')})
