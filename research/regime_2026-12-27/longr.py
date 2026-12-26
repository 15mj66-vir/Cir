"""What was different at the start of the runs that went on? Known facts at the entry only. 2017-21 chooses, 2022-25 judges. Entry after N candles one way, out at the open after the first opposite candle."""
import numpy as np,pandas as pd,glob
X=pd.concat([pd.read_csv(p) for q in range(2017,2027) for p in glob.glob(f'../mn/1min/{q}/NIFTY50_1min_{q}.csv')]);X.columns=[c.lower() for c in X.columns];t=pd.to_datetime(X.timestamp);X=X.assign(t=t).drop_duplicates('t').sort_values('t');mm=X.t.dt.hour*60+X.t.dt.minute;X=X[(mm>=555)&(mm<930)];day=(X.t.dt.year*10000+X.t.dt.month*100+X.t.dt.day).values;mi=(X.t.dt.hour*60+X.t.dt.minute-555).values
def table(m,N):
    g=day.astype(np.int64)*1000+mi//m;b=np.where(np.diff(g,prepend=-1))[0];e=np.r_[b[1:],len(g)]-1;o=X.open.values[b];c=X.close.values[e];h=np.maximum.reduceat(X.high.values,b);l=np.minimum.reduceat(X.low.values,b);d=day[b];k=mi[b]//m;n=len(c);s=np.sign(c-o);R=[];run=0;ds=np.unique(d);first=np.searchsorted(d,ds);dc={};prev=None;hist=[]
    dd={}
    for a,z in zip(first,np.r_[first[1:],n]):dd[d[a]]=(a,z)
    D=[(h[a:z].max(),l[a:z].min(),c[z-1],o[a]) for a,z in dd.values()];di={x:i for i,x in enumerate(dd)}
    for i in range(n):
        run=run+1 if i and d[i]==d[i-1] and s[i]==s[i-1] and s[i] else (1 if s[i] else 0)
        if run!=N or i+1>=n or d[i+1]!=d[i]:continue
        q=di[d[i]]
        if q<21:continue
        j=i+1
        while j<n and d[j]==d[i] and s[j]==s[i]:j+=1
        x=o[j+1] if j+1<n and d[j+1]==d[i] else c[j] if j<n and d[j]==d[i] else c[j-1];a=dd[d[i]][0];S=s[i];rng=np.mean([D[p][0]-D[p][1] for p in range(q-14,q)]);use=1.15*rng*np.sqrt(m/375);sz=abs(c[i-N+1:i+1]-o[i-N+1:i+1]);mv=abs(c[i]-o[i-N+1])
        hi,lo=h[a:i+1].max(),l[a:i+1].min();w=range(max(a,i-N-11),i-N+1);sq=(h[w.start:w.stop].max()-l[w.start:w.stop].min())/(use*np.sqrt(12)) if len(w)>=8 else np.nan;c20=np.mean([D[p][2] for p in range(q-20,q)])
        R.append((d[i]//10000,S*(x-o[i+1])/o[i+1]*1e4,j-i-1,k[i]*m,mv/(use*N**.5),sz[-1]/max(sz[0],.01),S*(c[i]-o[a])/rng,(hi-lo)/rng,float(c[i]>=hi-.1*use if S>0 else c[i]<=lo+.1*use),sq,S*(D[q-1][2]-c20)/rng,float(c[i]>D[q-1][0] if S>0 else c[i]<D[q-1][1]),abs(o[a]/D[q-1][2]-1)*1e4,(D[q-1][0]-D[q-1][1])/rng))
    return np.array(R)
F=['minute','size','accel','dayway','used','extreme','squeeze','trend','pastPD','gap','prevrng']
if __name__=='__main__':
    for m,N in((5,3),(15,3),(5,2),(15,2),(30,2)):
        R=table(m,N);y=R[:,0];p=R[:,1];tr=y<2022;print('=====',m,N,'bps gross',f'n{tr.sum()} {p[tr].mean():+.2f} | n{(~tr).sum()} {p[~tr].mean():+.2f}  long {100*(R[:,2]>=3).mean():.0f}%')
        for i,f in enumerate(F):
            x=R[:,3+i];ok=np.isfinite(x);ed=np.unique(np.quantile(x[ok&tr],[0,.2,.4,.6,.8,1]));o=[]
            for a,z in zip(ed[:-1],ed[1:]):
                q=ok&(x>=a)&(x<=z if z==ed[-1] else x<z);o.append(f'{a:.2f}:{p[q&tr].mean():+.1f}/{p[q&~tr].mean():+.1f}({100*(R[q&~tr,2]>=3).mean():.0f}%)')
            print(f'  {f:9s}',' '.join(o))
