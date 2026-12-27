from run3 import *;import json,itertools
sv={ix:D[ix] for ix in D}
def wide(w):
    for ix in D:
        day,G,R,T,X,P=sv[ix];G=G.copy();X=X.copy();k=np.isin(G[:,0],M_);G[k,4]=w*G[k,5];X[k,I['dist']]=w+.01;D[ix]=(day,G,R,T,X,P)
wide(2.5);N=bt.NAMES.index;GP=dict(comp=C_,mom=M_,bos=[N('bos')],pull=[N('pull')],noise=[N('noise')],orb=[N('orb3'),N('orb6'),N('orb12')],gap=[N('gapgo')])
def pay(o):y=np.array([x[4] for x in o if x[3] is not None]);return y[y>0].mean()/-y[y<0].mean()
if __name__=='__main__':
    for k in GP:two(g(GP[k]),k+' alone')
    r=[]
    for n in range(0,6):
        for c in itertools.combinations(('bos','pull','noise','orb','gap'),n):
            o=g(C_+M_+sum((GP[x] for x in c),[]));a=[x for x in o if x[0]<'2025'];b=[x for x in o if x[0]>='2025'];r.append((float(st(a).split('t')[-1]),'+'.join(('comp','mom')+c),st(a),st(b)))
    for x in sorted(r,reverse=True)[:8]:print(x)
    for mx in(1,2,3):two(g(C_+M_,mx=mx),f'comp+mom, {mx} a day')
    for p in(2000,2500,3000):
        last.T_=C_+M_;o=go(1.25,risk=p,callrisk=1);y=np.array([x[4] for x in o if x[3] is not None]);print('plan',p,st(o),'over 5000:',(y<-5000).sum(),'win/loss 1:%.1f'%pay(o),'up %.0f dn %.0f'%(y[y>0].mean(),y[y<0].mean()),'best',y.max())
    import pickle as pk
    R=pk.load(open('win_rows.pkl','rb'));K=[r for r in R if r[12]>=.55 and r[11]>0 and r[17]>0 and r[14]>0 and r[15]>=.55 and r[18]>0];K.sort(key=lambda r:-r[0])
    print('kept their 55%:',len(K));[print('t%5.2f %-14s far>%g prem %g-%g day>%g eff>%g exp %s %s %-10s| n%4d %+5.0f w%.2f | n%4d %+5.0f w%.2f t%5.2f'%(*q[:7],q[7],*q[8:17])) for q in K[:12]]
