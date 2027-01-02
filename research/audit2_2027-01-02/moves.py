"""Every NIFTY day with a one-way move of 300 or 500 points inside the session: when, which way, from what situation."""
import numpy as np,json,urllib.request,datetime as dt,collections,csv,math
z=np.load('NIFTY.npz');S=list(z['S']);day=[str(d) for d in z['day']];IV=z['IV'];C=z['C'];K0=z['K0']
sd={}
for i,d in enumerate(day):
    s=S[i];k=np.round(s/50)*50;j=((k-K0[i])/50).astype(int).clip(0,63);v=C[i,0,j[15],:16]+C[i,1,j[15],:16];v=v[np.isfinite(v)];sd[d]=float(v[-1]/s[15]*100) if len(v) else None
r=urllib.request.Request('https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?range=60d&interval=5m',headers={'User-Agent':'Mozilla/5.0'});j=json.loads(urllib.request.urlopen(r,timeout=30).read())['chart']['result'][0];X={}
for t,c in zip(j['timestamp'],j['indicators']['quote'][0]['close']):
    q=dt.datetime.fromtimestamp(t,dt.timezone(dt.timedelta(hours=5.5)));m=q.hour*60+q.minute-555
    if c and 0<=m<375:X.setdefault(q.date().isoformat(),np.full(375,np.nan))[m+4 if m+4<375 else 374]=c
for d in sorted(X):
    if d>day[-1] and np.isfinite(X[d]).sum()>=70:
        v=X[d];i=np.where(np.isfinite(v),np.arange(375),0);np.maximum.accumulate(i,out=i);v=v[i];v[:np.where(np.isfinite(v))[0][0]]=v[np.isfinite(v)][0];S.append(v);day.append(d)
S=np.array(S);n=len(S);print('sessions',n,day[0],day[-1])
tm=lambda m:f'{(555+m)//60}:{(555+m)%60:02d}'
def best(s):
    lo=np.minimum.accumulate(s);hi=np.maximum.accumulate(s);u=s-lo;d=hi-s;a=int(u.argmax());b=int(d.argmax());ua=int(s[:a+1].argmin());db=int(s[:b+1].argmax());return (u[a],ua,a),(d[b],db,b)
def exd(d):
    x=dt.date.fromisoformat(d);return (x.weekday()==(3 if x<dt.date(2025,9,1) else 1))
H,L,Cl,O=S.max(1),S.min(1),S[:,-1],S[:,0];R=H-L;adr=np.array([R[max(i-14,0):i].mean() if i else np.nan for i in range(n)]);rows=[];F=[]
for i in range(n):
    up,dn=best(S[i])
    f=None
    if i>=15:
        f=dict(gap=abs(O[i]-Cl[i-1])/Cl[i-1]*100,prev=R[i-1]/Cl[i-1]*100,adr=adr[i]/Cl[i-1]*100,nr=R[i-1]<=R[i-7:i].min(),exp=exd(day[i]),wd=dt.date.fromisoformat(day[i]).weekday(),tr5=(Cl[i-1]/Cl[i-6]-1)*100,f30=(S[i,:30].max()-S[i,:30].min())/O[i]*100,prem=sd.get(day[i]),out=O[i]>H[i-1] or O[i]<L[i-1])
    F.append((f,max(up[0],dn[0])))
    for w,(p,a,b) in(('ऊपर',up),('नीचे',dn)):
        if p>=300:
            sit=[]
            if f:
                g=(O[i]-Cl[i-1])
                if f['gap']>=.5:sit.append(f'{"ऊपर" if g>0 else "नीचे"} के बड़े gap से खुला ({g:+.0f})')
                if f['out'] :sit.append('कल के दायरे से बाहर खुला')
                if f['nr']:sit.append('पिछला दिन 7 दिन में सबसे छोटा (compression)')
                if f['adr']>=1.1:sit.append('बाज़ार पहले से तेज़ था')
                if abs(f['tr5'])>=2:sit.append(f'5 दिन से {"तेज़ी" if f["tr5"]>0 else "गिरावट"} ({f["tr5"]:+.1f}%)')
                if f['exp']:sit.append('expiry का दिन')
            rows.append(dict(d=day[i],w=w,p=round(float(p)),pc=round(float(p/S[i,a]*100),2),a=tm(a),b=tm(b),x=round(float(S[i,a])),y=round(float(S[i,b])),s='; '.join(sit) or 'कोई ख़ास निशान नहीं'))
