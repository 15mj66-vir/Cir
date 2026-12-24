import pickle,numpy as np,collections
R=[r for r in pickle.load(open('/home/claude/w/R4.pkl','rb')) if 'n20' in r and r['ml']<=20000]
def ex(r,cut=.5,brk=None):
    top=0
    for _,g,lv,e2,left in r['path']:
        top=max(top,g)
        if left<=1 or g<-cut or r['rr']>=1.5 and top>.6 and g<.6*top or g>=.85*r['rr']: return min(g,32)
        if brk is not None and lv<-brk: return g
    return g
P=(("2024","2025-05"),("2025-05","2026-01"),("2026-01","2027")); out=[]
for st in dict.fromkeys(r['st'] for r in R):
    for k in ("buy","itm",0.,.02,.03,.05):
        for reg in ("सब","S","W"):
            q=[r for r in R if r['st']==st and r['k']==k and (reg=="सब" or (r['br']>.5)==(reg=="S"))]
            if len(q)<100: continue
            for en,a in (("c50",(.5,None)),("c100",(1.1,None)),("brk",(.5,.5)),("c100brk",(1.1,.5))):
                v=np.array([ex(r,*a) for r in q]); p=[np.mean([x for r,x in zip(q,v) if lo<=r['d']<hi] or [np.nan]) for lo,hi in P]; out.append((min(p)>0,st,q[0]['di'],k,reg,en,len(v),100*(v>0).mean(),v.mean(),v[v>0].sum()/-v[v<0].sum(),*p,np.median([r['rr'] for r in q])))
print(len(out),"tried;",sum(o[0] for o in out),"positive in all three")
for o in sorted(out,key=lambda o:-o[8]):
    if o[0] or o[1].endswith("नकली ब्रेकआउट") and o[4]=="सब": print("OK " if o[0] else "   ",o[1][:26],"%+d"%o[2],o[3],o[4],o[5],"n%d win%.0f avg%+.3f pf%.2f | %+.3f %+.3f %+.3f rr%.2f"%o[6:])
