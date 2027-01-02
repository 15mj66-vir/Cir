from s2 import *
for be in(0,3.5,4,4.5,5,5.5):rp(f'stop to entry after {be}a',book2(CH,be=be))
# worst case of giving back: trades that were 4 usual candles ahead and still ended in loss
for be in(0,4):
    T=book2(CH,be=be);q=[t for t,a in((t,t) for t in T) if 0];y=np.array([t[4] for t in T]);b=np.array([t[9]/(1 if t[1]==0 else 3.2) for t in T]);k=(b>50)&(y<=0);print(be,'ahead by 50+ NIFTY pts and ended in loss:',k.sum(),y[k].sum())
# double cost
for be in(0,4):rp(f'double slippage, be {be}',book2(CH,be=be,slip=.005))
# year by year and by kind, success table
T=book2(CH,be=4);yr=np.array([t[0][:4] for t in T]);y=np.array([t[4] for t in T]);print({a:(int((yr==a).sum()),int(y[yr==a].sum())) for a in sorted(set(yr))})
