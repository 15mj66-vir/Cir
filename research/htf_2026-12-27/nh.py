"""NIFTY by the hour, 2017-26: does the engine's word, and an hour that turns with or against it, say anything about what comes next? Daily, weekly, monthly candles end the day before; hours end at the moment of asking."""
import sys,glob,csv,pickle,datetime as dt,numpy as np
from multiprocessing import Pool
sys.path[:0]=['/home/claude/cir'];import htf as H,data as D
R=[]
for f in sorted(glob.glob('/home/claude/lab/nf/1min/*/*.csv')):
    for x in csv.DictReader(open(f)):R.append((int(x['Epoch']),float(x['Open']),float(x['High']),float(x['Low']),float(x['Close'])))
R=np.array(sorted(set(R)));t=R[:,0].astype(int);day=(t+19800)//86400;m=(t+19800)%86400//60;k=(m>=555)&(m<930);R,t,day,m=R[k],t[k],day[k],m[k]
def grp(g):
    a=np.r_[0,np.where(np.diff(g)!=0)[0]+1];e=np.r_[a[1:],len(g)]-1;return a,[R[a,1],np.maximum.reduceat(R[:,2],a),np.minimum.reduceat(R[:,3],a),R[e,4],np.zeros(len(a))]
ah,hb=grp(day*100+(m-555)//60);ad,db=grp(day);hd=day[ah];dd=day[ad];days=[dt.date(1970,1,1)+dt.timedelta(int(q)) for q in dd];th=t[ah]
def one(i):
    j=int(np.searchsorted(dd,hd[i]))
    if j<300:return None
    a=max(0,i-600);x=H.read(days[:j],[q[:j] for q in db],days[j],([int(q) for q in th[a:i+1]],[q[a:i+1] for q in hb]),now=th[i]+3600)
    if not x:return None
    v=H.votes(x);q=H.decide(x);c=hb[3];at=x['atr'];f=lambda n:(c[i+n]-c[i])/at if i+n<len(c) else np.nan;e=j;ed=(db[3][e]-c[i])/at
    return (i,days[j].isoformat(),v,q['b'],q['ag'],f(1),f(7),f(35),ed)
if __name__=='__main__':
    with Pool(2) as p:L=[x for x in p.imap(one,range(len(hd)),200) if x]
    pickle.dump(L,open('nh.pkl','wb'));print(len(L),L[0][1],L[-1][1])
