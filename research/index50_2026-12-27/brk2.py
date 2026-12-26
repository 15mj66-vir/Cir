from brk import *
import brk
PP=[prep(ix,5) for ix in LOT];brk.PP=PP
def full(t,L,cap=5000):
    R=np.concatenate(L);day=np.concatenate([P['day'][r[:,0].astype(int)] for P,r in zip(PP,L)]);y=R[:,2];dd={}
    for d,v in zip(day,y):dd[d]=dd.get(d,0)+v
    K=sorted(dd);v=np.array([dd[k] for k in K]);e=np.cumsum(v);fall=(np.maximum.accumulate(np.r_[0,e])[1:]-e).max();yr={}
    for k in K:yr[k[:4]]=yr.get(k[:4],0)+dd[k]
    run=mr=0
    o=np.argsort(day,kind='stable')
    for q in y[o]:run=run+1 if q<0 else 0;mr=max(mr,run)
    s=np.sort(y)[::-1];l6=day>='2026-08-18'
    print('%-44s n%4d win%3.0f avg%6.0f tot%9.0f fall%8.0f t%5.2f worst%7.0f >cap%3d worstday%7.0f lossrun%3d >10k %3d w/o best10%9.0f | 60d %3d %7.0f |'%(t,len(y),100*(y>0).mean(),y.mean(),y.sum(),fall,v.mean()/v.std()*len(v)**.5,y.min(),(y<-cap).sum(),v.min(),mr,(y>1e4).sum(),s[10:].sum(),l6.sum(),y[l6].sum()),{k:round(x/1e3) for k,x in yr.items()},'N/S',*(int(r[:,2].sum()) for r in L),flush=True)
    return R,day
if __name__=='__main__':
    for mx in(1,2,3,4,8):full(f'dec1 trail6 mx{mx}',[go(P,mx=mx,ctx=1,ex=6) for P in PP])
    for cut in(1.,1.25,1.5,3.):full(f'cut {cut}',[go(P,mx=4,ctx=1,ex=6,cut=cut) for P in PP])
    for dec in(0,1,2):full(f'dec{dec}',[go(P,ctx=1,ex=6,dec=dec) for P in PP])
    for ex in(0,1,7,9,11,8):full(EXI[ex],[go(P,ctx=1,ex=ex) for P in PP])
    # one candle late, and the minute after: does the edge need the very next candle?
    for lag in(1,2,3):
        Q=[]
        for P in PP:
            X=dict(P)
            for k in('cu','cd'):
                Z=np.zeros_like(P[k]);Z[:,:,lag:]=(P[k]&P['dec'][1])[:,:,:-lag];X[k]=Z
            Q.append(go(X,ctx=1,ex=6,dec=0,stop=0))
        full(f'in {lag} candles later',Q)
    # chance: random candles inside the same filter
    rg=np.random.default_rng(1);T=[]
    for _ in range(40):
        t=0
        for P in PP:
            X=dict(P);f=(P['cu'][7]&P['dec'][1]);g=(P['cd'][7]&P['dec'][1]);m=np.array([rg.permutation(P['c'].shape[1]-6)+3 for _ in range(1)])[0];u=rg.random(P['c'].shape)<(f|g).mean();s=np.sign(P['c']-P['o']);X['cu']=np.repeat((u&(s>0))[None],8,0);X['cd']=np.repeat((u&(s<0))[None],8,0);t+=go(X,ctx=1,ex=6,dec=0)[:,2].sum()
        T.append(t)
    print('random candle in the same filter: total median',int(np.median(T)),'best of 40',int(max(T)))
    # ---- what was missed: the biggest one-way leg of every day
    for tag,since in(('5 years','2021'),('60 days','2026-08-18')):
        cat={};Ltot=0;Lcap=0;late=[];early=[]
        for P in PP:
            r=go(P,ctx=1,ex=6);A=P['A'];by={}
            for x in r:by.setdefault(int(x[0]),[]).append(x)
            for d in range(15,len(P['day'])):
                if P['day'][d]<since:continue
                S=P['S'][d];mn=np.minimum.accumulate(S);mxx=np.maximum.accumulate(S);up=S-mn;dn=mxx-S;s=1 if up.max()>=dn.max() else -1;j=int((up if s>0 else dn).argmax());i=int(S[:j+1].argmin() if s>0 else S[:j+1].argmax());leg=abs(S[j]-S[i]);a=A[d,min(i//5+1,74)]
                if leg<6*a:c='छोटा दिन'
                else:
                    Ltot+=leg;t=[x for x in by.get(d,[]) if x[1]==s and x[4]<j and x[5]>i]
                    if t:
                        g=sum(max(0,(S[int(min(x[5],374))]-S[int(x[4])])*s) for x in t);Lcap+=g;c='पकड़ी';late.append((S[int(t[0][4])]-S[i])*s/leg);early.append((S[j]-S[int(min(t[-1][5],374))])*s/leg)
                    else:
                        f=(P['cu'] if s>0 else P['cd'])[7][d]&P['dec'][1][d];b=np.where(f)[0];b=b[(b*5+4>=i)&(b*5+4<j)&(b<64)]
                        if not len(b):c='decision कैंडल नहीं बनी'
                        else:
                            why=set()
                            for z in b:
                                x=S[z*5+4];ot=(x-(P['PH'][d]+P['PL'][d])/2)/max(P['PH'][d]-P['PL'][d],1e-9)*s;q=int(round((np.round(x/P['step'])*P['step']-P['K0'][d])/P['step']));sd=(P['C'][d,0,q,z*5+4]+P['C'][d,1,q,z*5+4])/x*100
                                w='कल के दायरे के अंदर' if not ot>1 else 'premium महँगा' if not sd<1 else 'CALL पहले भागा' if s>0 and not((P['o'][d,0]-P['PC'][d])/P['adr'][d]<.3 and (P['PC'][d]-P['PC2'][d])/P['adr'][d]<.6) else 'दूसरा सौदा खुला था'
                                why.add(w)
                            c=[w for w in('दूसरा सौदा खुला था','CALL पहले भागा','premium महँगा','कल के दायरे के अंदर') if w in why][0]
                cat.setdefault(c,[]).append(leg)
        print('\n',tag,'big legs total points',int(Ltot),'caught in the caught ones',int(Lcap));print({k:(len(v),int(np.sum(v))) for k,v in cat.items()});print('of a caught leg: gone before entry %.0f%%, given up after exit %.0f%%'%(100*np.median(late),100*np.median(early)))
