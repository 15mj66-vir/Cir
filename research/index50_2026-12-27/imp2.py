from diag import *
def rr(o,t):y=np.array([x[3] for x in o]);r(o,t);print('      over 5000: %d, worst %d, above +10000: %d, last60 %d in %d trades'%((y<-5000).sum(),y.min(),(y>10000).sum(),sum(x[3] for x in o if x[0]>='2026-08-18'),sum(x[0]>='2026-08-18' for x in o)))
rr(run(),'as it is')
for p in(.3,.45,.6):
    for sm in(1.,1.2):
        for tr in(5.,6.):
            for mx in(2,3):rr(run(pull=p,stopm=sm,trail=tr,mx=mx,cut=1.5),f'pull{p} stop{sm} tr{tr} mx{mx}')
b=dict(pull=.45,stopm=1.,trail=6.,mx=3)
print('---- around the middle');
for c in(1.,1.25,1.5,0):rr(run(**b,cut=c),f'cut {c}')
for i in(1,2,3,4):rr(run(**b,cut=1.25,itm=i),f'itm {i}')
for k in(3500,4000,5000):rr(run(**b,cut=1.25,risk=k),f'plan {k}')
