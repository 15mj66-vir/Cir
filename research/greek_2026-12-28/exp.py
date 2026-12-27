import numpy as np,pickle
from win import pick,FORM,EXN,I,NM,SET
W=pickle.load(open('win.pkl','rb'));Q=lambda y:'n%4d win%3.0f%% avg%+6.0f tot%+7.0f worst%6.0f up%5.0f dn%6.0f'%(len(y),100*(y>0).mean(),y.mean(),y.sum(),y.min(),y[y>0].mean(),y[y<0].mean()) if len(y)>4 else 'few'
f=FORM.index(('cr',0,2))
def go(L,ip,ex=1,sd=99,e='end',f=f,mx=1):
    r=[]
    for ix,(day,G,X,V,Z,ML) in W.items():
        m=np.isin(G[:,0],L)&(X[:,I['inPD']]>ip)&(X[:,I['strad']]<sd)&(X[:,I['exp']]==ex)&np.isfinite(V[:,f,EXN.index(e)])&(ML[:,f]<=5000);k=np.where(pick(G[:,1],G[:,2],Z[:,f,EXN.index(e)],m,mx))[0];r+=[(day[int(G[a,1])],ix,V[a,f,EXN.index(e)],ML[a,f],int(G[a,2]),NM[int(G[a,0])],int(G[a,3])) for a in k]
    return sorted(r)
def show(t,r):
    y=lambda c:np.array([x[2] for x in r if c(x)]);print(t);[print('  ',n,Q(y(c))) for n,c in(('-2024 ',lambda x:x[0]<'2025'),('2025- ',lambda x:x[0]>='2025'),('NIFTY old',lambda x:x[1]=='NIFTY' and x[0]<'2025'),('NIFTY new',lambda x:x[1]=='NIFTY' and x[0]>='2025'),('SENSEX old',lambda x:x[1]!='NIFTY' and x[0]<'2025'),('SENSEX new',lambda x:x[1]!='NIFTY' and x[0]>='2025'))]
if __name__=='__main__':
    al=[i for i,n in enumerate(NM)]
    for t,L in SET.items():show('expiry credit spread, '+t,go(L,1.))
    for ip in(.5,):show(f'all far>{ip}',go(al,ip))
    r=go(al,1.);show('trail6',go(al,1.,e='trail6'));show('stop',go(al,1.,e='stop'));print({y:Q(np.array([x[2] for x in r if x[0][:4]==y])) for y in('2022','2023','2024','2025','2026')});print('max loss per lot',np.quantile([x[3] for x in r],[.1,.5,.9]));e=np.cumsum([x[2] for x in r]);print('fall',(np.maximum.accumulate(np.r_[0,e])[1:]-e).max())
