"""Ten-year test of tactics.py. Fixed before the first run: eight rules are tried at once (two more, retest and third, followed in a second round under the same bar; router, quiet, liqx, rangex and closer in a third round where the bar is t above 3), so the bar is t above 2.5 (not 2), Profit Factor 1.2 or more, better than each of five random pickers and better than the plain momentum rule."""
import sys,time,json,numpy as np
sys.path[:0]=['../..','.'];import quant as Q,rank,micromath as X,tactics as K
z=np.load("panel.npz")
class H: pass
H=H();H.names=list(map(str,z['n']));H.days=list(z['d']);H.X=z['x'];n=len(H.days);t0=time.time()
C,T,U,B,RS=rank.cross(H);kk=U.any(1);H.X=H.X[:,kk];N=[s for s,k in zip(H.names,kk) if k];C,U,RS=C[kk],U[kk],RS[kk];XX=H.X;del T
SEC=json.load(open('../../sector.json'));U[:,:260]=False;M=K.market(C,U,RS,[SEC.get(s) for s in N]);print(len(C),n,'sector known',np.mean([s in SEC for s in N]).round(2),'states',np.bincount(M['st'][600:]),time.time()-t0,flush=True)
S={};F={};pos={};EX=Q.EXIT['EQ'];tc={}
def trade(k,j,t):
    q=(k if k in('luk21','third') else 0,j,t)
    if q in tc:return tc[q]
    r=None;f=F.get(j)
    if f:
        i=pos[j].get(t)
        if i is not None and i>=252 and i+1<len(f['c']):
            e=f['o'][i+1]*1.001;st=float(Q.first_stop(f,i,e));top=f['hh250'][i]
            if not(st>=f['o'][i+1] or abs(f['o'][i+1]-f['c'][i])>f['atr'][i] or top>e and (top-e)/(e-st)<1):
                x,px,w,_=Q.walk(1,f['o'],f['h'],f['l'],f['c'],f['atr'],f['e20'],f['ll10'],i+1,e,st,.001,EX['trail'],EX['be'],EX['slow'],EX['hold'])
                if k=='luk21':
                    for y in range(i+1,x):
                        if f['c'][y]<f['e21'][y]:x=y+1;px=f['o'][x]*.999;break
                if k=='third':
                    g=e+3*(e-st);y=next((y for y in range(i+1,x+1) if f['h'][y]>=g),None)
                    if y is not None and not(y==x and px<e):px=(px+max(g,f['o'][y])*.999)/2
                r=((px*.9987-e*1.0013)/(e-st),int(f['ix'][x]))
    tc[q]=r;return r
def add(k,j,t,s):S.setdefault(k,{}).setdefault(t,[]).append((float(s),j))
for j in np.where(U.any(1))[0]:
    x=XX[:,j];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<300:continue
    o,h,l,c,v=[x[q,ix].astype(float) for q in range(5)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));f=Q.features(o,h,l,c,v);f['ix']=ix;f['e21']=Q.ema(c,21);F[j]=f;pos[j]={int(t):i for i,t in enumerate(ix)};rs=np.nan_to_num(RS[j,ix],nan=.5)
    for k,y in {**K.signals(f,rs,M['G'][j,ix],M['K'][j,ix],M['SR'][j,ix],np.nan_to_num(B[ix]),M['osc'][ix],M['st'][ix]),'base_momentum':Q.signals(f)['momentum']}.items():
        for i in np.where(y)[0]:
            if U[j,ix[i]]:add(k,j,int(ix[i]),rs[i])
D=range(600,n-1);rng=np.random.default_rng(7)
for q in range(5):
    for t in D:
        for j in rng.choice(np.where(U[:,t])[0],3,replace=False):add(f'rand{q}',int(j),t,rng.random())
def book(k):
    held={};out=[]
    for t in D:
        held={j:x for j,x in held.items() if x>t};w=0
        for s,j in sorted(S[k].get(t,[]),reverse=True):
            if w>=3 or len(held)>=10:break
            if j in held:continue
            q=trade(k,j,t)
            if q is None:continue
            held[j]=q[1];out.append((t,q[0]));w+=1
    return out
