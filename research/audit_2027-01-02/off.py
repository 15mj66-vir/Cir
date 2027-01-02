from last import *
for nm,k in(('now ds2 mx2',{}),('ds0 mx2',dict(ds=0.)),('ds1 mx2',dict(ds=1.)),('ds1.5 mx2',dict(ds=1.5)),('ds2 mx3',dict(mx=3)),('ds2 mx4',dict(mx=4)),('ds0 mx3',dict(ds=0.,mx=3)),('ds0 mx4',dict(ds=0.,mx=4)),('ds0 mx99',dict(ds=0.,mx=99))):
    o=go(.75,risk=3000,callrisk=1,**k);rep(o,nm);z=sorted((x for x in o if x[3] is not None),key=lambda x:x[4]);print('    worst',[(x[0],x[1],round(x[4])) for x in z[:3]],'NIFTY',round(sum(x[4] for x in z if x[1]=='NIFTY')),'SENSEX',round(sum(x[4] for x in z if x[1]!='NIFTY')))
