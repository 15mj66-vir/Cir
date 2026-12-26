from wf import *
r=np.load(W+'so_res.npy');x,q,d,f,t,u,g,ml,rr,i=r.T;q=q.astype(int);t=t.astype(int);y=yr[t];s=STG[t];FN='buy itm sell naked'.split();b=br[t]
print(len(r),'cap: median max loss',[(FN[k],round(np.median(ml[f==k]))) for k in range(4)])
def show(m):
    a=g[m&(y<=2021)];c=g[m&(y>2021)]
    if len(a)<80 or len(c)<80:return None
    pf=lambda v:v[v>0].sum()/max(1e-9,-v[v<0].sum())
    return len(a)+len(c),a.mean(),c.mean(),100*(c>0).mean(),pf(a),pf(c),sum(g[m&(y==z)].mean()>0 for z in range(2016,2027) if (m&(y==z)).sum()>20)
H=[]
for k in range(len(KY)):
    for dd in(1,-1):
        for fm in range(4):
            m=(q==k)&(d==dd)&(f==fm);v=show(m)
            if v:H.append((v[1]+0,KY[k],dd,FN[fm],'all',v))
            for w in range(4):
                v=show(m&(s==w))
                if v:H.append((v[1],KY[k],dd,FN[fm],SN[w][:6],v))
print('cells',len(H),'train>0:',sum(h[5][1]>0 for h in H),'both>0:',sum(h[5][1]>0 and h[5][2]>0 for h in H))
for h in sorted(H,key=lambda h:-h[0])[:32]:print(f"{h[1]:8s}{h[2]:+d} {h[3]:5s} {h[4]:7s} n={h[5][0]:5d} train {h[5][1]:+.3f} test {h[5][2]:+.3f} win {h[5][3]:.0f}% pf {h[5][4]:.2f}/{h[5][5]:.2f} good years {h[5][6]}")
print('--all-stage rows by form')
for fm in range(4):
    for dd in(1,-1):
        m=(f==fm)&(d==dd)&(q!=KY.index('RAND'));n=(f==fm)&(d==dd)&(q==KY.index('RAND'));print(FN[fm],dd,'setups',show(m)[1:4],'random',show(n)[1:4])
# yesterday's live plan on years it never saw
for nm,m in [('BD sell, breadth>.5',(q==KY.index('B55'))&(d<0)&(f==2)&(b>.5)),('B20 short sell br>.5',(q==KY.index('B20'))&(d<0)&(f==2)&(b>.5)),('RETEST short itm br>.5',(q==KY.index('RETEST'))&(d<0)&(f==1)&(b>.5)),('B55 short itm br>.5',(q==KY.index('B55'))&(d<0)&(f==1)&(b>.5))]:
    print(nm,[(z,int((m&(y==z)).sum()),round(float(g[m&(y==z)].mean()),2)) for z in range(2016,2027) if (m&(y==z)).sum()])
