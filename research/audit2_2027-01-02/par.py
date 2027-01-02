import pickle;from quick_ import *
P=pickle.load(open('rep3_h1.pkl','rb'));P2=pickle.load(open('rep3_h2.pkl','rb'));ps=P[0]+P2[0];days=set(P[2]+P2[2]);T=[t for t in book3(RULE,be=4.,mode=2,nc=1) if str(t[0]) in days];print('study same days',len(T),round(sum(t[4] for t in T)))
A={(p['day'],0 if p['sym']=='NIFTY' else 1,p['b'],p['side']):p for p in ps};B={(str(t[0]),t[1],int(t[6])//5-1,int(t[3])):t for t in T}
k=set(A)&set(B);print('same',len(k),'engine',round(sum(A[q]['pnl'] for q in k)),'study',round(sum(B[q][4] for q in k)));oa=set(A)-k;ob=set(B)-k;print('only engine',len(oa),round(sum(A[q]['pnl'] for q in oa)),'only study',len(ob),round(sum(B[q][4] for q in ob)))
D_=sorted(k,key=lambda q:-abs(A[q]['pnl']-B[q][4]))[:14]
for q in D_:print(q,round(A[q]['pnl']),round(B[q][4]),'engine out m',A[q]['m'],A[q]['xw'][:20],'study out',B[q][7],'e',round(A[q]['e'],1),'lots',A[q]['lots'],'study q',B[q][11])
for q in sorted(ob)[:12]:print('only study',q,round(B[q][4]),'engine same day',[(p['b'],p['side'],p['m'],round(p['pnl']),p['lv']) for p in ps if p['day']==q[0] and (p['sym']=='NIFTY')==(q[1]==0)],'study same day',[(int(t[6])//5-1,int(t[3]),int(t[7]),round(t[4]),t[2]) for t in T if str(t[0])==q[0] and t[1]==q[1]])
