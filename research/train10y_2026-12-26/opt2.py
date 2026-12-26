import pickle,numpy as np,datetime as dt,sys,warnings;warnings.filterwarnings('ignore')
W='/home/claude/w/';Z=pickle.load(open(W+'ixopt.pkl','rb'));M=np.load(W+'mk.npy');DS=[str(x) for x in np.load(W+'pan.npz')['d']];T=len(DS);DD=[dt.date(int(d[:4]),int(d[4:6]),int(d[6:])) for d in DS];yr=np.array([d.year for d in DD])
IXL=dict(NIFTY=(M[3],65,50),BANKNIFTY=(M[5],30,100))
def ema(v,p):
    e=np.empty(len(v));e[0]=v[0]
    for t in range(1,len(v)):e[t]=e[t-1]+2/(p+1)*(v[t]-e[t-1])
    return e
def stage(v):
    v=np.nan_to_num(v,nan=v[~np.isnan(v)][0]);a,b=ema(v,50),ema(v,200);return np.where(v>a,np.where(a>b,0,3),np.where(a>b,1,2)),v,ema(v,20)
SL=lambda p:max(.1,.015*p)
def px(ch,K,cp):return ch.get((K,cp))
def build(nm,S,A,ks,EM,w):
    n=lambda x:min(ks,key=lambda k:abs(k-x))
    a=n(S)
    L=dict(ic=[(-1,1,S+EM),(1,1,S+EM+w),(-1,-1,S-EM),(1,-1,S-EM-w)],ic15=[(-1,1,S+1.5*EM),(1,1,S+1.5*EM+w),(-1,-1,S-1.5*EM),(1,-1,S-1.5*EM-w)],fly=[(-1,1,a),(-1,-1,a),(1,1,S+EM),(1,-1,S-EM)],bullput=[(-1,-1,S-.5*EM),(1,-1,S-.5*EM-w)],bearcall=[(-1,1,S+.5*EM),(1,1,S+.5*EM+w)],bullcall=[(1,1,a),(-1,1,S+EM)],bearput=[(1,-1,a),(-1,-1,S-EM)],call=[(1,1,a)],put=[(1,-1,a)],straddle=[(1,1,a),(1,-1,a)],strangle=[(1,1,S+.5*EM),(1,-1,S-.5*EM)],nstraddle=[(-1,1,a),(-1,-1,a)],nstrangle=[(-1,1,S+EM),(-1,-1,S-EM)])[nm]
    r=[(q,cp,n(k)) for q,cp,k in L]
    if len({(k,cp) for _,cp,k in r})<len(r):return None
    return r
NAMES='ic ic15 fly bullput bearcall bullcall bearput call put straddle strangle nstraddle nstrangle'.split()
def run(ix,nm,lo,hi,tp,sl,every=1):
    v,lot,_=IXL[ix];out=[];t=250;
    while t<T-1:
        ch0=Z[t].get(ix,{});es=[e for e in sorted(ch0) if lo<=(dt.date.fromisoformat(e)-DD[t]).days<=hi]
        nx=t+every
        if es and v[t]==v[t]:
            e=es[0];C=ch0[e];S=v[t];ks=sorted({k for k,_ in C});at=min(ks,key=lambda k:abs(k-S))
            if (at,1) in C and (at,-1) in C and len(ks)>8:
                EM=C[at,1]+C[at,-1];LG=build(nm,S,0,ks,EM,max(EM*.5,.004*S))
                if LG and all((k,cp) in C for _,cp,k in LG) and all(abs(k-S)<.12*S for _,_,k in LG):
                    fee=lambda P,n:n*47.2/lot+.0015*sum(P)
                    P=[C[k,cp] for _,cp,k in LG];ent=sum(q*(p+q*SL(p)) for (q,_,_),p in zip(LG,P));f0=fee(P,len(P))
                    pay=lambda s:sum(q*max(0,(s-k)*cp) for q,cp,k in LG);g=[pay(x) for x in [0]+[k for _,_,k in LG]+[2*S]];ml=ent-min(g)+f0*2
                    if nm in('nstraddle','nstrangle'):ml=.12*S
                    cr=-ent
                    if ml>0 and (ent>0 or cr>0):
                        u=t+1;res=None;ed=dt.date.fromisoformat(e)
                        while u<T:
                            if DD[u]>=ed:
                                w=u if DD[u]==ed else u-1;res=pay(v[w])-ent-f0;break
                            c=Z[u].get(ix,{}).get(e,{})
                            if all((k,cp) in c for _,cp,k in LG):
                                Q=[c[k,cp] for _,cp,k in LG];val=sum(q*(p-q*SL(p)) for (q,_,_),p in zip(LG,Q));pn=val-ent-f0-fee(Q,len(Q));base=cr if cr>0 else ent
                                if pn>=tp*base or pn<=-sl*base or (ed-DD[u]).days<=1 and hi>10:res=pn;break
                            u+=1
                        if res is not None:out.append((t,u,res/ml,res*lot,ml*lot));nx=max(nx,u)
        t=nx
    return np.array(out)
if __name__=='__main__':
    for ix in IXL:
        ST,v,e20=stage(IXL[ix][0]);IXL[ix]=(v,)+IXL[ix][1:]
        for lo,hi in((2,8),(9,16),(20,40)):
            for nm in NAMES:
                B=None
                for tp,sl in((9,9),(.5,1.),(.5,2.),(1.,.5),(2.,.5)):
                    r=run(ix,nm,lo,hi,tp,sl)
                    if len(r)<60:continue
                    tr=yr[r[:,0].astype(int)]<=2021
                    if B is None or r[tr,2].mean()>B[1]:B=((tp,sl),r[tr,2].mean(),r)
                if B is None:continue
                r=B[2];y=yr[r[:,0].astype(int)];te=y>2021;x=r[te,2];s=ST[r[:,0].astype(int)]
                print(f"{ix[:5]} {lo}-{hi} {nm:9s} {B[0]} n={len(r)} train {B[1]:+.3f} test {x.mean():+.3f} win {100*(x>0).mean():.0f}% pf {x[x>0].sum()/max(1e-9,-x[x<0].sum()):.2f} | stages",*[f"{r[s==k,2].mean():+.2f}" if (s==k).sum()>9 else '-' for k in range(4)],'|',f"maxloss~{np.median(r[:,4]):.0f}",flush=True)
