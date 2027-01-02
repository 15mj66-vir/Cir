"""hunter.json from the app's own run over the sessions (replay3, corrected floor); the count of the big moves comes with the same trades."""
import json,pickle,collections
exec(open('anat2.py').read().split("T=book(E,**K)")[0]);P_=[p for t in('n1','n2') for p in pickle.load(open(f'rep3_{t}.pkl','rb'))[0] if p['book']=='HUNT'];days=set(d for t in('n1','n2') for d in pickle.load(open(f'rep3_{t}.pkl','rb'))[2])
T=[(p['day'],0 if p['sym']=='NIFTY' else 1,p['lv'][0],p['side'],p['pnl'],0,(p['b']+1)*5,p['m'],0,0,0,0) for p in P_]
for ix in PP:PP[ix]['day']=np.array([str(d) for d in PP[ix]['day']])
src=open('anat.py').read();a=src.index("# the day's big swings");b=src.index("import collections");exec(src[a:b].replace("for st,e,s in swings(P['S'][d]):","for st,e,s in (swings(P['S'][d]) if P['day'][d] in days else []):"))
dy=np.array([x[0] for x in T]);y=np.array([x[4] for x in T]);f=np.array([x[2] for x in T]);w=y>0;u,v=np.unique(dy,return_inverse=True);s=np.cumsum(np.bincount(v,y));N=['ब्रेकआउट / ब्रेकडाउन','कंप्रेशन टूटा','रीटेस्ट','रिवर्सल','EMA Pullback'];yr=np.array([d[:4] for d in dy]);p='/home/claude/cir/hunter.json';ev=json.load(open(p))
ev.update(all=dict(n=len(y),win=int(round(100*w.mean())),tot=int(y.sum()),worst=int(y.min()),dd=int((np.maximum.accumulate(np.r_[0,s])[1:]-s).max())),up=int(y[w].mean()),dn=int(y[~w].mean()),years={str(k):[int((yr==k).sum()),int(y[yr==k].sum())] for k in sorted(set(yr))},sets=[[N[i],int((f==i).sum()),int(round(100*w[f==i].mean())),int(y[f==i].sum())] for i in range(5)])
c=collections.Counter(r[4] for r in rows);tk=[r for r in rows if r[4]=='taken'];g=[r[5] for r in tk if r[5]>0]
ev['moves']=dict(n=len(rows),seen=len(rows)-c['none'],took=len(tk),won=len(g),gain=int(sum(r[5] for r in tk)),out={k:c[k] for k in('dear','busy','day','weak','none')});json.dump(ev,open(p,'w'),ensure_ascii=False);print({k:v for k,v in ev.items() if k!='th'});print('outside the big moves',y.sum()-sum(r[5] for r in tk))
A=[p for t in('n1','n2') for p in pickle.load(open(f'rep3_{t}.pkl','rb'))[0]]
T=[(p['day'],0 if p['sym']=='NIFTY' else 1,p['lv'][0] if p['book']=='HUNT' else 0,p['side'],p['pnl'],0,p.get('b',0)*5 if p['book']!='IDX50' else p['path'][0][0],p['m'],0,0,0,0) for p in A]
exec(src[a:b].replace("for st,e,s in swings(P['S'][d]):","for st,e,s in (swings(P['S'][d]) if P['day'][d] in days else []):"));tk=[r for r in rows if r[4]=='taken'];print('all three teams: moves',len(rows),'taken',len(tk),'won',sum(r[5]>0 for r in tk),'gain',round(sum(r[5] for r in tk)))
