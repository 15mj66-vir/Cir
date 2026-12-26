import sys,pickle,numpy as np;sys.path.insert(0,'/home/claude/cir')
import index50 as X,bt,time
from learn import FN
D=pickle.load(open('learn.pkl','rb'));I={n:i for i,n in enumerate(FN)};fin=pickle.load(open('final_tr.pkl','rb'));t0=time.time()
for ix in D:
    q=bt.load(ix);day,G,R,T,XX,P=D[ix];o,h,l,c=X.bars(q['S']);n=len(day);bad=0;tot=0;miss=[];sel=0;ref=0;W_=[a for a in range(40,n,3)]
    m=lambda k:'comp' if k.startswith('comp') and k.endswith('_t') else 'mom' if k.startswith('mom') else k
    want=set('comp mom orb3 orb6 orb12 pd pull noise bos gapgo'.split())
    for d in W_:
        k=X.Book(*(a[d-35:d+1] for a in(o,h,l,c)));F=X.fire(k,X.EV['th'][ix]);A=sorted((r[0],r[1],r[2],round(r[4],1)) for r in F)
        g=G[G[:,1]==d];Bz=sorted((int(r[2]),int(r[3]),m(bt.NAMES[int(r[0])]),round(r[4],1)) for r in g if m(bt.NAMES[int(r[0])]) in want)
        tot+=len(Bz);a,b=set(A),set(Bz);z=[p for p in a^b if not any(p[:3]==y[:3] and abs(p[3]-y[3])<=.6 for y in (b if p in a else a))];bad+=len(z);miss+=[(str(day[d]),*y,'live' if y in a else 'study') for y in z][:2]
        # the rule on the same signals
        for r in F:
            s=r[1];i=(r[0]+1)*5-1;w=np.where((g[:,2]==r[0])&(g[:,3]==s))[0]
            if len(w):
                f=XX[np.where(G[:,1]==d)[0][w[0]]];kk=k;ok=X.passes(k,q['S'][d,i],s,r[4],r[5],f[I['strad']]) is None;re=f[I['inPD']]>1 and f[I['strad']]<1 and r[4]/r[5]>2 and (s<0 or (f[I['gap']]<.3 and f[I['pday']]<.6));sel+=ok!=re;ref+=1
        # truncated day gives the same early signals: nothing later is read
        if d%30==0:
            b=30;cc=[a[d-35:d+1].copy() for a in(o,h,l,c)]
            for a in cc:a[-1,b+1:]=np.nan
            k2=X.Book(*cc);E=X.fire(k2,X.EV['th'][ix]);assert [r[:3] for r in E]==[r[:3] for r in F if r[0]<=b],(day[d],[r[:3] for r in E],[r[:3] for r in F if r[0]<=b])
    print(ix,'days',len(W_),'signals',tot,'different',bad,miss[:6],'rule differs',sel,'of',ref,round(time.time()-t0))
