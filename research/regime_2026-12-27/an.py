import pickle,json,sys,numpy as np
import fit2,regime as G
from fit2 import st,D,cut,L,N
O=pickle.load(open('reg.pkl','rb'));Dy=np.array([d[:4] for d in D])
# NIFTY's own regime
sys.path[:0]=['/home/claude/cir'];import data as DD
z=DD.daily('^NSEI','12y');nd={d.isoformat():i for i,d in enumerate(z[0])};S=G.series(*(np.asarray(q,float) for q in z[2:5]))
NI=np.full(len(D),-1);k=0
for t,d in enumerate(D):k=nd.get(d,k);NI[t]=k
rm=json.load(open('/home/claude/cir/room.json'))
def base(A,VM,V):
    import room
    Pc=rm['base']+sum(np.array([rm['w'][k][1-v] for v in V[:,i]]) for i,k in enumerate(fit2.AG));n=((V>0).sum(1)+(VM>0).sum(1))>((V<0).sum(1)+(VM<0).sum(1));return (Pc>0)&((VM>0).sum(1)>(VM<0).sum(1))&n
if __name__=='__main__':
  for nm,f in(('MOVE',lambda k:k not in fit2.OFF),('DIP',lambda k:k in fit2.DIP)):
    A,MA,VM,V,R,T,E=fit2.prep(f);tr=T<cut;X=[O[x[1],x[2]] for x in A];g=lambda k:np.array([np.nan if x[k] is None else x[k] for x in X],float);yes=base(A,VM,V) if nm=='MOVE' else V[:,fit2.AG.index('wk')]>0
    print('=====',nm,'all',st(R[tr]),'|',st(R[~tr]),' yes now',st(R[tr&yes]),'|',st(R[~tr&yes]))
    ns,nv=S['st'][NI[T]],S['vs'][NI[T]]
    def show(t,q):print(t.ljust(26),st(R[tr&q]),'|',st(R[~tr&q]),'   in yes:',st(R[tr&q&yes]),'|',st(R[~tr&q&yes]))
    for s in(1,0,-1):
        for v in(0,1,2):show(f'share st{s:+d} vol{v}',(g('st')==s)&(g('vs')==v))
    for s in(1,0,-1):
        for v in(0,1,2):show(f'NIFTY st{s:+d} vol{v}',(ns==s)&(nv==v))
    for k,b in(('ts',(0,30,45,60,75,101)),('db',(-1,-.1,.2,.4,.6,1)),('pc',(-.1,.15,.3,.5,.7,.85,1.01)),('adx',(0,15,20,25,35,99)),('up5',(-99,-3,0,3,6,99)),('ex',(0,.8,.95,1.1,1.3,9)),('atp',(0,2,3,4,5,99)),('age',(0,4,10,20,40,999)),('fw',(-99,-1,0,1,2.5,99))):
        x=g(k)
        for a,c in zip(b[:-1],b[1:]):show(f'{k} {a}..{c}',(x>a)&(x<=c))
    w=g('was');s=g('st')
    for a in(1,0,-1):show(f'fresh up from {a}',(s==1)&(w==a)&(g('age')<=10))
