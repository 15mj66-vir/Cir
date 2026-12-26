"""Compression on NIFTY's daily chart, 2021-2026: every episode, its box, which way it broke and how far it went."""
import numpy as np,json,datetime as dt
z=np.load('pan.npz');I=z['I'][:4];ds=z['d'];k=np.isfinite(I[3]);O,H,L,C=I[:,k];D=ds[k];n=len(C)
sma=lambda x,m:np.convolve(x,np.ones(m)/m)[:len(x)]
pc=np.r_[C[0],C[:-1]];tr=np.maximum(H-L,np.maximum(abs(H-pc),abs(L-pc)));at=tr.copy()
for i in range(1,n):at[i]=at[i-1]+(tr[i]-at[i-1])/14
mid=sma(C,20);sd=np.array([C[max(0,i-19):i+1].std() for i in range(n)])/C;kc=np.array([tr[max(0,i-19):i+1].mean() for i in range(n)])
rg=lambda m:np.array([H[max(0,i-m+1):i+1].max()-L[max(0,i-m+1):i+1].min() for i in range(n)]);r10,r50=rg(10),rg(50)
q=np.array([(sd[max(0,i-249):i+1]<=sd[i]).mean() if i>=60 else 1 for i in range(n)])
sq=2*sd*C<1.5*kc                                     # Bollinger inside Keltner: TTM squeeze
high=(q<=.10)&(r10<.5*r50);comp=(q<=.20)&(r10<.6*r50)
def eps(m,gap=3):
    R=[];i=0
    while i<n:
        if m[i]:
            j=i
            while j+1<n and m[j+1:min(n,j+1+gap)].any():j+=1+int(m[j+1:min(n,j+1+gap)].argmax())
            R.append((i,j));i=j+1
        else:i+=1
    return R
out=[]
for a,b in eps(comp):
    if D[a]<'20210101':continue
    s=max(0,b-9);hi,lo=H[s:b+1].max(),L[s:b+1].min();w=100*(hi-lo)/C[b];br=None
    for t in range(b+1,min(n,b+31)):
        if C[t]>hi or C[t]<lo:br=(t,1 if C[t]>hi else -1);break
    r=dict(a=str(D[a]),b=str(D[b]),days=b-a+1,hi=round(float(hi)),lo=round(float(lo)),w=round(float(w),2),high=bool(high[a:b+1].any()),sq=bool(sq[a:b+1].any()))
    if br:
        t,s=br;e=C[t];f=lambda m:round(float(100*(C[min(n-1,t+m)]/e-1)*s),2);x=(H if s>0 else L)[t+1:t+21];best=round(float(100*((x.max() if s>0 else x.min())/e-1)*s),2) if len(x) else None;stop=lo if s>0 else hi;res=None
        for g in range(t+1,min(n,t+41)):
            if (stop-(L if s>0 else H)[g])*s>=0:res=-1.;break
            if ((H if s>0 else L)[g]-(e+2*(e-stop)))*s>=0:res=2.;break
        r.update(br=str(D[t]),s=s,d5=f(5),d10=f(10),d20=f(20),best=best,r=res)
    out.append(r)
json.dump(out,open('comp.json','w'));Y={}
for r in out:Y.setdefault(r['a'][:4],[]).append(r)
for y,v in Y.items():print(y,'n',len(v),'high',sum(r['high'] for r in v),'up',sum(r.get('s')==1 for r in v),'dn',sum(r.get('s')==-1 for r in v))
for r in out:print(r)
b=[r for r in out if 'br' in r];
for nm,v in(('all',b),('high',[r for r in b if r['high']]),('up',[r for r in b if r['s']==1]),('down',[r for r in b if r['s']==-1])):
    if v:print(nm,len(v),{k:round(np.mean([r[k] for r in v]),2) for k in('d5','d10','d20','best')},'d10>0',round(100*np.mean([r['d10']>0 for r in v])),'2R hit',sum(r['r']==2 for r in v),'stop',sum(r['r']==-1 for r in v),'open',sum(r['r'] is None for r in v))