P=[('2018-20','2018','2021'),('2021-23','2021','2024'),('2024-26','2024','2027')];res={}
for k in sorted(S):
    b=book(k);R=[a for _,a in b]
    if len(R)<5:print(k,len(R));continue
    d=X.metrics(R);p={a:X.metrics([q for t,q in b if x<=H.days[t]<y] or [0]) for a,x,y in P};res[k]=dict(n=d['n'],win=round(100*d['win']),r=round(d['exp'],3),pf=round(d['pf'],2),t=round(d['t'],2),dd=round(d['dd'],1),**{a:[round(v['exp'],2),round(v['pf'],2),v['n']] for a,v in p.items()});print(k,res[k],flush=True)
json.dump(dict(a=H.days[600],b=H.days[-1],rows=res),open('res.json','w'));print(time.time()-t0)
# ---------- adversarial test of the rule that joined (GM-UFIOS V20), run after the comparison above ----------
def full(k,late=0,slip=.001,trail=None,lo=1.2,gap=0.,shift=0):
    """The book of rule k with one thing made worse: later entry, dearer fills, another trail, another stop floor, or a gap through every stop."""
    held={};out=[]
    for t in D:
        held={j:x for j,x in held.items() if x>t};w=0
        for s,j in sorted(S[k].get(t-late,[]),reverse=True):
            if w>=3 or len(held)>=10:break
            if j in held:continue
            f=F.get(j);i=pos[j].get(t) if f else None
            if i is None or i<252 or i+1>=len(f['c']):continue
            e=f['o'][i+1]*(1+slip);st=float(Q.first_stop(f,i,e,lo=lo));top=f['hh250'][i]
            if st>=f['o'][i+1] or abs(f['o'][i+1]-f['c'][i])>f['atr'][i] or top>e and (top-e)/(e-st)<1:continue
            x,px,_,_=Q.walk(1,f['o'],f['h'],f['l'],f['c'],f['atr'],f['e20'],f['ll10'],i+1,e,st,slip,trail or EX['trail'],EX['be'],EX['slow'],EX['hold'])
            if px<e:px*=1-gap
            held[j]=int(f['ix'][x]);out.append((t,(px*.9987-e*1.0013)/(e-st)));w+=1
    return out
m=lambda b:(lambda d:[d['n'],round(d['exp'],3),round(d['pf'],2)])(X.metrics([r for _,r in b] or [0]))
def attack(k):
    b=full(k);R=np.array([r for _,r in b]);T=np.array([t for t,_ in b]);A={'आम हालत':m(b),'Slippage चार गुना':m(full(k,slip=.004)),'एक दिन देर से ख़रीद':m(full(k,late=1)),'हर घाटे पर 2% का gap':m(full(k,gap=.02)),'Trailing stop 20% पास':m(full(k,trail=EX['trail']*.8)),'Trailing stop 20% दूर':m(full(k,trail=EX['trail']*1.2)),'सबसे अच्छे 5% सौदे हटाए':m([(0,r) for r in np.sort(R)[:int(len(R)*.95)]])}
    g=np.random.default_rng(3);A['हर तीसरा सौदा छूटा']=m([(0,r) for r in R[g.random(len(R))>.33]]);yr=np.array([int(str(H.days[t])[:4]) for t in T]);Y={int(y):m([(0,r) for r in R[yr==y]]) for y in sorted(set(yr))};dd=[]
    for _ in range(2000):
        z=np.cumsum(g.permutation(R));dd.append((np.maximum.accumulate(np.r_[0,z])[1:]-z).max())
    n=len(R);s=R.std();sr=R.mean()/s;sk=((R-R.mean())**3).mean()/s**3;ku=((R-R.mean())**4).mean()/s**4;N=15;import statistics as Z;q=Z.NormalDist();v=1/n;s0=v**.5*((1-.5772)*q.inv_cdf(1-1/N)+.5772*q.inv_cdf(1-1/(N*2.71828)));ds=q.cdf((sr-s0)*(n-1)**.5/max(1e-9,1-sk*sr+(ku-1)/4*sr*sr)**.5)
    return dict(rows=A,years=Y,dd=[round(float(np.quantile(dd,a)),1) for a in(.5,.95)],dsr=round(float(ds),2),n=n)
out={k:attack(k) for k in('mstate','base_momentum')};json.dump(out,open('../../attack.json','w'),ensure_ascii=False);print(json.dumps(out,ensure_ascii=False))
