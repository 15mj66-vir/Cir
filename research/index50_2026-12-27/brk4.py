from brk3 import *
print('######')
S=lambda P,**k:g2(P,flt={},**k)
for ex in(0,1,7,9,11,6,8,10):full('floor1 plan2000 '+EXI[ex],[S(P,ex=ex,stop=2,risk=2000.) for P in PP])
