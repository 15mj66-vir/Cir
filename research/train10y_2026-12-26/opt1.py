"""Options on NSE's own closing premiums, 2016-2026. Entered at a day's close, left at a later close or at expiry. Every leg must have traded that day; 1.5% of premium (at least 0.10) lost on each side of each leg, plus Rs 47 a leg and taxes."""
import pickle,glob,os,numpy as np,pandas as pd,multiprocessing as mp,sys
W='/home/claude/w/';DS=[str(x) for x in np.load(W+'pan.npz')['d']];M=np.load(W+'mk.npy')
def slim(t):
    o=pickle.load(open(W+'day/'+DS[t],'rb'))['O'];o=o[o.s.isin(['NIFTY','BANKNIFTY'])];d={}
    for s,e,k,cp,c,v,oi in zip(o.s,o.e.values.astype('datetime64[D]').astype(str),o.K,o.cp,o.c,o.v,o.oi):
        if v>=20:d.setdefault(s,{}).setdefault(e,{})[k,cp]=c
    return d
if __name__=='__main__':
    with mp.Pool(2) as P:Z=P.map(slim,range(len(DS)),32)
    pickle.dump(Z,open(W+'ixopt.pkl','wb'),4);print(len(Z),{y:(len(Z[t].get('NIFTY',{})),len(Z[t].get('BANKNIFTY',{}))) for y in range(2016,2027) for t in [next(i for i,d in enumerate(DS) if d[:4]==str(y))+60]})
