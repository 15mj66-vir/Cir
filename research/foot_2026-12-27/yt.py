import sys,time,pickle,concurrent.futures as cf,numpy as np
sys.path[:0]=['/home/claude/cir'];import data as D
z=np.load('panel.npz');N=list(map(str,z['n']));tv=np.nanmean(z['x'][5][:,-60:],1);tv=np.nan_to_num(tv);S=[N[i] for i in np.argsort(-tv)[:130]]
def f(y,r,i):
    for k in range(4):
        try:
            j=D.chart(y,r,i);q=j['indicators']['quote'][0];L=[x for x in zip(j['timestamp'],q['open'],q['high'],q['low'],q['close'],q['volume']) if None not in x];return [np.array(a,float) for a in zip(*L)]
        except Exception as e:time.sleep(1+k)
with cf.ThreadPoolExecutor(5) as ex:
    R=dict(zip(S,ex.map(lambda s:f(s+'.NS','60d','5m'),S)));R['NIFTY']=f('^NSEI','60d','5m')
pickle.dump({k:v for k,v in R.items() if v},open('y5.pkl','wb'));print(len(R),sum(v is not None for v in R.values()),len(R['NIFTY'][0]))
