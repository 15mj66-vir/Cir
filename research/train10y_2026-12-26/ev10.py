from pf import *
import json
kq=lambda *a:np.isin(Q,[KY.index(k) for k in a]);st=STG[J];mom=np.asarray(X[K['ret120']])[I,J];at=np.asarray(X[K['atr']])[I,J]/C[I,J];calm=mom/at
CK=['MOM6','B250','B20','B55','VCP','NR7','RETEST','CB'];core=kq(*CK)&(st!=1);e=CB.index((3.,5.,0,90))
o,tr,eq=port(core,calm,e,start=2017,detail=True);r=np.array([x[3] for x in tr]);y=yr[[x[0] for x in tr]];hd=np.array([x[4]-x[0] for x in tr])
B_=[port((Q==KY.index('RAND'))&(st!=1),np.random.default_rng(s).random(len(I)),e,start=2017) for s in range(6)];base={k:float(np.mean([b[k] for b in B_])) for k in('net','pf','win','dd')}
occ=np.zeros(T);inv=np.zeros(T)
for x in tr:
    nm=I[x[1]];q=min(2000/(3*float(X[K['atr']][nm,x[0]])),2e5/O[nm,x[0]+1]);occ[x[0]+1:x[4]+1]+=1;inv[x[0]+1:x[4]+1]+=q*O[nm,x[0]+1]
g=yr>=2017;print(o,'\nrandom',base,'\nopen avg',occ[g].mean(),occ.max(),'invested avg',inv[g].mean(),inv.max(),'hold',np.median(hd),'avgR',r.mean(),'medR',np.median(r),'best',np.sort(r)[-5:],'days with new',len({x[0] for x in tr})/g.sum())
v=np.sort(r);print('without best 5%',v[:int(len(v)*.95)].mean())
SN2=['Markup','Distribution','Markdown','Accumulation'];tab={}
for k in KEYS:
    m=(Q==KY.index(k))&(D>0);tab[k]=[[int((q:=m&(st==s)&~np.isnan(R[:,e])).sum()),round(float(R[q,e].mean()),2),round(100*float((R[q,e]>0).mean()))] if (m&(st==s)).sum()>20 else None for s in range(4)];print(k,tab[k])
print('days by stage',[round(float((STG[g]==s).mean()),2) for s in range(4)],'now',SN2[STG[-1]],DS[-1])
Y={}
for z in range(2017,2027):q=y==z;Y[z]=[int(q.sum()),round(100*float((r[q]>0).mean())) if q.any() else 0,round(float(sum(x[2] for x,a in zip(tr,q) if a)))]
json.dump(dict(all={k:v for k,v in o.items()},avgR=round(float(r.mean()),2),open=round(float(occ[g].mean())),invest=round(float(inv[g].mean())),hold=int(np.median(hd)),rand=dict(net=base['net'],pf=base['pf'],win=base['win'],dd=base['dd']),years=Y,stage=tab,share=[round(float((STG[g]==s).mean()),2) for s in range(4)]),open('ten_ev.json','w'),default=float)
