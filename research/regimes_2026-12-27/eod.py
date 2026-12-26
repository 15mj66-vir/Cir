import pandas as pd,numpy as np
R=pd.read_pickle('exall.pkl');R=R[(R.s.isin(['NIFTY','SENSEX','BANKNIFTY']))].copy()
R['m1']=R.h/R.o.clip(lower=.05);R['m2']=R.c/R.l.clip(lower=.05);R['y']=R.d.str[:4]
G=R[(R.l>=2)&(R.v>2000)];H=R[(R.o>=2)&(R.v>2000)]
A=pd.concat([H.assign(m=H.m1,a=H.o,b=H.h,w='खुलने से सबसे ऊपर'),G.assign(m=G.m2,a=G.l,b=G.c,w='सबसे नीचे से बंद तक')]);A=A.loc[A.reset_index().groupby(['s','d']).m.idxmax().values] if False else A.sort_values('m',ascending=False).drop_duplicates(['s','d'])
for s in('NIFTY','SENSEX','BANKNIFTY'):
    a=A[A.s==s];print(s,len(a),'days; median',round(a.m.median(),1),{k:int((a.m>=k).sum()) for k in(3,5,10,20,50)});print(a.groupby('y').m.agg(['size',lambda x:(x>=5).sum(),lambda x:(x>=10).sum(),'max']).round(1).to_string());print(a.head(15)[['d','K','t','a','b','m','w','v']].to_string())
# buying the straddle at the open of every expiry, holding to the close: nearest strike by call=put price
T=[]
for (s,d),g in R.groupby(['s','d']):
    p=g.pivot_table(index='K',columns='t',values=['o','c'],aggfunc='first').dropna()
    if len(p)<5:continue
    k=(p['o']['CE']-p['o']['PE']).abs().idxmin();U=sorted(p.index);i=U.index(k);q=p.loc[k];r=dict(s=s,d=d,st=(q['c']['CE']+q['c']['PE'])/(q['o']['CE']+q['o']['PE'])-.02)
    for n in(2,4):
        if i-n>=0 and i+n<len(U):a,b=U[i+n],U[i-n];e=p.loc[a]['o']['CE']+p.loc[b]['o']['PE'];r[f'sg{n}']=(p.loc[a]['c']['CE']+p.loc[b]['c']['PE'])/max(e,.1)-.04 if e>1 else np.nan
    T.append(r)
T=pd.DataFrame(T);print(T.groupby('s')[['st','sg2','sg4']].agg(['mean','size']).round(3).to_string())
