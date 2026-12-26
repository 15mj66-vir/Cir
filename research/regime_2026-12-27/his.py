import numpy as np,pandas as pd,glob
X=pd.concat([pd.read_csv(p) for q in range(2022,2027) for p in glob.glob(f'../mn/1min/{q}/NIFTY50_1min_{q}.csv')]);X.columns=[c.lower() for c in X.columns];t=pd.to_datetime(X.timestamp);X=X.assign(t=t).drop_duplicates('t').sort_values('t');mm=X.t.dt.hour*60+X.t.dt.minute;X=X[(mm>=555)&(mm<930)];day=(X.t.dt.year*10000+X.t.dt.month*100+X.t.dt.day).values;mi=(X.t.dt.hour*60+X.t.dt.minute-555).values
for m in(1,2,5,15,30,60):
    g=day.astype(np.int64)*1000+mi//m;b=np.where(np.diff(g,prepend=-1))[0];e=np.r_[b[1:],len(g)]-1;o=X.open.values[b];c=X.close.values[e];d=day[b];n=len(c);s=np.sign(c-o)
    for N in(3,5):
        G=[];M=[]
        W=[];i=0;run=0
        for i in range(n):
            run=run+1 if i and d[i]==d[i-1] and s[i]==s[i-1] and s[i] else (1 if s[i] else 0)
            if run==N and i+1<n and d[i+1]==d[i]:
                j=i+1
                while j<n and d[j]==d[i] and s[j]==s[i]:j+=1
                more=j-i-1;x=o[j+1] if j+1<n and d[j+1]==d[i] else c[min(j,n-1) if j<n and d[j]==d[i] else j-1];G.append(s[i]*(x-o[i+1]));M.append(more);W.append(s[i]*(c[i]-o[i-N+1]))
        G,M,W=map(np.array,(G,M,W));k=lambda q:f'n{q.sum()} ({100*q.mean():.0f}%) avg{G[q].mean():+.1f}' if q.any() else ''
        print(f'{m}m {N} candles: n{len(G)} already {W.mean():.0f}pts | all gross {G.mean():+.2f} win{100*(G>0).mean():.0f}% | next candle opposite: {k(M==0)} | went on 1-2: {k((M>0)&(M<3))} | went on 3+: {k(M>=3)} win{100*(G[M>=3]>0).mean():.0f} | net of 10.5: {G.mean()-10.5:+.1f}, of 4: {G.mean()-4:+.1f}')
