import pickle,sys,collections,numpy as np
P=[];W=[];days=[]
for t in sys.argv[1:]:a,b,c,e=pickle.load(open(f'rep3_{t}.pkl','rb'));P+=a;W+=b;days+=c
print('days',len(days),days[0],days[-1])
def st(q):
    y=np.array([p['pnl'] for p in q]);u,v=np.unique([p['day'] for p in q],return_inverse=True);e=np.cumsum(np.bincount(v,y));return y,round((np.maximum.accumulate(np.r_[0,e])[1:]-e).max()),len(u)
for b in('HUNT','DEC5','IDX50'):
    q=[p for p in P if p['book']==b]
    if not q:continue
    y,f,n=st(q);yr=np.array([p['day'][:4] for p in q]);print(b,len(y),'win%.0f'%(100*(y>0).mean()),'tot',round(y.sum()),'fall',f,'avgW',round(y[y>0].mean()),'avgL',round(y[y<=0].mean()),'worst',round(y.min()),'days',n,{str(k):(int((yr==k).sum()),round(y[yr==k].sum())) for k in sorted(set(yr))},dict(collections.Counter(p['xw'][:22] for p in q)))
y,f,n=st(P);print('ALL',len(y),round(y.sum()),'fall',f,'days traded',n)
C=collections.Counter()
for _,_,b,_,w in W:
    k=next((n for n,t in(('other team opposite','उलटी तरफ़'),('yesterday range','कल के दायरे'),('dear','महँगा है'),('late call','पहले ही ऊपर'),('weak candle','दम नहीं'),('against day','ख़िलाफ़'),('max a day','सौदे हो चुके'),('day loss','हद पास'),('price gone','निकल चुका'),('one lot too big','एक lot')) if t in w),w[:60]);C[b,k]+=1
for k,v in C.most_common(30):print(k,v)
