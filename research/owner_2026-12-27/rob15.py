from owner import *
A=pickle.load(open('owner.pkl','rb'))
for fil in(0,1,2,4):
    Z=[(k,r) for k,r in A.items() if k[0]==15 and k[3]==fil and k[5]<3 and k[6]!=10 and r['old']['n']>=40 and r['new']['n']>=20];print(FIL[fil],len(Z),'gain both',sum(r['old']['tot']>0 and r['new']['tot']>0 for _,r in Z),'median t old/new',round(np.median([r['old']['t'] for _,r in Z]),2),round(np.median([r['new']['t'] for _,r in Z]),2))
for k in[(15,7,1,4,w,s,3) for w in(1,3) for s in(0,1,2)]+[(15,7,2,4,1,2,3),(15,2,1,4,1,2,3),(15,6,1,4,1,2,3),(15,5,1,4,1,2,3),(15,3,1,4,1,2,3)]:print(f(k,A[k]))
q=None;PP=[]
for ix in LOT:P=extra(prep(ix,15),q);q=P['q'];PP.append(P)
for P in PP:print(P['ix'],stat([P],[go(P,7,1,4,1,2,3)])['all'])
base=stat(PP,[go(P,7,1,4,1,2,3) for P in PP])['all']['tot'];rng=np.random.default_rng(3);T=[]
# a random candle of the right colour in the same place instead of the break
for _ in range(200):
    L=[]
    for P in PP:
        rate=(P['cu'][7]&P['dec'][1]).mean()+(P['cd'][7]&P['dec'][1]).mean();g=rng.random(P['c'].shape)<rate;Q=dict(P);Q['cu']=P['cu'].copy();Q['cd']=P['cd'].copy();Q['cu'][7]=g&(P['c']>P['o']);Q['cd'][7]=g&(P['c']<P['o']);Q['dec']=[np.ones_like(g)]*3;L.append(go(Q,7,1,4,1,2,3))
    s=stat(PP,L)['all'];T.append((s['tot'],s['avg'],s['n']))
T=np.array(T);print('ours',base,'random median',np.median(T,0),'random beats total',(T[:,0]>=base).mean(),'beats per trade',(T[:,1]>=stat(PP,[go(P,7,1,4,1,2,3) for P in PP])['all']['avg']).mean())
