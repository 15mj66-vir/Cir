import pandas as pd,numpy as np,json
R=pd.read_pickle('exall.pkl');R=R[(R.s.isin(['NIFTY','BANKNIFTY']))&(R.v>2000)].copy()
A=pd.concat([R[R.o>=2].assign(a=lambda x:x.o,b=lambda x:x.h,w='open-high'),R[R.l>=2].assign(a=lambda x:x.l,b=lambda x:x.c,w='low-close')]);A['m']=A.b/A.a;A=A.sort_values('m',ascending=False).drop_duplicates(['s','d']);A['y']=A.d.astype(str).str[:4]
print(R.d.min(),R.d.max());out={}
for s in('NIFTY','BANKNIFTY'):
    a=A[A.s==s];print(s,len(a));print(a.groupby('y').m.agg(n='size',m5=lambda x:(x>=5).sum(),m10=lambda x:(x>=10).sum(),mx='max').round(1).to_string())
    b=a[(a.m>=10)&(a.y>='2021')];out[s]=b[['d','K','t','a','b','m','w']].astype({'d':str}).round(2).values.tolist();print(len(b));print(a[a.y<'2021'].head(12)[['d','K','t','a','b','m']].to_string())
json.dump(out,open('gb.json','w'))
