# SIDEWAYS: hedged option selling inside the day (iron condor / fly) chosen by Greeks, only when the market is judged sideways at that minute. Real one-minute premiums, costs taken off.
import numpy as np,bt,pickle,warnings,itertools;warnings.filterwarnings('ignore')
from learn import dt_exp
LOT=dict(NIFTY=65,SENSEX=20)
def carry(X):
    i=np.where(np.isfinite(X),np.arange(X.shape[-1]),0);np.maximum.accumulate(i,-1,out=i);return np.take_along_axis(X,i,-1)
T0=(30,45,60,90,120,150,180,225,270);DZ={.5:0.,.35:.385,.25:.674,.16:.994};WG=(2,3,4,6);EXN=('end','touch','half','x1','x1.5','touch+half')
def build():
    out=[]
    for ix in('NIFTY','SENSEX'):
        q=bt.load(ix);S=q['S'];st=float(q['step']);n=len(S);day=q['day'];K0=q['K0'];C=q['C'];o,h,l,c=bt.bars(S);A=bt.atr(h,l,c);dr=h.max(1)-l.min(1);jj=np.round((S-K0[:,None])/st).astype(int).clip(0,63);aa=np.arange(n)[:,None];mm=np.arange(375)[None];sd=np.nan_to_num(C[aa,0,jj,mm]+C[aa,1,jj,mm])/S;ex=np.array([dt_exp(sd[d]) for d in range(n)])
        for d in range(15,n):
            adr=dr[d-14:d].mean();m1=(h[d-1].max()+l[d-1].min())/2
            for t in T0:
                s0=S[d,t];j=int(round((s0-K0[d])/st))
                if not 12<=j<=51:continue
                sdv=(C[d,0,j,t]+C[d,1,j,t])
                if not np.isfinite(sdv) or sdv<=0:continue
                b=t//5;x=c[d,:b];w=x[max(b-12,0):];eff=abs(w[-1]-w[0])/max(np.abs(np.diff(w)).sum(),1e-9);rng=(h[d,:b].max()-l[d,:b].min())/adr;r60=(h[d,max(b-12,0):b].max()-l[d,max(b-12,0):b].min())/(A[d,b-1]*min(b,12)**.5);inpd=abs(s0-m1)/dr[d-1];drift=abs(s0-S[d,0])/adr;rich=sdv/adr
                sg=sdv/.8          # one standard deviation to expiry, read off the premium itself: carries IV and the time left
                for dl,z in DZ.items():
                    up=int(round((s0+z*sg-K0[d])/st));dn=int(round((s0-z*sg-K0[d])/st))
                    for wg in WG:
                        if dn-wg<0 or up+wg>63:continue
                        L=carry(np.stack([C[d,0,up],C[d,1,dn],C[d,0,up+wg],C[d,1,dn-wg]]).astype(float)[:,t-10:361])[:,11:]
                        if not np.isfinite(L[:,0]).all():continue
                        v=L[0]+L[1]-L[2]-L[3];cr=v[0]
                        if cr<=0:continue
                        mx=wg*st-cr
                        if mx<=0:continue
                        g=cr-v;Y=S[d,t+1:361];KU,KD=K0[d]+up*st,K0[d]+dn*st;tch=((Y>=KU)|(Y<=KD)) if dl<.5 else np.abs(Y-s0)>=cr;hf=g>=.5*cr;H=dict(end=np.zeros(len(g),bool),touch=tch,half=hf,x1=g<=-cr)
                        H['x1.5']=g<=-1.5*cr;H['touch+half']=tch|hf;pn=[]
                        for e in EXN:
                            k=int(H[e].argmax()) if H[e].any() else len(g)-1;k=min(k+1,len(g)-1);cost=.00175*(L[:,0]+L[:,k]).sum()+np.maximum(.05,.0025*L[:,0]).sum()+np.maximum(.05,.0025*L[:,k]).sum();pn.append((g[k]-cost)*LOT[ix]-47.2*4)          # rupees of one lot
                        out.append((ix=='SENSEX',d,t,dl,wg,cr*LOT[ix],mx*LOT[ix],eff,rng,r60,inpd,drift,rich,ex[d],int(day[d][:4]),*pn))
        print(ix,len(out),flush=True)
    np.save('side.npy',np.array(out))
if __name__=='__main__':
    build()
    X=np.load('side.npy');late=X[:,14]>=2025;Q=lambda y:'n%4d avg %+6.0f win %2.0f tot %+8.0f t%5.2f'%(len(y),y.mean(),100*(y>0).mean(),y.sum(),y.mean()/y.std()*len(y)**.5) if len(y)>9 else 'few'
    small=X[:,6]<=5000;row=[];F=[]
    for ef in(9,.3,.2):
        for rg in(9,.7,.5):
            for ip in(9,.5):
                for dr in(9,.25):
                    for rc in(0,.6,1.):F.append((ef,rg,ip,dr,rc))
    for ex in('all','expiry','other'):
        ke=np.ones(len(X),bool) if ex=='all' else X[:,13]==(ex=='expiry')
        for t in T0:
            for dl in DZ:
                for wg in WG:
                    k0=ke&(X[:,2]==t)&(X[:,3]==dl)&(X[:,4]==wg)&small
                    if k0.sum()<60:continue
                    Z=X[k0];lt=Z[:,14]>=2025
                    for f in F:
                        k=(Z[:,7]<f[0])&(Z[:,8]<f[1])&(Z[:,10]<f[2])&(Z[:,11]<f[3])&(Z[:,12]>=f[4]);a=Z[k&~lt];b=Z[k&lt]
                        if len(a)<40 or len(b)<15:continue
                        for i,e in enumerate(EXN):y=a[:,15+i];u=b[:,15+i];row.append((y.mean()/y.std()*len(y)**.5,ex,t,dl,wg,f,e,len(y),y.mean(),(y>0).mean(),len(u),u.mean(),(u>0).mean()))
    row.sort(key=lambda r:-r[0]);pickle.dump(row,open('side_rows.pkl','wb'))
    print('rules',len(row),'earning before 2025',sum(r[8]>0 for r in row),'after',sum(r[11]>0 for r in row),'both',sum(r[8]>0 and r[11]>0 for r in row));T=row[:200];print('best 200 before 2025: share that earned after',np.mean([r[11]>0 for r in T]),'mean after',np.mean([r[11] for r in T]))
    for r in row[:25]:print('t%5.2f %-6s +%3d d%.2f w%d eff<%g rng<%g pd<%g dr<%g rich>%g %-10s | n%4d %+5.0f w%.2f | n%4d %+5.0f w%.2f'%(*r[:5],*r[5],*r[6:]))
