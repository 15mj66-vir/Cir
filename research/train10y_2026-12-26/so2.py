from wf import *
import datetime as dt,pickle
z=np.load(W+'so.npz');SI,SE,SK,SP,ST_,SC,SV,SLT=[z[k] for k in 'i e K cp t c v lot'.split()]
ep=dt.date(1970,1,1);DAYN=np.array([(dt.date(int(d[:4]),int(d[4:6]),int(d[6:]))-ep).days for d in DS])
# contract table: runs of equal (i,e,K,cp)
ch=np.r_[True,(SI[1:]!=SI[:-1])|(SE[1:]!=SE[:-1])|(SK[1:]!=SK[:-1])|(SP[1:]!=SP[:-1])];b0=np.where(ch)[0];b1=np.r_[b0[1:],len(SI)];key=SI[b0].astype(np.int64)*100000+SE[b0]
kb=np.r_[True,key[1:]!=key[:-1]];g0=np.where(kb)[0];g1=np.r_[g0[1:],len(key)];G={int(key[a]):(a,b) for a,b in zip(g0,g1)}
EXP={}
for k in G:EXP.setdefault(k//100000,[]).append(k%100000)
for v in EXP.values():v.sort()
SPR=.015
def chain(i,t):
    es=[e for e in EXP.get(i,[]) if 8<=e-DAYN[t]<=45]
    for e in es[:1]:
        a,b=G[i*100000+e];C={}
        for c in range(a,b):
            p=b0[c]+np.searchsorted(ST_[b0[c]:b1[c]],t)
            if p<b1[c] and ST_[p]==t and SV[p]>=20:C[float(SK[p]),int(SP[p])]=(float(SC[p]),c,float(SLT[p]))
        return e,C
    return None,{}
def path(c,t,n):
    a,b=b0[c],b1[c];p=a+np.searchsorted(ST_[a:b],t+1);return {int(ST_[q]):float(SC[q]) for q in range(p,min(b,p+n))}
def forms(C,S,di,lot):
    fee=94.4;out={};B=sorted(K for K,cp in C if cp==di and abs(K/S-1)<.08);b=None;m=None
    for K in B:
        for K2 in B:
            w=(K2-K)*di
            if not .003*S<=w<=.06*S:continue
            x,y=C[K,di][0],C[K2,di][0];net=x*(1+SPR)-y*(1-SPR);ml=net*lot+fee;mg=(w-net)*lot-fee
            if net<=0 or mg<=0:continue
            if mg>=2*ml:
                q=(round(abs(K-S)/S,3),-mg/ml,K,K2,net,ml,mg)
                if b is None or q[:2]<b[:2]:b=q
            o=(S-K)*di/S
            if w>=.015*S and w<=.05*S and .01<=o<=.04 and .7<=mg/ml<=1.3:
                q=(abs(mg/ml-1),w,K,K2,net,ml,mg)
                if m is None or q[:2]<m[:2]:m=q
    if b:out['buy']=b[2:]
    if m:out['itm']=m[2:]
    cp=-di;Ks=sorted(K for K,x in C if x==cp and abs(K/S-1)<.14);s=None
    for K in Ks:
        o=(S-K)*di/S
        if o<-.004:continue
        for K2 in Ks:
            w=(K-K2)*di
            if not .008*S<=w<=.05*S:continue
            x,y=C[K,cp][0],C[K2,cp][0];cr=x*(1-SPR)-y*(1+SPR);mg=cr*lot-fee;ml=(w-cr)*lot+fee
            if cr<=0 or mg<=0 or ml<=0 or mg/ml<.2:continue
            q=(round(abs(o-.03),3),abs(w/S-.02),K,K2,cr,ml,mg)
            if s is None or q[:2]<s[:2]:s=q
    if s:out['sell']=s[2:]
    if B:
        K=min(B,key=lambda k:abs(k-S));x=C[K,di][0]
        if abs(K/S-1)<.015:out['naked']=(K,K,x*(1+SPR),x*(1+SPR)*lot+47.2,9e9)
    return out
LV={}
def lvl(q,d,i,t):
    k=KY[q];n={'CB':('bh','bl'),'B20':('hh20','ll20'),'BD':('hh20','ll20'),'B55':('hh55','ll55'),'B250':('hh250','ll250'),'FAKE':('ll20','hh20'),'MOM6':('hh20','ll20')}.get(k)
    return float(X[K[n[0] if d>0 else n[1]]][i,t]) if n else float(C[i,t]-d*1.*a[i,t])
if __name__=='__main__':
    globals()["K"]=K;m=fno[I,J]&(J>250)&(J<T-12);ids=np.where(m)[0];ids=ids[np.lexsort((I[ids],J[ids]))];print(len(ids));out=[];memo={};lt=-1
    # RT/BD as the app defines them come from B20-like conditions; BD = close under the 20-day low with volume, no trend condition
    seen={}
    for n_,x in enumerate(ids):
        i,t,d,q=int(I[x]),int(J[x]),int(D[x]),int(Q[x])
        if q==KY.index('RAND') and n_%3:continue
        if t-seen.get((i,d,q),-9)<4:continue
        seen[i,d,q]=t
        if t!=lt:memo={};lt=t
        if i not in memo:memo[i]=chain(i,t)
        e,Ch=memo[i]
        if len(Ch)<8:continue
        Sx=FF[3,i,t];lot=np.nanmedian([v[2] for v in Ch.values()])
        if not lot>0 or Sx!=Sx:continue
        lv=lvl(q,d,i,t);at=float(a[i,t])
        for fm,(K1,K2,net,ml,mg) in forms(Ch,Sx,d,lot).items():
            cp=d if fm!='sell' else -d;p1=path(Ch[K1,cp][1],t,45);p2=p1 if fm=='naked' else path(Ch[K2,cp][1],t,45);rr=mg/ml if mg<1e9 else 3.;top=0;g=None
            for u in sorted(set(p1)&set(p2)):
                left=e-DAYN[u]
                if left<0:break
                v=p1[u]*(1-SPR)-net if fm=='naked' else p1[u]*(1-SPR)-p2[u]*(1+SPR)-net if fm!='sell' else net-p1[u]*(1+SPR)+p2[u]*(1-SPR)
                g=max((v*lot-47.2*(1 if fm!='naked' else .5))/ml,-1.05);top=max(top,g)
                brk=(C[i,u]-lv)*d/at<-1. if C[i,u]==C[i,u] else False
                if left<=1 or g>=.85*rr or rr>=1.5 and top>.6 and g<.6*top or brk:break
            if g is not None:out.append((x,q,d,'buy itm sell naked'.split().index(fm),t,u,g,ml,rr,i))
    R2=np.array(out);np.save(W+'so_res.npy',R2);print(len(R2))
