from longr import day,mi,X
import numpy as np
o,h,l,c=(X[q].values for q in('open','high','low','close'));q=day>=20220101;o,h,l,c,d,m=(z[q] for z in(o,h,l,c,day,mi))
c5=c[4::5];
for L in(30,60,120):
    r=abs(np.diff(c,prepend=c[0]));cs=np.cumsum(r);n=len(c);i=np.arange(L,n-61);i=i[(d[i-L]==d[i])&(d[i+60]==d[i])&(m[i]%15==14)];mv=c[i]-c[i-L];b5=np.array([np.abs(np.diff(c[j-L:j+1:5])).sum() for j in i]);ef=np.abs(mv)/np.maximum(b5,1e-9);s=np.sign(mv)
    for e in(.7,.85):
        k=(ef>=e)&(abs(mv)>.002*c[i]);I=i[k];S=s[k];print(f'{L}m one-sided eff>={e} n{k.sum()} moved {abs(mv[k]).mean():.0f}',*[f'| next {f}m: further {100*((c[I+f]-c[I])*S>0).mean():.0f}% avg {((c[I+f]-c[I])*S).mean():+.1f}' for f in(5,15,30,60)])
