from hunt import *
D=pickle.load(open('hunt.pkl','rb'));PP={ix:prep(ix,5) for ix in LOT}
print('घाटे की सीमा (योजना के हिस्से में) या इतने मिनट में फ़ायदा न हो तो बाहर')
for nm,k in [('cut 1.25',dict()),('cut .75',dict(cut=.75)),('cut .5',dict(cut=.5)),('cut .35',dict(cut=.35)),('cut .2',dict(cut=.2)),('cut .1',dict(cut=.1)),('not in gain 3m',dict(nf=3)),('5m',dict(nf=5)),('10m',dict(nf=10)),('15m',dict(nf=15)),('20m',dict(nf=20)),('30m',dict(nf=30)),('15m+cut.5',dict(nf=15,cut=.5))]:
    a=[];b=[]
    for ix in LOT:
        G=D[ix]['G'];Z=run(PP[ix],G,0,**k);l=D[ix]['day'][G[:,1].astype(int)]>='2025';a.append(Z[~l]);b.append(Z[l])
    a,b=np.concatenate(a),np.concatenate(b);f=lambda z:(np.nanmean(z[:,1]),100*np.nanmean(z[:,0]>0),np.nanmean(z[z[:,0]<0,0]),np.nanmean(z[z[:,0]>0,0]))
    print('%-16s before %+.3f win%3.0f loss%6.0f gain%6.0f | after %+.3f win%3.0f loss%6.0f gain%6.0f'%(nm,*f(a),*f(b)))
