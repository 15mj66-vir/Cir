"""NIFTY weekly and monthly pairs, condors, butterflies, straddles with wings, whose largest loss with today's lot (65) is Rs 2,000 or less. NSE closing premiums, Jul 2024 - Dec 2026. Rules fixed beforehand: pass = win>50%, average>0 in each of three periods, n>=100."""
import pickle,glob,os,numpy as np,datetime as dt,collections,sys
sys.path.insert(0,'/home/claude/cir'); import quant as Q
P=sorted(glob.glob('nf/*.pkl')); DAY=[os.path.basename(p)[:10] for p in P]; Z=[pickle.load(open(p,'rb')) for p in P]; LOT=65
S=[]
for d,z in zip(DAY,Z):
    e=sorted(z[2])[-1 if len(z[2])<2 else 1]; C=z[2][e]; K=[k for k,c in C if c==1 and (k,-1) in C]; k=min(K,key=lambda k:abs(C[k,1][3]-C[k,-1][3])); S.append(z[0] or k+C[k,1][3]-C[k,-1][3])
S=np.array(S); e20=Q.ema(S,20); e50=Q.ema(S,50); REG=np.where((S>e20)&(e20>e50),1,np.where((S<e20)&(e20<e50),-1,0)); dl=lambda a,b:(dt.date.fromisoformat(b)-dt.date.fromisoformat(a)).days
rng=np.array([ (S[max(0,i-5):i+1].max()-S[max(0,i-5):i+1].min())/S[i] for i in range(len(S))]); r1=np.r_[0,np.diff(S)/S[:-1]]
SLP=lambda p:max(.15,.006*p); FEE=lambda L,pr:20*2*1.18*len(L)+.0012*LOT*pr
R=[]
def close(j,e,L):
    x=Z[j][2].get(e)
    if not x: return None
    v=0
    for q,cp,K in L:
        y=x.get((K,cp))
        if not y: return None
        v+=q*(y[3]-q*SLP(y[3]))
    return v
for i in range(50,len(DAY)-1):
    d=DAY[i]; s=S[i]
    for e in sorted(Z[i][2])[:3]:
        n=dl(d,e)
        if not 1<=n<=30: continue
        C=Z[i][2][e]; px=lambda K,cp:C.get((K,cp),(0,0,0,0,0,0))[3] if C.get((K,cp),(0,)*6)[4]>200 else 0
        at=round(s/50)*50; cand=[]
        for cp in (1,-1):
            for off in range(-4,9):
                for w in (50,100,150,200):
                    K=at+cp*50*off; K2=K+cp*w
                    if px(K,cp) and px(K2,cp): cand.append((f"buy{'C' if cp>0 else 'P'}",off,w,[(1,cp,K),(-1,cp,K2)],cp)); cand.append((f"sell{'C' if cp>0 else 'P'}",off,w,[(-1,cp,K),(1,cp,K2)],-cp))
        for off in range(0,9):
            for w in (50,100,150):
                a,b=at+50*off,at-50*off; L=[(a,1),(a+w,1),(b,-1),(b-w,-1)]
                if all(px(*x) for x in L): cand.append(("condor" if off else "fly",off,w,[(-1,1,a),(1,1,a+w),(-1,-1,b),(1,-1,b-w)],0)); cand.append(("strangleW" if off else "straddleW",off,w,[(1,1,a),(-1,1,a+w),(1,-1,b),(-1,-1,b-w)],0))
        for nm,off,w,L,di in cand:
            net=sum(q*(px(K,cp)+q*SLP(px(K,cp))) for q,cp,K in L); pr=sum(px(K,cp) for q,cp,K in L); fee=FEE(L,2*pr); ml=(net if net>0 else w+net)*LOT+fee; mg=((w-net) if net>0 else -net)*LOT-fee
            if nm.endswith('W'): ml=net*LOT+fee; mg=(w-net)*LOT-fee
            if not 300<ml<=2000 or mg<150: continue
            res=None
            for j in range(i+1,len(DAY)):
                left=dl(DAY[j],e)
                if left<0: break
                v=close(j,e,L)
                if v is None: continue
                g=(v-net)*LOT-fee; res=(g,j)
                if g>=.85*mg or left<=(0 if n<=3 else 1): break
            if res: R.append((i,nm,off,w,n,di,int(REG[i]),min(res[0],mg)/ml if res[0]>0 else max(res[0],-ml)/ml,mg/ml,ml,rng[i],r1[i]))
pickle.dump((DAY,R),open('nf2k.pkl','wb')); print(len(DAY),len(R),collections.Counter(r[1] for r in R))
A=np.array([[DAY[r[0]]>='2025-05',DAY[r[0]]>='2026-01',r[2],r[3],r[4],r[5],r[6],r[7],r[8],r[9],r[0]] for r in R],float); per=(A[:,0]+A[:,1]).astype(int); nm=np.array([r[1] for r in R]); O=[]
for k in sorted(set(nm)):
    for reg in (None,1,0,-1):
        for a,b in ((1,3),(4,7),(8,30)):
            for lo,hi in ((.15,.5),(.5,1),(1,2),(2,9)):
                m=(nm==k)&(A[:,4]>=a)&(A[:,4]<=b)&(A[:,8]>=lo)&(A[:,8]<hi)
                if reg is not None: m&=A[:,6]==reg
                if m.sum()<100: continue
                x=A[m,7]; z=[x[per[m]==t] for t in (0,1,2)]
                if min(map(len,z))<15: continue
                D=collections.defaultdict(list); [D[t].append(v) for t,v in zip(A[m,10],x)]; y=np.array([np.mean(v) for v in D.values()]); O.append(((x>0).mean(),x.mean(),y.mean()/y.std()*len(y)**.5,k,reg,(a,b),(lo,hi),m.sum(),len(y),[round(u.mean(),2) for u in z]))
print(len(O),"cells tested"); G=[o for o in O if o[0]>.5 and min(o[9])>0]; print("PASS",len(G))
for o in sorted(G,key=lambda o:-o[2])[:15]: print("win %.0f avg %+.3f t %.1f"%(100*o[0],o[1],o[2]),*o[3:])
print("best by t anyway"); 
for o in sorted(O,key=lambda o:-o[2])[:12]: print("win %.0f avg %+.3f t %.1f"%(100*o[0],o[1],o[2]),*o[3:])
