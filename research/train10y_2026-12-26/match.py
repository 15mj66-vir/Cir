import sys;sys.path.insert(0,'/home/claude/cir')
import importlib,numpy as np,ten,time
sys.path.insert(0,'/home/claude/w');from sim import *
TO=A[5];CK=['VCP','CB','B250','MOM6','RETEST','B55','B20','NR7'];same=miss=extra=0;df=[];t0=time.time()
for j in(T-1,T-60,T-300,T-900):
    for i in range(N):
        k=np.where(~np.isnan(C[i,max(0,j-429):j+1]))[0]+max(0,j-429)
        if len(k)<300 or k[-1]!=j:continue
        r=ten.look(*(q[i,k].astype(float) for q in(O,H,L,C,A[4],TO)));g=set(r['k']) if r else set();w={q for q in CK if SU[q][0][i,j]&ok[i,j]}
        same+=len(g&w);miss+=len(w-g);extra+=len(g-w);[print(DS[j],S[i],g,w,len(k),ok[i,j]) for _ in [0] if g-w]
        if r and w:df.append(r['a']/float(a[i,j])-1)
print('same',same,'missed',miss,'extra',extra,'atr diff',np.abs(df).max(),round((time.time()-t0)/4,1),'s a day')