json.dump(rows,open('moves.json','w'),ensure_ascii=False)
mon=sorted({d[:7] for d in day});yrs=sorted({d[:4] for d in day})
for th in(300,500):
    q=[r for r in rows if r['p']>=th];D_={r['d'] for r in q};print('>=',th,'moves',len(q),'up',sum(r['w']=='ऊपर' for r in q),'down',sum(r['w']=='नीचे' for r in q),'days',len(D_),'| per year',{y:(sum(r['d'][:4]==y and r['w']=='ऊपर' for r in q),sum(r['d'][:4]==y and r['w']=='नीचे' for r in q)) for y in yrs})
    c=collections.Counter(r['d'][:7] for r in q);v=[c[m] for m in mon];print('   per month avg %.1f'%np.mean(v),'months',len(mon),'with none',v.count(0),'most',c.most_common(4),'start time',collections.Counter(int(r['a'].split(':')[0]) for r in q),'both ways same day',len(q)-len(D_))
# where do they come from: share of days with 1.2% or more one-way, by situation
mv=np.array([b/S[i,0]*100 for i,(f,b) in enumerate(F)]);big=np.array([b>=300 for f,b in F]);ok=np.array([f is not None for f,_ in F]);g=lambda k:np.array([np.nan if f is None or f[k] is None else float(f[k]) for f,_ in F]);late=np.array(day)>='2025'
print('base share',big[ok].mean())
for k,cs in dict(gap=[.25,.5,1],prev=[.6,.9,1.2],adr=[.7,.9,1.1,1.4],nr=[.5],exp=[.5],f30=[.3,.45,.65,.9],prem=[.5,.9,1.3,1.8],out=[.5],tr5=[-2,-1,1,2],wd=[.5,1.5,2.5,3.5]).items():
    x=g(k);b=np.digitize(x,cs);print('%-5s'%k,cs,' '.join('%d%%/%d%% (%d)'%(100*big[(b==j)&np.isfinite(x)&~late].mean() if ((b==j)&np.isfinite(x)&~late).any() else -1,100*big[(b==j)&np.isfinite(x)&late].mean() if ((b==j)&np.isfinite(x)&late).any() else -1,((b==j)&np.isfinite(x)).sum()) for j in range(len(cs)+1)))
# over several days
for k in(3,5):
    v=[(Cl[i+k]-Cl[i]) for i in range(0,n-k,k)];print(k,'sessions, back to back: >=500 up',sum(x>=500 for x in v),'down',sum(x<=-500 for x in v),'of',len(v))
json.dump(dict(mon={m:[sum(r['d'][:7]==m and r['p']>=th and r['w']==w for r in rows) for th in(300,500) for w in('ऊपर','नीचे')] for m in mon},yr={y:[sum(r['d'][:4]==y and r['p']>=th and r['w']==w for r in rows) for th in(300,500) for w in('ऊपर','नीचे')] for y in yrs},ses={y:sum(d[:4]==y for d in day) for y in yrs}),open('movsum.json','w'),ensure_ascii=False)
# how many of four signs known before the opening: yesterday's range >= .9%, usual range >= .9%, a fall of 1% or more in five days, dear premium left out as it needs the open
def score(i):
    f=F[i][0];return None if f is None else int(f['prev']>=.9)+int(f['adr']>=.9)+int(f['tr5']<=-1)
sc=[score(i) for i in range(n)]
for k in range(4):
    q=[i for i in range(n) if sc[i]==k];a=[i for i in q if not late[i]];b=[i for i in q if late[i]];print('signs',k,'days',len(q),'300+ share before 2025 %.0f%% after %.0f%%'%(100*np.mean([F[i][1]>=300 for i in a]),100*np.mean([F[i][1]>=300 for i in b])),'500+',sum(F[i][1]>=500 for i in q))
import pickle
A=[p for t in('n1','n2') for p in pickle.load(open(f'rep3_{t}.pkl','rb'))[0]];DS={d:s for d,s in zip(day,sc)}
for bk in('HUNT','DEC5','IDX50'):print(bk,{k:[(len(v:=[p['pnl'] for p in A if p['book']==bk and DS.get(p['day'])==k and (p['day']>='2025')==l]),round(sum(v)),round(np.mean(v)) if v else 0) for l in(False,True)] for k in range(4)})
json.dump(DS,open('score.json','w'))
