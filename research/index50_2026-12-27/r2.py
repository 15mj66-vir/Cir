from rob import *
m=F(1,1,2);T_=[i for i in good if not bt.NAMES[i].endswith('_m') and 'retest' not in bt.NAMES[i]];L=lambda r:' '.join('%+.3f'%np.mean([x[1] for x in r if (x[0]>='2025')==l]) if sum((x[0]>='2025')==l for x in r)>5 else ' few ' for l in(False,True))
for nm,S in(('all setups',good),('tight compression only',T_)):
    print(nm)
    for e in range(13):print('  %-9s'%bt.EX[e],' || '.join(bt.FO[f]+' '+' | '.join(L(tr(ix,m,e,f,2,S)) for ix in D) for f in(0,1,3,4)),' both ITM2',s([x[1] for ix in D for x in tr(ix,m,e,1,2,S)]))
print('by side, tight only')
for e in(1,2,6,8,9,10):
    for f in(1,3,4):
        print('  %-9s %-6s'%(bt.EX[e],bt.FO[f]),' '.join(('CALL side ' if sd>0 else 'PUT side ')+' | '.join(L([x for x in tr(ix,m,e,f,2,T_) if x[3]==sd]) for ix in D) for sd in(1,-1)))
for mx in(1,2,3):print('most a day',mx,[L(tr(ix,m,10,1,mx,T_)) for ix in D])
print('CALL side, further readings (tight, 3R>ch3, ITM2)')
al=[]
for ix in D:
    X=D[ix][4]
    for x in tr(ix,m,10,1,2,T_):al.append((ix,x[0],x[1],x[3],X[x[4]]))
for sd in(1,-1):
    A=[x for x in al if x[3]==sd];y=np.array([x[2] for x in A]);Z=np.array([x[4] for x in A]);late=np.array([x[1]>='2025' for x in A])
    for f,n in enumerate(FN):
        c=np.median(Z[:,f]);
        if n=='exp':c=.5
        h=Z[:,f]>c;print(sd,'%-6s cut %6.2f'%(n,c),'above %+.2f %+.2f below %+.2f %+.2f'%tuple(y[g&w].mean() if (g&w).sum()>8 else np.nan for g in(h,~h) for w in(~late,late)))
