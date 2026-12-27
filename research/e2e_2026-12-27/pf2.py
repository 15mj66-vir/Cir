from pf import *
one=np.zeros(len(R));A=next(i for i,d in enumerate(D) if d>='2023-01-01');br=np.array([K['B'][t]>.5 for t in T]);print('NIFTY 2023+',round(cagr(nf[A:]),1),round(dd(nf[A:]),1));O={}
O['nifty23']=[round(float(cagr(nf[A:])),1),round(float(dd(nf[A:])),1)]
for a,l in((S0,'2018+'),(A,'2023+')):
  for sl,nw in((20,4),(20,2),(12,2),(40,8)):
    for n_,sel,sc in(('yes random',yes,one),('yes best P',yes,P),('yes best P breadth',yes&br,P),('yes breadth',yes&br,one)):O[f'{l}|{sl}|{nw}|{n_}']=line(f'{l} {sl}/{nw} {n_}',sel,sc,a=a,slots=sl,new=nw)
# does P say anything inside the yes group, judge years only, by day
g=yes&(T>=A)&np.array([x['mv'] for x in R]);q=np.quantile(P[g],[0,.2,.4,.6,.8,1]);print([ (round(float(r[g&(P>=a)&(P<=b)].mean()),3),int((g&(P>=a)&(P<=b)).sum())) for a,b in zip(q[:-1],q[1:])])
d=[];rng=np.random.default_rng(0)
for t in np.unique(T[g]):
    k=np.where(g&(T==t))[0]
    if len(k)>=4:o=k[np.argsort(-P[k],kind='stable')];h=len(k)//2;d.append(r[o[:h]].mean()-r[o[-h:]].mean())
d=np.array(d);b=[rng.choice(d,len(d)).mean() for _ in range(3000)];print('top half minus bottom half a day',len(d),d.mean().round(3),np.percentile(b,[5,95]).round(3));json.dump(O,open('pf2.json','w'),default=float)
