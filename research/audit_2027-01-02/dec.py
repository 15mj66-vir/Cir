import re,warnings;warnings.filterwarnings('ignore')
s=open('brk.py').read().split("if __name__")[0]
a=s.index("            if ctx:");b=s.index("            q=(l[d,b] if s>0",a)
s=s[:a]+"""            ot=(x0-(PH[d]+PL[d])/2)/max(PH[d]-PL[d],1e-9)*s
            if ctx&1 and not ot>1:continue
            if ctx&2 and s>0 and not((o[d,0]-PC[d])/adr[d]<.3 and (PC[d]-PC2[d])/adr[d]<.6):continue
            j=int(round((at-K0[d])/step))
            if ctx&4:
                if j<0 or j>63:continue
                if not (C[d,0,j,i]+C[d,1,j,i])/x0*100<1:continue
"""+s[b:]
s=s.replace('cache=True','');exec(s)
PP=[prep(ix,5) for ix in LOT]
def R(t,ctx,mx=4):
    L=[go(P,7,1,ctx,6,0,mx,2000.,.75) for P in PP];r=np.concatenate(L);dy=np.concatenate([P['day'][x[:,0].astype(int)] for P,x in zip(PP,L)]);y=r[:,2];u,v=np.unique(dy,return_inverse=True);e=np.cumsum(np.bincount(v,y));print('%-28s n%5d win%3.0f tot%8.0f fall%7.0f'%(t,len(y),100*(y>0).mean(),y.sum(),(np.maximum.accumulate(np.r_[0,e])[1:]-e).max()),{k:int(y[np.char.startswith(dy.astype(str),k)].sum()) for k in('2022','2023','2024','2025','2026')})
print('DEC5');R('now',7);R('no range rule',6);R('no CALL-overrun rule',5);R('no premium rule',3);R('no day cap',7,99);R('nothing',0)
