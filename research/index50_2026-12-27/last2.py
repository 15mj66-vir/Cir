from last import *
for r,cr in((3000,1),(3000,.7),(3500,1),(2500,1)):
    o=go(1.,risk=r,callrisk=cr);z=[x[4] for x in o if x[3] is not None];rep(o,f'plan {r} call x{cr}');print('   over 5000:',sum(v<-5000 for v in z),'of',len(z),'worst Rs',round(min(z)))
o=go(1.,risk=3000,callrisk=1);z=[x for x in o if x[3] is not None];y=np.array([x[4] for x in z]);dd={}
for x in z:dd[x[0]]=dd.get(x[0],0)+x[4]
e=np.cumsum([dd[d] for d in sorted(dd)]);pk=np.maximum.accumulate(np.r_[0,e]);yr={}
for d,v in dd.items():yr[d[:4]]=yr.get(d[:4],0)+v
g=lambda L:dict(n=len(L),win=round(100*np.mean([x[4]>0 for x in L])),avg=round(float(np.mean([x[5] for x in L])),2)) if L else dict(n=0)
idx={ix:{str(sd):[g([x for x in z if x[1]==ix and x[2]==sd and (x[0]>='2025')==l]) for l in(False,True)] for sd in(-1,1)} for ix in D}
sets={}
for x in z:sets.setdefault(bt.NAMES[x[3]],[]).append(x)
day0={ix:[str(D[ix][0][0]),str(D[ix][0][-1]),len(D[ix][0])] for ix in D}
ev=dict(days=day0,rule=dict(ip=1.,sd=1.,ds=2.,gap=.3,pd=.6,trail=5.,most=2,plan=3000),th={ix:{k:v for k,v in pickle.load(open(ix+'_r.pkl','rb'))[2].items() if k[-1]!='m' or k.startswith('mom')} for ix in D},idx=idx,acc=dict(n=len(z),win=round(100*float((y>0).mean())),avg=round(float(y.mean())),up=round(float(y[y>0].mean())),dn=round(float(y[y<0].mean())),total=round(float(e[-1])),fall=round(float((pk[1:]-e).max())),worst=round(float(y.min())),over=int((y<-5000).sum()),hold=int(np.median([x[7] for x in z])),years={k:round(v) for k,v in sorted(yr.items())}),sets={k:g(v) for k,v in sorted(sets.items(),key=lambda q:-len(q[1]))},rest=dict(inside=dict(NIFTY=-.09,SENSEX=.03),fly=dict(tried=112,NIFTY=0)))
json.dump(ev,open('index50.json','w'),ensure_ascii=False,indent=0,default=float);print(json.dumps(ev,ensure_ascii=False,default=float)[:3500]);print('longest losing run',max(len(list(q)) for k,q in __import__('itertools').groupby(y>0) if not k),'trades a month',len(z)/60)
pickle.dump(z,open('final_tr.pkl','wb'))
