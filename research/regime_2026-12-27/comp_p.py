"""Paper account of ten lakh: his compression (12 sessions or more in one place) broken upward, alone and beside 5- and 10-session momentum."""
import pickle,numpy as np
from momo_p import *
from comp_t import run as crun
def two(s):
    x=X[:,IX[s]];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<320:return []
    o,h,l,c=[x[q,ix].astype(float) for q in range(4)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));to=x[5,ix].astype(float);e=Q.ema(c,200);g=G.series(h,l,c);O=[]
    R,P,I,S,L,B,V,F=crun(o,h,l,c,ix,day=0,cost=0,ex=0,q5=0)
    for r,p,i,q,n,b in zip(R,P,I,S,L,B):
        if q<0 or i<260 or np.median(to[i-59:i+1])<5e7 or c[i]<20 or i+1>=len(ix):continue
        t=int(ix[i+1]);O.append((0,'T' if c[i]>e[i] and NU[ix[i]] else 'X',t,int(ix[min(i+n+1,len(ix)-1)]),s,float(o[i+1]),float(p/r) if r else .05,float(p),float(b),float(-g['pc'][i]),g['st'][i]>=0 and g['pc'][i]<=.85))
    return O
if __name__=='__main__':
    M=[t for t in pickle.load(open('momo_p.pkl','rb')) if t[0] in(5,10) and t[1]=='A']
    with Pool(2) as p:A=[r for q in p.imap_unordered(two,K['N'],8) for r in q]
    for nm_,T in(('all',A),('trend',[a for a in A if a[1]=='T']),('grade ok',[a for a in A if a[10]]),('trend+grade',[a for a in A if a[1]=='T' and a[10]])):
        for rk,r in((8,'longest'),(9,'quiet')):say(f'C {nm_} {r}',*port(T,rk))
    T=[(*a[:8],1+min(a[8],60)/30,0) for a in A if a[1]=='T' and a[10]]+[(*m[:8],m[8],0) for m in M];say('C+M A',*port(T,8))
    T=[(*a[:8],1+min(a[8],60)/30,0) for a in A if a[10]]+[(*m[:8],m[8],0) for m in M];say('C grade+M A',*port(T,8))
