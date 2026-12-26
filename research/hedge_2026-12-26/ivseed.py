import sys,json,datetime as dt; sys.argv=['x']; import bt,numpy as np,hedge as H
O={}
for s in("NIFTY","BANKNIFTY"):
    dd,o,h,l,c,v=bt.IX[s];pos={d:i for i,d in enumerate(dd)};R={}
    for d in [d for d in bt.days if d in pos][-300:]:
        S=c[pos[d]]; e=next((e for e in bt.monthlies(s,d) if (dt.date.fromisoformat(e)-d).days>=8),None)
        if not e: continue
        z=bt.smile(bt.C[s,d][e],S,(dt.date.fromisoformat(e)-d).days/365)
        if z: R[d.isoformat()]=round(float(np.interp(S,z[1],z[2])),4)
    O[s]=R; print(s,len(R),list(R.items())[-2:])
E_=json.load(open('hedge_ev.json')); E_['iv']=O; json.dump(E_,open('hedge_ev.json','w'),ensure_ascii=False,separators=(',',':'))
