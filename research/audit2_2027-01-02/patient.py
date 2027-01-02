"""The owner, 17:05 to 17:07: lie in wait, take only the trade that can go far, put the full limit there, leave at once when it turns."""
import pickle
from good_rule import *
import quick_ as Q3
def b(mask,risk,mode=2,mx=4,cut=.75):
    T=[]
    for i,ix in enumerate(LOT):
        P=PP[ix];G=D[ix]['G'];Z=Q3.sim3(G,Q3.LV[ix],P['S'],FW[ix],*[P[q] for q in KEY[1:]],LOT[ix],cut,4.,mode,1,0,.0025,P['c'],risk);m=mask(G)&np.isfinite(Z[:,0]);day=D[ix]['day'];last=-1;o=np.lexsort((np.array([1,0,2,3,4])[G[:,0].astype(int)],G[:,2],G[:,1]))
        for g in o:
            if not m[g]:continue
            d=int(G[g,1])
            if d!=last:last=d;free=0;n=0
            if Z[g,2]<free or n>=mx:continue
            free=Z[g,3];n+=1;T.append((day[d],i,*G[g,[0,3]],*Z[g]))
    return T
ORD=lambda G:CH(G)&~VG(G)
rp('ordinary setups only (2,000)',b(ORD,2000.));rp('very good only (2,000)',b(VG,2000.))
for r in(5000.,6600.):
    for md in(2,0):rp(f'very good only, {r:.0f}, next-candle exit {"on" if md else "off"}',b(VG,r,md))
for mx in(1,2,3):rp(f'very good only, 5000, {mx} a day',b(VG,5000.,2,mx))
# the two selective teams: what if they too leave at the close of the next candle when it stands behind the entry
A=[p for t in('n1','n2') for p in pickle.load(open(f'rep3_{t}.pkl','rb'))[0]];DI={ix:{str(d):k for k,d in enumerate(PP[ix]['day'])} for ix in LOT}
for bk in('IDX50','DEC5'):
    R=[]
    for p in A:
        if p['book']!=bk:continue
        ix=p['sym'];P=PP[ix];d=DI[ix][p['day']];m0=p['path'][0][0] if bk=='IDX50' else (p['b']+1)*5;m=m0+4;s=p['side'];j=int(round((p['K']-P['K0'][d])/P['step']));cp=0 if s>0 else 1;y=(P['S'][d,m]-P['S'][d,m0-1])*s;x=P['O'][d,cp,j,m+1];x=x if np.isfinite(x) else P['C'][d,cp,j,m];x=max(x,(FW[ix][d,m]-p['K'])*s);a=p['a']
        alt=(x*.9975-p['e'])*p['q']-47.2-.00175*(x+p['e'])*p['q'];R.append((p['day'],p['pnl'],alt,y/a,p['m']>m+1))
    R=np.array([(q[0]>='2025',*q[1:]) for q in R],float);out='';
    for th in(0,-.25,-.5,-1):
        e=(R[:,3]<th)&(R[:,4]>0);v=np.where(e,R[:,2],R[:,1]);out+=f' | <{th}a: {e.sum()} left, {v[R[:,0]==0].sum():.0f} + {v[R[:,0]==1].sum():.0f}'
    print(bk,'now',round(R[R[:,0]==0,1].sum()),round(R[R[:,0]==1,1].sum()),out)
