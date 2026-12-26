import pickle,numpy as np
from owner import *
A=pickle.load(open('owner.pkl','rb'))
print('EXACT: 5m any d1 all w1 zone stop');[print(f((5,7,1,0,1,1,e),A[(5,7,1,0,1,1,e)])) for e in range(11)]
print('STOPS exit 2of4');[print(f((5,7,1,0,1,s,6),A[(5,7,1,0,1,s,6)])) for s in range(4)]
print('FILTERS');[print(f((5,7,1,i,1,1,e),A[(5,7,1,i,1,1,e)])) for i in range(6) for e in(6,8,0,10)]
R={k:r for k,r in A.items() if k[6]!=10}
for fl in range(6):
    Z=[(k,r) for k,r in R.items() if k[3]==fl and r['old']['n']>=60 and r['new']['n']>=30];ok=[(k,r) for k,r in Z if r['old']['tot']>0 and r['new']['tot']>0];st=[(k,r) for k,r in Z if r['old']['t']>=2 and r['new']['t']>=1]
    print('==',FIL[fl],len(Z),'both periods gain',len(ok),'pass t',len(st));[print(f(*x)) for x in sorted(Z,key=lambda x:-x[1]['old']['t'])[:5]]
print('exit means over all rules, avg/trade, filter all / engine')
for g in((0,),(1,2,3),(4,)):
    for e in range(11):
        v=[r['all'] for k,r in A.items() if k[3] in g and k[6]==e];n=sum(x['n'] for x in v);print(g,'%-28s'%EXN[e],'n',n,'avg %.0f win %.0f pts %.1f best pts %.1f'%tuple(sum(x[q]*x['n'] for x in v)/n for q in('avg','win','pts','mpts')))
for g in((0,),(4,)):
    for s in range(4):v=[r['all'] for k,r in R.items() if k[3] in g and k[5]==s];n=sum(x['n'] for x in v);print(g,STP[s],'avg %.0f win %.0f dist %.0f'%tuple(sum(x[q]*x['n'] for x in v)/n for q in('avg','win','dist')))
