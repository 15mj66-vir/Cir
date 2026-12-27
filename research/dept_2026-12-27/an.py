"""Do the families of dept.py separate good from bad among the purchases the chart room says yes to today? 2018-22 looks, 2023-26 judges. One trade a share a day."""
import pickle,sys,json,numpy as np
sys.path[:0]=['/home/claude/cir'];import room,seven as V7,dept as G2
L,N,D=pickle.load(open('sig.pkl','rb'));DIP=('meanrev','pullback');OFF=DIP+('supertrend','emacross','choch');cut=next(i for i,d in enumerate(D) if d>='2023-01-01')
def s(r):r=np.asarray(r);return dict(n=len(r),win=int(round(100*(r>0).mean())),avg=round(float(r.mean()),2)) if len(r)>20 else dict(n=len(r),avg=None)
sh=lambda r:(lambda q:f"{q['n']:5d} {q.get('win','-')}% {q['avg'] if q['avg'] is not None else 0:+.2f}".ljust(18))(s(r))
K=pickle.load(open('mkt.pkl','rb'));assert K['N']==N;c,e20,e50,e200=K['e'];vx=K['vix'];vm=np.array([np.nanmedian(vx[max(0,t-250):t+1]) for t in range(len(vx))]);B=K['B'];g=room.sgn;nz=lambda q:float(np.nan_to_num(q,nan=.5))
def mk(j,t):return [1 if c[t]>e20[t]>e50[t]>e200[t] or c[t]>e50[t]>e200[t] and e20[t]>e50[t] else -1 if c[t]<e50[t] else 0,g(B[t],.55,.40),g(B[t]-B[t-10],.05,-.05),g(K['hi'][t]-K['lo'][t],.01,-.005),g(-vx[t]/vm[t],-.95,-1.15),g(nz(K['SR'][j,t]),.55,.45),g(nz(K['RS'][j,t]),.8,.5)]
A=list({(x[1],x[2]):x for x in L if x[0] not in OFF}.values());T=np.array([x[2] for x in A]);R=np.array([x[3] for x in A]);V=np.array([x[4] for x in A]);v=np.array([list(x[5].values()) for x in A]);M=np.array([mk(x[1],x[2]) for x in A]);W=room.W;P=np.array([room.BASE+sum(W[a][1-y] for a,y in x[5].items()) for x in A]);gr=np.array([x[6] is not None and x[6][0]>=0 and x[6][1]<=.85 for x in A]);rr=np.array([x[7] for x in A]);fr=np.array([x[8] for x in A])
ok=gr&(P>0)&((M>0).sum(1)>(M<0).sum(1))&((M>0).sum(1)+(v>0).sum(1)>(M<0).sum(1)+(v<0).sum(1))&(rr>=V7.RR);t=T<cut
print('all',sh(R[t]),sh(R[~t]),'| room yes',sh(R[ok&t]),sh(R[ok&~t]))
F={}
for k in('tr','lo','lq','pa','vo','mo'):
    I=sorted(G2.FAM[k][1]);a,b=(V[:,I]>0).sum(1),(V[:,I]<0).sum(1);q=(a-b)/np.maximum(a+b,1);F[k]=np.where(a+b==0,0,np.where(q>.33,1,np.where(q<-.33,-1,0)))
    for w in(1,0,-1):print(k,f'{w:+d}',sh(R[ok&t&(F[k]==w)]),sh(R[ok&~t&(F[k]==w)]))
net=sum(F.values());raw=V.sum(1)
print('correlation of the checks with one another, and of each count with the result (yes trades)')
C=np.corrcoef(V[ok][:,[121,124,125,126,122,123]].T);print(C.round(2))
for nm,q in(('families',net),('raw count',raw)):print(nm,[round(float(np.corrcoef(q[ok&z],R[ok&z])[0,1]),3) for z in(t,~t)])
rows=[]
for nm,z in(('4 या ज़्यादा साथ',net>=4),('3 साथ',net==3),('2 साथ',net==2),('1 या कम',net<=1)):rows.append(dict(n=nm,r=[s(R[ok&t&z]),s(R[ok&~t&z])]));print(nm,sh(R[ok&t&z]),sh(R[ok&~t&z]))
for a,b in zip([-99,10,20,25,30,35],[10,20,25,30,35,99]):z=(raw>=a)&(raw<b);print('raw',a,b,sh(R[ok&t&z]),sh(R[ok&~t&z]))
print('fresh',[(w,sh(R[ok&t&(fr==w)]),sh(R[ok&~t&(fr==w)])) for w in(1,0)])
pickle.dump(rows,open('rows.pkl','wb'))
print('single checks with the same sign in both stretches and a gap of 0.10 or more:')
for i in range(1,201):
    if (V[ok][:,i]!=0).mean()<.05:continue
    p=[]
    for z in(t,~t):
        a,b=R[ok&z&(V[:,i]>0)],R[ok&z&(V[:,i]<=0)]
        p.append((a.mean()-b.mean(),len(a),len(b)) if min(len(a),len(b))>150 else None)
    if all(p) and p[0][0]*p[1][0]>0 and min(abs(p[0][0]),abs(p[1][0]))>=.10:print(i,G2.NAMES[i-1],[(round(float(x[0]),2),x[1],x[2]) for x in p])
rows=[dict(n=n,r=[s(R[ok&z&(raw>=a)&(raw<b)]) for z in(t,~t)]) for n,a,b in(('30 से कम',-999,30),('30 से 34',30,35),('35 या ज़्यादा',35,999))];w=lambda z:round(float(np.corrcoef(raw[ok&z],R[ok&z])[0,1]),2)
json.dump(dict(years=['2018–22','2023–26'],net=rows,corr=[w(t),w(~t)],say='ज़्यादा जाँचें साथ होने से नतीजा बेहतर नहीं हुआ: टूटन के दिन ज़्यादातर जाँचें अपने आप साथ हो जाती हैं। इसलिए यह गिनती सिर्फ़ जानकारी है और हाँ-ना नहीं बदलती। बाज़ार, F&O, order book और गिरावट के सौदों पर यह जाँच नहीं हुई।'),open('/home/claude/cir/dept.json','w'),ensure_ascii=False,indent=0)
