from diag import *
def cells(o):return [round(np.mean([x[3] for x in o if x[1]==ix and x[2]==s and (x[0]>='2025')==l] or [0])) for ix in('NIFTY','SENSEX') for s in(-1,1) for l in(False,True)]
print('NI PUT b/s, NI CALL b/s, SE PUT b/s, SE CALL b/s');A=run();print('as it is',cells(A))
for tr in(5.,6.):
    for p in(0,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.):
        o=run(pull=p,trail=tr,cut=1.25);y=[x[3] for x in o];Y={}
        for x in o:Y[x[0][:4]]=Y.get(x[0][:4],0)+x[3]
        print(tr,p,round(sum(y)),len(y),cells(o),{k:round(v/1000) for k,v in sorted(Y.items())})
# the same money rule, by what each of the 60-day windows gave
d=sorted({str(x) for x in D['NIFTY'][0]});v={}
for x in A:v[x[0]]=v.get(x[0],0)+x[3]
w=[sum(v.get(k,0) for k in d[i:i+60]) for i in range(120,len(d)-59,20)];print('60-day windows: median',np.median(w),'worst',min(w),'best',max(w),'share in gain',np.mean(np.array(w)>0),'last',w[-1]);print('trades above 10000:',sum(x[3]>1e4 for x in A),'their sum',round(sum(x[3] for x in A if x[3]>1e4)),'the rest',round(sum(x[3] for x in A if x[3]<=1e4)))
r1=[x for x in run(risk=10000) if x[0]>='2026-08-18'];print('plan 10000 in the last 60:',round(sum(x[3] for x in r1)),len(r1))
