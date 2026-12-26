import zipfile,io,os,glob,numpy as np,pandas as pd,multiprocessing as mp,pickle
W='/home/claude/w/'
def rd(p,**k):
    z=zipfile.ZipFile(p);return pd.read_csv(io.BytesIO(z.read(z.namelist()[0])),low_memory=False,**k)
def one(d):
    out=W+'day/'+d
    if os.path.exists(out):return 1
    try:c=rd(W+'cm/'+d);f=rd(W+'fo/'+d)
    except Exception as e:return f'{d} {e!r}'[:100]
    c.columns=[x.strip() for x in c.columns];f.columns=[x.strip() for x in f.columns]
    if 'TckrSymb' in c:
        c=c[c.SctySrs.astype(str).str.strip().isin(['EQ','BE'])];C=c[['TckrSymb','ISIN','OpnPric','HghPric','LwPric','ClsPric','PrvsClsgPric','TtlTradgVol','TtlTrfVal']].copy()
        F=f[['TckrSymb','XpryDt','StrkPric','OptnTp','OpnPric','HghPric','LwPric','ClsPric','OpnIntrst','TtlTradgVol','NewBrdLotQty']].copy();fut=f.FinInstrmTp.isin(['STF','IDF']);F.columns=['s','e','K','cp','o','h','l','c','oi','v','lot'];F['e']=pd.to_datetime(F.e);F['cp']=np.where(fut,0,np.where(F.cp=='CE',1,-1));F['v']=F.v/F.lot.clip(lower=1)
    else:
        c=c[c.SERIES.astype(str).str.strip().isin(['EQ','BE'])];C=c[['SYMBOL','ISIN','OPEN','HIGH','LOW','CLOSE','PREVCLOSE','TOTTRDQTY','TOTTRDVAL']].copy()
        f=f[f.INSTRUMENT.isin(['FUTSTK','FUTIDX','OPTSTK','OPTIDX'])];fut=f.INSTRUMENT.str.startswith('FUT');px=f[['OPEN','HIGH','LOW','CLOSE']].mean(axis=1)+np.where(fut,0,f.STRIKE_PR)
        F=f[['SYMBOL','EXPIRY_DT','STRIKE_PR','OPTION_TYP','OPEN','HIGH','LOW','CLOSE','OPEN_INT','CONTRACTS']].copy();F.columns=['s','e','K','cp','o','h','l','c','oi','v'];u={x:pd.to_datetime(x,format='mixed',dayfirst=True) for x in F.e.unique()};F['e']=F.e.map(u);F['cp']=np.where(fut,0,np.where(F.cp.astype(str).str.startswith('C'),1,-1));F['lot']=np.where(f.CONTRACTS>0,f.VAL_INLAKH*1e5/(f.CONTRACTS.clip(lower=1)*px.clip(lower=.01)),np.nan)
    C.columns=['s','isin','o','h','l','c','pc','v','t'];C['s']=C.s.astype(str).str.strip();F['s']=F.s.astype(str).str.strip();C=C[(C.t>1e6)&(C.c>0)].drop_duplicates('s')
    F=F[F.v>0];F['dte']=(F.e-pd.Timestamp(d)).dt.days;fu=F[(F.cp==0)&(F.dte>=0)].sort_values('dte');u=fu.groupby('s').c.first();O=F[(F.cp!=0)&(F.dte.between(0,50))].copy();O['S']=O.s.map(u);O=O[((O.K/O.S-1).abs()<.13)]
    pickle.dump(dict(C=C,F=fu[fu.dte<100],O=O.drop(columns=['S'])),open(out+'.t','wb'),4);os.rename(out+'.t',out);return 1
if __name__=='__main__':
    ds=sorted(os.path.basename(p) for p in glob.glob(W+'cm/*') if not p.endswith('.t'))
    with mp.Pool(2) as P:
        for i,r in enumerate(P.imap_unordered(one,ds,8)):
            if r!=1:print(r,flush=True)
            if i%300==0:print(i,flush=True)
    print('done')
