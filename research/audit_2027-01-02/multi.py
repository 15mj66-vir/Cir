import warnings;warnings.filterwarnings('ignore')
from port import *
K=dict(ex=0,cut=.75,nf=0,itm=0);E=lambda G:(G[:,J['volx']]>=.84)&((G[:,J['dayp']]>-.08)|(G[:,0]==3))&(G[:,J['strad']]<.75)
ZZ={ix:run(PP[ix],D[ix]['G'],**K) for ix in LOT}
def bk(mode,slots,mx,half=False,gap=0,stop=10000):
    """mode same/opp/any: which signal may open beside what is open; gap: candles after the last entry. Day loss gate as in the app (sum over both indices, closed only)"""
    L=[]
    for i,ix in enumerate(LOT):
        G=D[ix]['G'];Z=ZZ[ix];m=E(G)&np.isfinite(Z[:,0]);day=D[ix]['day'];o=np.lexsort((np.array([1,0,2,3,4])[G[:,0].astype(int)],G[:,2],G[:,1]));last=-1
        for g in o:
            if not m[g]:continue
            d=int(G[g,1])
            if d!=last:last=d;O=[];n=0;le=-9
            O=[q for q in O if q[0]>Z[g,2]]
            if n>=mx or len(O)>=slots:continue
            s=G[g,3]
            if O:
                if G[g,2]-le<max(gap,1):continue
                if mode=='same' and any(q[1]!=s for q in O):continue
                if mode=='opp' and any(q[1]==s for q in O):continue
            O.append((Z[g,3],s));n+=1;le=G[g,2];L.append((day[d],i,*G[g,[0,3]],*Z[g]))
    return L
if __name__=='__main__':
    rep('now: 1 slot, 4 a day',bk('any',1,4),1)
    for md in('same','opp','any'):
        for sl in(2,3,5):
            for mx in(4,8,99):
                for gp in(1,6):rep(f'{md} slots{sl} max{mx} gap{gp}',bk(md,sl,mx,gap=gp),sl==2 and mx==8)
