from rob import *
T_=[i for i in good if not bt.NAMES[i].endswith('_m') and 'retest' not in bt.NAMES[i]]
L=lambda r:' '.join(s([x[1] for x in r if (x[0]>='2025')==l])+' |' for l in(False,True))
P_=lambda X:(X[:,I['inPD']]>1)&(X[:,I['strad']]<1)&(X[:,I['dist']]>2)
def side(ix,sd,m,e=7,f=1,mx=2,S=T_):
    day,G,R,T,X,P=D[ix];g=G[:,3]==sd
    r=tr(ix,lambda Z:m(Z)&g,e,f,mx,S);return r
if __name__=='__main__':
    for sd in(-1,1):
        for e in(7,10,8,6):
            for f in(0,1,3,4):print({1:'CALL',-1:'PUT'}[sd],bt.EX[e],bt.FO[f],*[ix[:2]+' '+L(side(ix,sd,P_,e,f)) for ix in D])
    print('CALL with quiet open');
    for g in(.2,.3,.4,.5,.7):
        for p in(.2,.4,.6,9):print(g,p,*[L(side(ix,1,lambda X:P_(X)&(X[:,I['gap']]<g)&(X[:,I['pday']]<p),7,1)) for ix in D])
    print('PUT near values (chand5 ITM2)')
    for a in(.8,1,1.2):
        for b in(.8,1,1.2,9):
            for c in(1.5,2,2.5):print(a,b,c,*[L(side(ix,-1,F(a,b,c),7,1)) for ix in D])
    print('PUT inside yesterday',*[L(side(ix,-1,lambda X:(X[:,I['inPD']]<1)&(X[:,I['strad']]<1)&(X[:,I['dist']]>2))) for ix in D])
    for ix in D:
        r=side(ix,-1,P_);print(ix,{y:s([x[1] for x in r if x[0][:4]==y]) for y in sorted({x[0][:4] for x in r})});by={};[by.setdefault(bt.NAMES[x[2]],[]).append(x[1]) for x in r];print({k:s(v) for k,v in sorted(by.items(),key=lambda z:-len(z[1]))})
        y=np.sort([x[1] for x in r])[::-1];print('without the five best',y[5:].mean().round(3),'best',y[:5].round(1),'median hold',np.median([D[ix][3][x[4],7]-(D[ix][1][x[4],2]+1)*5 for x in r]))
