import numpy as np,glob,os,csv,io
W='/home/claude/w/';DS=np.load(W+'pan.npz')['d'];T=len(DS);M=np.full((6,T),np.nan)  # nifty o h l c, vix, banknifty c
for t,d in enumerate(DS):
    p=W+'ix/'+d
    if not os.path.exists(p):continue
    for r in csv.reader(open(p,errors='replace')):
        n=r[0].strip().upper() if r else ''
        try:
            if n in('NIFTY 50','CNX NIFTY'):M[:4,t]=[float(x) for x in r[2:6]]
            elif n=='INDIA VIX':M[4,t]=float(r[5])
            elif n in('NIFTY BANK','BANK NIFTY','CNX BANK'):M[5,t]=float(r[5])
        except ValueError:pass
print('missing',[(DS[t]) for t in range(T) if np.isnan(M[3,t])][:20],np.isnan(M).sum(1))
for k in range(6):
    for t in range(1,T):
        if np.isnan(M[k,t]):M[k,t]=M[k,t-1]
np.save(W+'mk.npy',M)
