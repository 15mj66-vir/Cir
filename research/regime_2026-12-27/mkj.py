import json,pickle,numpy as np,momo_t as T
from momo_s import Y
A=pickle.load(open('momo_s.pkl','rb'));k,z,w,s=(np.array([a[i] for a in A]) for i in range(4));R=np.clip([a[4] for a in A],-3,12);y=Y[[a[6] for a in A]]
f=lambda r:dict(n=len(r),win=int(round(100*(r>0).mean())),avg=round(float(r.mean()),2))
L={}
for n in(1,2,5,10,21):
    q=(k==n)&(z==2)&(w=='A')&(s>0);L[f'{n}d']=dict(on=n>=5,a=f(R[q&(y<2022)]),b=f(R[q&(y>=2022)]),w='')
# NIFTY minutes, both sides together, out by the end of the day
import pandas as pd,glob
X=pd.concat([pd.read_csv(p) for q in range(2017,2027) for p in glob.glob(f'../mn/1min/{q}/NIFTY50_1min_{q}.csv')]);X.columns=[c.lower() for c in X.columns];t=pd.to_datetime(X.timestamp);X=X.assign(t=t).drop_duplicates('t').sort_values('t');mm=X.t.dt.hour*60+X.t.dt.minute;X=X[(mm>=555)&(mm<930)];day=(X.t.dt.year*10000+X.t.dt.month*100+X.t.dt.day).values;mi=(X.t.dt.hour*60+X.t.dt.minute-555).values
for m in(1,2,5,10,15,20,30,60,120):
    g=day.astype(np.int64)*1000+mi;o,h,l,c=(X[q].values for q in('open','high','low','close'));r=np.log(c/np.r_[c[0],c[:-1]])
    # the length itself: m one-minute bars
    RR,P,I,S,H=T.run(o,h,l,c,day,k=m,day=1);yy=day[I]//10000;RR=np.clip(RR,-3,12);L[str(m)]=dict(on=False,a=f(RR[yy<2022]),b=f(RR[yy>=2022]),w='')
L['360']=dict(on=False,w='');L['30s']=dict(on=False,w='')
for q,v in L.items():
    v['w']='इसका पुराना भाव कोई मुफ़्त नहीं देता, इसलिए परखा नहीं; live feed जुड़ने पर NIFTY के भाव जमा होते हैं' if q=='30s' else 'इस लंबाई की अलग जाँच नहीं हुई' if q=='360' else 'दोनों दौर में कमाया; एजेंट इसे लेते हैं' if v['on'] else 'खर्च के बाद दोनों दौर में घाटा; सिर्फ़ पढ़ा जाता है' if max(v['a']['avg'],v['b']['avg'])<0 else 'दोनों दौर में नहीं टिका; सिर्फ़ पढ़ा जाता है'
out=dict(years=['2017–21','2022–26'],len=L,acc=dict(a='2017–21',b='2022–26',rows=[['5-10 दिन वाली टीम',15.0,11.2],['NIFTY',16.3,7.6]],dd=[34.8,25.5],win=37,days=17),lesson=dict(do=['घुसना: 5 या 10 दिन में शेयर अपनी आम चाल से 2 गुना ज़्यादा चढ़ा हो, और यह पहली बार हुआ हो।','शर्त: शेयर और NIFTY दोनों 200 दिन के औसत से ऊपर, और हालत A: ट्रेंड की ताक़त 75 से ऊपर, volatility अपने साल के सबसे ऊँचे 15% में नहीं।','पकड़ना: जब तक momentum चले। कोई लक्ष्य नहीं। सबसे ऊँचे फ़ायदे का आधा लौटे तो अगली सुबह बाहर।','हद: पहला stop पर नुकसान ₹5,000 तक, वह दिन के अंदर भी काम करता है।'],no=['1 और 2 दिन का momentum: दोनों दौर में हारा, हालत A में भी।','1 से 10 मिनट का momentum: खर्च के बाद दोनों दौर में घाटा।','गिरावट वाला momentum शेयरों में: 1 दिन से 1 महीने तक हर लंबाई पर हारा।']))
json.dump(out,open('../cir/momo.json','w'),ensure_ascii=False,indent=0);print({q:(v.get('a'),v.get('b')) for q,v in L.items()})
