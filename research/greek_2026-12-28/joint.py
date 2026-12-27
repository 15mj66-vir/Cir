# The main engine (compression, momentum, gap) and the second team (opening range, noise band, pullback, structure), which never enters an index the main engine holds and is refused when the main one is in.
from mix import *
RS=GP['orb']+GP['noise']+GP['pull']+GP['bos'];MN=C_+M_+GP['gap']
def joint(plan2=2000,mx2=2,main=MN):
    last.T_=main;A=[]
    for S,p in((main,3000),):A=full(S,p,2,{})
    held={}
    for t in A:held.setdefault((t['s'],t['d']),[]).append((t['a'],t['z']))
    return A,full(RS,plan2,mx2,held)
def full(S_,risk,mx,held,TR=6.,CUT=1.25):
    out=[]
    for ix in D:
        day,G,R,T,X,P=D[ix];q=Q[ix];st=float(q['step']);k=(X[:,I['inPD']]>1)&(X[:,I['strad']]<1)&(X[:,I['dist']]>2)&np.isin(G[:,0],S_)&((G[:,3]<0)|((X[:,I['gap']]<.3)&(X[:,I['pday']]<.6)));k=np.where(k)[0];k=k[np.lexsort((G[k,0],G[k,2],G[k,1]))];ld=-1
        for a in k:
            i_,d,b,s,dist,A=G[a];d,b,s=int(d),int(b),int(s)
            if d!=ld:ld=d;free=0;n=0
            m0=(b+1)*5
            if m0<free or n>=mx or any(u<=m0<v for u,v in held.get((ix,str(day[d])),[])):continue
            S=q['S'][d];x0=S[m0-1];K=np.round(x0/st)*st-s*2*st;j=int(round((K-q['K0'][d])/st));cp=0 if s>0 else 1
            if not 0<=j<64:continue
            p=carry(q['C'][d,cp,j].astype(float));o=q['O'][d,cp,j].astype(float);p=np.fmax(p,np.maximum((S-K)*s,0));e=o[m0] if np.isfinite(o[m0]) else p[m0-1]
            if not np.isfinite(e) or e<3:continue
            f=max(.05,.0025*e);e2=e+f;per=min(.65*dist,e)+f*2+.0035*e;N=int(risk/(per*LOT[ix]+47.2/3))
            if N<1:continue
            sp=x0-s*dist;top=x0;m=m0
            while m<360:
                y=S[m];top=max(top,y) if s>0 else min(top,y)
                if (y-sp)*s<=0 or p[m]-e2<=-CUT*per:break
                v=top-s*TR*A;sp=max(sp,v) if s>0 else min(sp,v);m+=1
            z=m+1 if m<360 else 360;x=o[z] if np.isfinite(o[z]) else p[z];x2=x-max(.05,.0025*x);qty=N*LOT[ix];pnl=(x2-e2)*qty-.00175*(e+x)*qty-47.2;free=z;n+=1;out.append(dict(d=str(day[d]),s=ix,sd=s,w=bt.NAMES[int(i_)],a=m0,z=int(z),pnl=float(pnl)))
    return out
def tup(L):return [(t['d'],t['s'],t['sd'],0,t['pnl']) for t in sorted(L,key=lambda t:(t['d'],t['a']))]
if __name__=='__main__':
    for p2 in(1500,2000,3000):
        A,B=joint(p2);two(tup(A),'main');two(tup(B),f'second team, plan {p2}');two(tup(A+B),'both together')
