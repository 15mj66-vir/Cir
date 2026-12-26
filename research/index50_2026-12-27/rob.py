import pickle,numpy as np,bt
from learn import FN
D=pickle.load(open('learn.pkl','rb'));I={n:i for i,n in enumerate(FN)};good=[i for i,n in enumerate(bt.NAMES) if n not in('sweep','fade2','fade25','choch','last')]
def tr(ix,m,e=6,f=1,mx=2,setups=good):
    day,G,R,T,X,P=D[ix];k=np.where(m(X)&np.isin(G[:,0],setups)&np.isfinite(R[:,e,f]))[0];k=k[np.lexsort((G[k,2],G[k,1]))];r=[];ld=-1
    for a in k:
        d=G[a,1]
        if d!=ld:ld=d;free=0;n=0
        if (G[a,2]+1)*5>=free and n<mx:r.append((day[int(d)],R[a,e,f],int(G[a,0]),int(G[a,3]),a));free=T[a,e];n+=1
    return r
F=lambda a,b,c:(lambda X:(X[:,I['inPD']]>a)&(X[:,I['strad']]<b)&(X[:,I['dist']]>c))
def s(y):y=np.array(y);return 'n%4d %+.3f w%2.0f t%5.2f'%(len(y),y.mean(),100*(y>0).mean(),y.mean()/y.std()*len(y)**.5) if len(y)>5 else 'few'
if __name__=='__main__':
    print('neighbours: outside yesterday / premium pct / stop in ATR -> NIFTY before,after | SENSEX before,after | together')
    for a in(.8,.9,1,1.1,1.2):
        for b in(.8,1,1.2,9):
            for c in(1.5,2,2.5):
                o=[];al=[]
                for ix in D:
                    r=tr(ix,F(a,b,c));al+=r;o+=['%+.3f'%np.mean([x[1] for x in r if (x[0]>='2025')==l]) for l in(False,True)]
                print(a,b,c,' '.join(o),s([x[1] for x in al]))
    m=F(1,1,2)
    for ix in D:
        r=tr(ix,m);print(ix);[print('  ',y,s([x[1] for x in r if x[0][:4]==y])) for y in sorted({x[0][:4] for x in r})];print('   CALL',s([x[1] for x in r if x[3]>0]),'PUT',s([x[1] for x in r if x[3]<0]))
    al=sum([tr(ix,m) for ix in D],[]);by={}
    for x in al:by.setdefault(x[2],[]).append(x[1])
    for k,v in sorted(by.items(),key=lambda z:-len(z[1])):print('   ',bt.NAMES[k],s(v))
    # day clustered t
    dy={}
    for x in al:dy[x[0]]=dy.get(x[0],0)+x[1]
    y=np.array(list(dy.values()));print('days',len(y),'t by day',y.mean()/y.std()*len(y)**.5)
    # inside yesterday for contrast
    for ix in D:print(ix,'inside yesterday',s([x[1] for x in tr(ix,lambda X:(X[:,I['inPD']]<1)&(X[:,I['strad']]<1)&(X[:,I['dist']]>2))]))
    # exits and forms under the rule
    for e in range(7):print(bt.EX[e],' || '.join(bt.FO[f]+' '+' '.join('%+.3f'%np.mean([x[1] for x in tr(ix,m,e,f) if (x[0]>='2025')==l]) for ix in D for l in(False,True)) for f in range(5)))
    # account 10 lakh, 0.5% each, day limit 1.5%
    for L in(['NIFTY'],['SENSEX'],['NIFTY','SENSEX']):
        A={}
        for ix in L:
            for x in tr(ix,m):A.setdefault(x[0],[]).append(x[1])
        eq=1.;pk=1.;dd=0;Y={}
        for d in sorted(A):
            g=sum(A[d])*.005;eq*=1+g;pk=max(pk,eq);dd=max(dd,1-eq/pk);Y[d[:4]]=Y.get(d[:4],1)*(1+g)
        n=len(sum(A.values(),[]));print(L,'trades',n,'end %.3f'%eq,'worst fall %.1f%%'%(100*dd),{k:round(100*(v-1),1) for k,v in Y.items()})
