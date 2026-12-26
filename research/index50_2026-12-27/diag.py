from last import *
import pickle
RISK=3000
def base():
    """the study's entries, with everything needed to replay them"""
    L=[]
    for ix in D:
        day,G,R,T,X,P=D[ix];q=Q[ix];st=float(q['step']);k=(X[:,I['inPD']]>1)&(X[:,I['strad']]<1)&(X[:,I['dist']]>2)&np.isin(G[:,0],T_)&((G[:,3]<0)|((X[:,I['gap']]<.3)&(X[:,I['pday']]<.6)));k=np.where(k)[0];k=k[np.lexsort((G[k,0],G[k,2],G[k,1]))];L.append((ix,day,G,q,st,k))
    return L
BB=base()
def run(trail=5.,stopm=1.,itm=2,cut=1.,delay=0,pull=0.,be=None,target=None,pyr=None,lock=None,end=360,mx=2,risk=RISK,detail=0,sel=None):
    out=[]
    for ix,day,G,q,st,ks in BB:
        ld=-1
        for a in ks:
            _,d,b,s,dist,A=G[a];d,b,s=int(d),int(b),int(s);dist=dist*stopm
            if d!=ld:ld=d;free=0;n=0
            m0=(b+1)*5+delay
            if m0<free or n>=mx or m0>=355:continue
            if sel and not sel(str(day[d])):continue
            S=q['S'][d];x0=S[m0-1]
            if pull:          # wait up to 30 minutes for a give-back of pull*A
                w=np.where((S[m0:m0+30]-(x0-s*pull*A))*s<=0)[0]
                if not len(w):continue
                m0=m0+int(w[0])+1;x0=S[m0-1]
                if m0>=355:continue
            K=np.round(x0/st)*st-s*itm*st;j=int(round((K-q['K0'][d])/st));cp=0 if s>0 else 1
            if not 0<=j<64:continue
            p=carry(q['C'][d,cp,j].astype(float));o=q['O'][d,cp,j].astype(float);p=np.fmax(p,np.maximum((S-K)*s,0));e=o[m0] if np.isfinite(o[m0]) else p[m0-1]
            if not np.isfinite(e) or e<3:continue
            f=max(.05,.0025*e);e2=e+f;dl={4:.8,3:.73,2:.65,1:.58,0:.5,-2:.35}[itm];per=min(dl*dist,e)+f*2+.0035*e;N=int(risk/(per*LOT[ix]+47.2/3))
            if N<1:continue
            stp=x0-s*dist;top=x0;m=m0;add=[];hit=0
            while m<end:
                y=S[m];top=max(top,y) if s>0 else min(top,y);g=(top-x0)*s
                if (y-stp)*s<=0:hit=1;break
                if cut and p[m]-e2<=-cut*per and not add:hit=2;break
                if target and (y-x0)*s>=target*dist:hit=3;break
                if trail:v=top-s*trail*A;stp=max(stp,v) if s>0 else min(stp,v)
                if be and g>=be*dist:stp=max(stp,x0) if s>0 else min(stp,x0)
                if lock and g>=lock[0]*dist:v=x0+s*lock[1]*g;stp=max(stp,v) if s>0 else min(stp,v)
                if pyr and len(add)<pyr[1] and g>=pyr[0]*dist*(len(add)+1) and m<end-20:
                    z=o[m+1] if np.isfinite(o[m+1]) else p[m];add.append(z+max(.05,.0025*z));v=x0+s*(len(add)-1)*pyr[0]*dist;stp=max(stp,v) if s>0 else min(stp,v)
                m+=1
            z=min(m+1,374) if m<end else end;x=o[z] if np.isfinite(o[z]) else p[z];x2=x-max(.05,.0025*x);qty=N*LOT[ix];pnl=(x2-e2)*qty-.00175*(e+x)*qty-47.2
            for u in add:pnl+=(x2-u)*qty-.00175*(u+x)*qty-47.2
            free=z;n+=1;mf=p[m0:360].max();best=int(p[m0:360].argmax());row=(str(day[d]),ix,s,pnl)
            if detail:held=p[m0:z+1];row+=((held.max()-e2)*qty,(mf-e2)*qty,(e2-held.min())*qty,qty*e2,z-m0,hit,int(m0),N,best,(top-x0)*s/dist)
            out.append(row)
    return out
def r(o,t):
    y=np.array([x[3] for x in o]);l=np.array([x[0]>='2025' for x in o]);dd={}
    for x in o:dd[x[0]]=dd.get(x[0],0)+x[3]
    e=np.cumsum([dd[k] for k in sorted(dd)]);fall=(np.maximum.accumulate(np.r_[0,e])[1:]-e).max();v=np.array(list(dd.values()));print('%-26s n%4d win%3.0f avg%6.0f  before%6.0f  since%6.0f  total%8.0f fall%7.0f t%5.2f best%7.0f'%(t,len(y),100*(y>0).mean(),y.mean(),y[~l].mean(),y[l].mean(),y.sum(),fall,v.mean()/v.std()*len(v)**.5,y.max()))
if __name__=='__main__':
    o=run(detail=1);r(o,'as it is');Z=[x for x in o if x[0]>='2026-08-18'];print('last 60 days, each trade: day idx side | result | best while held | best till 3:15 | worst | money in | minutes | out | lots')
    for x in Z:print(x[0],x[1][:2],'CALL' if x[2]>0 else 'PUT ','%7.0f %7.0f %7.0f %7.0f %8.0f %4d %s %d'%(x[3],x[4],x[5],-x[6],x[7],x[8],('time','stop','loss','target')[x[9]],x[11]))
    for t,W in(('60 days',Z),('all',o)):
        a=np.array([x[3:9] for x in W],float);w=a[:,0]>0;print(t,'sum',a[:,0].sum().round(),'best-while-held sum',a[:,1].sum().round(),'perfect exit sum',a[:,2].sum().round(),'| winners took %.0f%% of their best'%(100*a[w,0].sum()/a[w,1].sum()),'| losers that had been up >1R: %d of %d'%((a[~w,1]>RISK).sum(),(~w).sum()),'losers never up .3R: %d'%((a[~w,1]<.3*RISK).sum()),'median money in',np.median(a[:,4]).round(),'perfect exit >10000: %d of %d'%((a[:,2]>10000).sum(),len(a)))
    # were stopped trades right later
    L=[x for x in o if x[3]<0];print('losers whose option later passed +1R of entry:',sum(x[5]>RISK for x in L),'of',len(L))
