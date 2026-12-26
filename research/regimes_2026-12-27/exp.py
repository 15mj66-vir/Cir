import pickle,os,json,pandas as pd,numpy as np
R=[];X={}
for f in sorted(os.listdir('ex')):
    try:x=pickle.load(open('ex/'+f,'rb'))
    except Exception:continue
    for s,g in x.groupby('s'):
        if len(g)<20:continue
        X.setdefault(s,[]).append(f"{f[:4]}-{f[4:6]}-{f[6:]}");R.append(g.assign(d=f))
R=pd.concat(R);R.to_pickle('exall.pkl');json.dump({s:X[s] for s in('NIFTY','SENSEX','BANKNIFTY') if s in X},open('/home/claude/cir/expiry.json','w'));print({s:(len(v),v[0],v[-1]) for s,v in X.items()})
