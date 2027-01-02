"""Writes hunter.json and checks hunter.setups against the study, candle by candle, on every session."""
import sys,json;sys.path.insert(0,'/home/claude/cir')
from port import *
K=dict(ex=0,cut=.75,nf=0,itm=0);E=lambda G:((G[:,J['volx']]>=.84)&((G[:,J['dayp']]>-.08)|(G[:,0]==3)))&(G[:,J['strad']]<.75)
T=book(E,**K);dy=np.array([x[0] for x in T]);y=np.array([x[4] for x in T]);f=np.array([x[2] for x in T]);w=y>0;u,v=np.unique(dy,return_inverse=True);s=np.cumsum(np.bincount(v,y));N=['ब्रेकआउट / ब्रेकडाउन','कंप्रेशन टूटा','रीटेस्ट','रिवर्सल','EMA Pullback'];yr=np.array([d[:4] for d in dy])
ev=dict(th={ix:{str(k):v for k,v in D[ix]['TH'].items()} for ix in LOT},all=dict(n=len(y),win=int(round(100*w.mean())),tot=int(y.sum()),worst=int(y.min()),dd=int((np.maximum.accumulate(np.r_[0,s])[1:]-s).max())),up=int(y[w].mean()),dn=int(y[~w].mean()),years={a:[int((yr==a).sum()),int(y[yr==a].sum())] for a in sorted(set(yr)) if a>'2021'},sets=[[N[i],int((f==i).sum()),int(round(100*w[f==i].mean())),int(y[f==i].sum())] for i in range(5)])
json.dump(ev,open('/home/claude/cir/hunter.json','w'),ensure_ascii=False);print({k:v for k,v in ev.items() if k!='th'});print('signals a day, all',sum(len(D[i]['G']) for i in D)/sum(len(D[i]['day']) for i in D))
import index50 as X,hunter as H
bad=n=0
for ix in LOT:
    S=PP[ix]['S'];o,h,l,c=X.bars(S);G=D[ix]['G'];by={}
    for g in G:by.setdefault(int(g[1]),[]).append(g)
    for d in range(40,len(S),4):
        k=X.Book(*(x[d-40:d+1] for x in(o,h,l,c)));a={(r[0],r[1],r[2]):(r[3],r[5],r[6]) for r in H.setups(k,H.TH[ix])};b={(int(g[2]),int(g[0]),int(g[3])):(g[4],g[7],g[J['dayp']]) for g in by.get(d,[])}
        for q in set(a)|set(b):
            n+=1
            if q not in a or q not in b or max(abs(x-z) for x,z in zip(a[q],b[q]))>1e-3:bad+=1
print('compared',n,'different',bad)
