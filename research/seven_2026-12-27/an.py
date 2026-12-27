"""What each of the seven checks was worth. 2018-22 looks, 2023-26 judges. One trade a share a day, however many agents called it."""
import pickle,sys,numpy as np
sys.path[:0]=['/home/claude/cir'];import room,seven as V
L,N,D=pickle.load(open('sig.pkl','rb'));DIP=('meanrev','pullback');OFF=DIP+('supertrend','emacross','choch');cut=next(i for i,d in enumerate(D) if d>='2023-01-01')
def s(r):r=np.asarray(r);return dict(n=len(r),win=int(round(100*(r>0).mean())),avg=round(float(r.mean()),3),pf=round(float(r[r>0].sum()/-r[r<0].sum()),2)) if len(r)>20 else dict(n=len(r))
def sh(r):q=s(r);return f"{q['n']:5d} {q.get('win','-')}% {q.get('avg',0):+.3f} pf{q.get('pf','-')}".ljust(28)
def prep(f):
    A=list({(x[1],x[2]):x for x in L if f(x[0])}.values());G=np.array([[r['v'] for r in V.rows(x[6],room.votes(x[5]),x[5],1)[0]] for x in A]);v=np.array([list(room.votes(x[5]).values()) for x in A]);w=room.W;P=np.array([room.BASE+sum(w[a][1-y] for a,y in room.votes(x[5]).items()) for x in A]);return A,G,np.array([x[3] for x in A]),np.array([x[2] for x in A]),P,v
if __name__=='__main__':
    for nm,f in(('MOVE',lambda k:k not in OFF),('DIP',lambda k:k in DIP)):
        A,G,R,T,P,v=prep(f);t=T<cut;print('=====',nm,sh(R[t]),'|',sh(R[~t]))
        for i,(k,n) in enumerate(V.ROWS):
            for w in(1,0,-1):print(k,f'{w:+d}',sh(R[t&(G[:,i]==w)]),'|',sh(R[~t&(G[:,i]==w)]))
        of=np.array([V.sg(x[6]['of'] or 0,.1) for x in A])
        for w in(1,0,-1):print('of',f'{w:+d}',sh(R[t&(of==w)]),'|',sh(R[~t&(of==w)]))
        rr=np.array([x[6]['rr']['1']['r'] if x[6]['rr']['1']['r'] is not None else 99 for x in A])
        for a,b in((0,1),(1,1.5),(1.5,2),(2,3),(3,98),(98,100)):print('rr',a,b,sh(R[t&(rr>=a)&(rr<b)]),'|',sh(R[~t&(rr>=a)&(rr<b)]))
        c=(G>0).sum(1);b=(G<0).sum(1)
        for k in range(0,8):print('passed',k,sh(R[t&(c==k)]),'|',sh(R[~t&(c==k)]))
        for k in range(0,5):print('against',k,sh(R[t&(b==k)]),'|',sh(R[~t&(b==k)]))
        y=P>0
        for k in(3,4,5):print('room chart yes & passed>=',k,sh(R[t&y&(c>=k)]),'|',sh(R[~t&y&(c>=k)]),' less',sh(R[t&y&(c<k)]),'|',sh(R[~t&y&(c<k)]))
