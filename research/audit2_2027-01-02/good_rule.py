from s2 import *
VG=lambda G:GOOD(G)&(G[:,0]<=1)&(c("far",G)>1)&((G[:,3]<0)|((c("gap",G)<.3)&(c("lastday",G)<.6)))
RULE=lambda G:CH(G)|VG(G)
