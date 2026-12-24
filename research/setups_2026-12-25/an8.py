import pickle,numpy as np,collections
R=[r for r in pickle.load(open('/home/claude/w/R4.pkl','rb')) if 'n20' in r and r['ml']<=10000]
BD="ब्रेकडाउन, volume के साथ"; RT="रीटेस्ट, नीचे"; FB="रिवर्सल: नकली ब्रेकआउट"
def leave(r,cut=1.1,brk=None):
    top=0
    for d,g,lv,e2,left in r['path']:
        top=max(top,g)
        if left<=1 or g<-cut or r['rr']>=1.5 and top>.6 and g<.6*top or g>=.85*r['rr'] or brk is not None and lv<-brk: break
    return min(g,32),d
def pick(st,k,reg=None): return [r for r in R if r['st']==st and r['k']==k and (reg is None or (r['br']>.5)==reg)]
def port(Q,mx,cut=1.1,seeds=25,mo=12,brk=None):
    D=collections.defaultdict(list); [D[r['d']].append((r,)+leave(r,cut,brk)) for r in Q]; O=[]
    for s in range(seeds):
        g=np.random.default_rng(s); op={}; T=[]
        for d in sorted(D):
            op={k:e for k,e in op.items() if e>d}; n=0
            for j in g.permutation(len(D[d])):
                r,x,e=D[d][j]
                if n>=mx or len(op)>=mo: break
                if r['s'] in op: continue
                n+=1; op[r['s']]=e; T.append((d,x*r['ml'],x))
        p=np.array([t[1] for t in T]); c=np.cumsum(p); y=[sum(t[1] for t in T if t[0][:4]==k) for k in("2024","2025","2026")]; O.append([p.sum(),*y,len(p),100*(p>0).mean(),(np.maximum.accumulate(np.r_[0,c])-np.r_[0,c]).max(),np.mean([t[2] for t in T])])
    O=np.array(O); return "tot%8.0f (neg %2.0f%%) 24%8.0f 25%8.0f 26%8.0f n%4.0f win%3.0f dd%7.0f avg%+.3f"%(O[:,0].mean(),100*(O[:,0]<0).mean(),*O[:,1:].mean(0))
S={"BD itm":pick(BD,"itm",True),"BD s0":pick(BD,0.,True),"BD s2":pick(BD,.02,True),"BD s3":pick(BD,.03,True),"RT itm":pick(RT,"itm"),"RT s0":pick(RT,0.),"RT s2":pick(RT,.02),"RT s3":pick(RT,.03),"RT s0 strong":pick(RT,0.,True),"RT itm strong":pick(RT,"itm",True)}
for k,Q in S.items():
    for mx in (1,2): print(f"{k:14}{mx}",port(Q,mx))
print("combos")
for nm,Q in (("BDitm+RTitm",S["BD itm"]+S["RT itm"]),("BDitm+RTs0",S["BD itm"]+S["RT s0"]),("BDs2+RTs0",S["BD s2"]+S["RT s0"]),("BDs2+RTs2",S["BD s2"]+S["RT s2"]),("BDitm+RTitm strong",S["BD itm"]+S["RT itm strong"]),("BDitm+RTs0 strong",S["BD itm"]+S["RT s0 strong"]),("BDs2+RTs0 strong",S["BD s2"]+S["RT s0 strong"])):
    for mx in (1,2,3): print(f"{nm:20}{mx}",port(Q,mx),"| cut50:",port(Q,mx,.5,9)[:17])
for k in ("BD itm","RT s0"): print(k,"median ml",np.median([r['ml'] for r in S[k]]),"rr",np.median([r['rr'] for r in S[k]]),"cost",np.median([r['cst'] for r in S[k]]))
