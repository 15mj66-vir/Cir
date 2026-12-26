from owner import *
from collections import defaultdict
PPs={}
for tf in(3,5,15):
    q=None;L=[]
    for ix in LOT:P=extra(prep(ix,tf),q);q=P['q'];L.append(P)
    PPs[tf]=L
def full(tf,*k,risk=3000.):
    PP=PPs[tf];L=[go(P,*k,risk=risk) for P in PP];R=np.concatenate(L);day=np.concatenate([P['day'][r[:,0].astype(int)] for P,r in zip(PP,L)]);y=R[:,2];s=stat(PP,L);Y={a:round(y[np.char.startswith(day.astype(str),a)].sum()) for a in('2021','2022','2023','2024','2025','2026')};a=s['all'];w=y>0
    o=np.argsort(day,kind='stable');run=m=0
    for v in y[o]:run=run+1 if v<=0 else 0;m=max(m,run)
    print(f((tf,)+k,s));print('    all n%d win%d tot%.0f t%.1f dd%.0f worst%.0f over5000:%d avgwin%.0f avgloss%.0f lossrun%d pts%.1f of best %.1f stop %.0f'%(a['n'],a['win'],a['tot'],a['t'],a['dd'],a['worst'],(y<-5000).sum(),y[w].mean(),y[~w].mean(),m,a['pts'],a['mpts'],a['dist']),Y);return y,day
for tf in(3,5,15):
    for st in(0,1,2):
        for e in(0,8,2,3,6):full(tf,7,1,4,1,st,e)
print('perfect');full(5,7,1,4,1,2,10)
A=pickle.load(open('owner.pkl','rb'));Z=[(k,r) for k,r in A.items() if k[3]==4 and k[5]<3 and k[6] in(0,8)];print('engine filter, small zone stops, hold or zone trail:',len(Z),'gain both',sum(r['old']['tot']>0 and r['new']['tot']>0 for _,r in Z))
Z=[(k,r) for k,r in A.items() if k[3]==4 and k[5]<3 and k[6] in(1,4,5,6)];print('quick exits:',len(Z),'gain both',sum(r['old']['tot']>0 and r['new']['tot']>0 for _,r in Z))
