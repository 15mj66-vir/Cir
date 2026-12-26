import csv,glob,os,pickle,numpy as np
from sim import *
from mb2 import rk,ix,rows,yr
B=sorted(glob.glob('bse/*.csv'));nse=set();NS={}
import zipfile
z_=zipfile.ZipFile('cm/20261224') if os.path.exists('cm/20261224') else zipfile.ZipFile(glob.glob('cm/20261224*')[0])
for r in csv.DictReader(z_.read(z_.namelist()[0]).decode().splitlines()):
    if r['ISIN'][:3] in('INE','IN9') and r['SctySrs'].strip() in('EQ','BE','BZ','SM','ST','SZ'):NS[r['TckrSymb'].strip()]=(r['ISIN'],r['FinInstrmNm'],float(r['TtlTrfVal']))
nis={v[0] for v in NS.values()};P={};days=[b[4:12] for b in B];nb_=len(B)
for t,b in enumerate(B):
    for r in csv.DictReader(open(b,encoding='latin1')):
        if r['ISIN'][:3] in('INE','IN9') and r['FinInstrmTp']=='STK' and r['ISIN'] not in nis:
            k=r['FinInstrmId'];p=P.setdefault(k,dict(c=np.full(nb_,np.nan),h=np.full(nb_,np.nan),t=np.zeros(nb_)));p['c'][t]=float(r['ClsPric'] or 'nan');p['h'][t]=float(r['HghPric'] or 'nan');p['t'][t]=float(r['TtlTrfVal'] or 0);p['pc']=float(r['PrvsClsgPric'] or 0);p['n']=(r['TckrSymb'].strip(),r['FinInstrmNm'],r['SctySrs'].strip(),r['ISIN']);p['last']=t
live=[k for k,p in P.items() if p['last']>=nb_-10]
print('NSE shares traded 24 Dec',len(NS),'BSE-only alive',len(live),'total',len(NS)+len(live))
R=[]
hi=np.maximum.accumulate(np.where(np.isnan(H),-1,H),1)[:,-1];t=T-1;CFx=C.copy()
for q in range(max(0,T-600),T):CFx[:,q]=np.where(np.isnan(CFx[:,q]),CFx[:,q-1],CFx[:,q])
names={str(s):i for i,s in enumerate(S)};cnt=dict(hist=0,liq=0)
def feats(c,hh,to,e200,e200p):
    n=len(c);g=lambda k:c[-1]/c[-1-k]-1;l=np.diff(np.log(c[-254:]));vol=l[-253:].std()*15.87;g121=c[-22]/c[-253]-1
    return dict(g126=g(126),g12_1=g121,g252=g(252),vol=vol,s200=c[-1]/e200-1,sl=e200/e200p-1,ath=c[-1]/hh-1,pos12=np.mean([c[-1-21*k]>c[-22-21*k] for k in range(12)]),to=to,rv=g(252)/max(vol,.05),c=c[-1])
for s,(isin,nm,_) in NS.items():
    i=names.get(s)
    if i is None or np.isnan(C[i,t]) or np.isnan(CFx[i,t-252]) :continue
    cnt['hist']+=1
    if np.isnan(X[K['e200']][i,t]) or np.isnan(X[K['e200']][i,t-60]) or C[i,t]<=20 or X[K['to']][i,t]<=2e7:continue
    cnt['liq']+=1;R.append(dict(feats(CFx[i,t-300:t+1].astype(float),hi[i],float(X[K['to']][i,t]),float(X[K['e200']][i,t]),float(X[K['e200']][i,t-60])),s=s,n=nm,ex='NSE',isin=isin))
bh=0
for k in live:
    p=P[k];c=p['c'].copy();h=p['h'].copy();v=np.where(~np.isnan(c))[0]
    if len(v)<300 or v[-1]<nb_-3:continue
    for a_,b_ in zip(v[:-1],v[1:]):
        q=c[b_]/c[a_]
        if q<.70:c[:b_]*=q;h[:b_]*=q
    for u in range(1,nb_):
        if np.isnan(c[u]):c[u]=c[u-1]
    if np.isnan(c[nb_-301]):continue
    bh+=1;to=p['t'][-60:].mean()
    if c[-1]<=20 or to<=2e7:continue
    e=c[~np.isnan(c)][0];E_=[]
    for x_ in c[~np.isnan(c)]:e+=2/201*(x_-e);E_.append(e)
    R.append(dict(feats(c,np.nanmax(h),to,E_[-1],E_[-61]),s=p['n'][0],n=p['n'][1],ex='BSE',isin=p['n'][3]))
print(cnt,'BSE with a year of history',bh,'scored',len(R),'of which BSE',sum(r['ex']=='BSE' for r in R))
a=lambda n:np.array([r[n] for r in R]);st=(rk(a('g126'))+rk(a('g12_1'))+rk(a('rv')))/3
up=(a('s200')>0)&(a('sl')>0);ath=a('ath')>-.15;calm=a('vol')<np.nanmedian(a('vol'));print('uptrend',up.sum(),'near high',(up&ath).sum(),'strong',(up&ath&(st>.7)).sum(),'calm',(up&ath&(st>.7)&calm).sum())
for r,x_ in zip(R,st):r['st']=float(x_)
L=[r for r,m in zip(R,up&ath&(st>.7)&calm) if m];L.sort(key=lambda r:-r['st']);pickle.dump(dict(R=R,L=L,cnt=[len(NS),len(live),cnt,bh]),open('now.pkl','wb'))
for r in L:print(r['s'],r['ex'],r['n'][:28],round(r['c'],1),f"6m {100*r['g126']:.0f} 12m {100*r['g252']:.0f} vol {100*r['vol']:.0f} hi {100*r['ath']:.0f} to {r['to']/1e7:.0f}cr st {r['st']:.2f}")
