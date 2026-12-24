"""Hedged pairs whose largest loss is small (Rs 1,000 to 2,000), on every setup, both directions, bought and sold."""
src=open('/home/claude/w/bt10.py').read(); src=src[:src.index("            cp=di; K=near(cp,0)")]
src=src[:src.index("            def add(form")]+'''
            Q=[]
            for cp in (1,-1):
                Ks=sorted(K for K,c in C if c==cp and abs(K/S-1)<.10 and C[K,cp][1]>=20)
                for a_ in range(len(Ks)):
                    for b_ in range(a_+1,min(a_+7,len(Ks))):
                        lo,hi=Ks[a_],Ks[b_]; K,K2=(lo,hi) if di>0 else (hi,lo)      # the leg bought, the leg sold: gains when the price goes in the direction di
                        x,y=C[K,cp][0],C[K2,cp][0]; net=x*(1+SL)-y*(1-SL); w=hi-lo; val=w if cp==di else 0; ml=(net if cp==di else w+net)*lot+94.4; mg=(w-net if cp==di else -net)*lot-94.4; cst=(2*SL*(x+y)*lot+94.4)/ml if ml>0 else 9
                        if ml<=300 or mg<=0 or ml>5000 or cst>.35: continue
                        Q.append((cp==di,ml,mg/ml,cst,(K-S)*di/S,cp,K,K2,net))
            for cap in (1000,2000,3000):
                for nm2,cond,key in (("2+",lambda q:q[2]>=2,lambda q:abs(q[4])),("3+",lambda q:q[2]>=3,lambda q:abs(q[4])),("1",lambda q:.8<=q[2]<=1.4,lambda q:q[3]),("half",lambda q:.4<=q[2]<.8,lambda q:q[3])):
                    for cm in (.2,.35):
                        Z2=[q for q in Q if q[1]<=cap and q[3]<=cm and cond(q)]
                        if not Z2: continue
                        q=min(Z2,key=key); g=None; top=0
                        for j,left,v in path([(1,q[5],q[6]),(-1,q[5],q[7])]):
                            g=max((v-q[8])*lot-94.4,-q[1]*1.03); top=max(top,g)
                            if left<=1 or g>=.85*q[1]*q[2] or brk(j) or q[2]>=1.5 and top>.6*q[1] and g<.6*top: break
                        if g is not None: R.append((t,j,s,nm,di,nm2,cap,cm,g,q[1],q[2],NU.get(DAY[t])==(di>0),BR[DAY[t]],q[0],q[3]))
pickle.dump((DAY,R),open('R11.pkl','wb')); print(len(R))
'''
exec(src)
