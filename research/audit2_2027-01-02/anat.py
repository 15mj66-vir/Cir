"""Anatomy of the trades the setup team takes: where does the loss come from, and what did the big moves of the day look like to the app."""
import warnings;warnings.filterwarnings('ignore')
from port import *
K=dict(ex=0,cut=.75,nf=0,itm=0);c=lambda n,G:G[:,J[n]]
E=lambda G:(c('volx',G)>=.84)&((c('dayp',G)>-.08)|(G[:,0]==3))&(c('strad',G)<.75)
T=book(E,**K)   # day, ix, f, s, pnl,R,m0,z,pts,best,r0,q
y=np.array([t[4] for t in T]);dur=np.array([t[7]-t[6] for t in T]);pts=np.array([t[8] for t in T]);best=np.array([t[9] for t in T]);R=np.array([t[5] for t in T])
L=y<=0;print('trades',len(y),'loss',L.sum(),'sum loss',y[L].sum(),'sum win',y[~L].sum())
b=np.array([t[9]/ (1 if t[1]==0 else 3.2) for t in T]) # in NIFTY points
for a,z in((-1,5),(5,15),(15,30),(30,50),(50,1e9)):q=L&(b>a)&(b<=z);print('losers whose best was %g..%g NIFTY pts: n%4d %3.0f%% sum%8.0f'%(a,z,q.sum(),100*q.sum()/L.sum(),y[q].sum()))
print('losers: index moved our way at exit but option lost',(L&(pts>0)).sum(),y[L&(pts>0)].sum())
print('minutes held losers',np.percentile(dur[L],[10,25,50,75,90]),'winners',np.percentile(dur[~L],[10,25,50,75,90]))
s=np.sort(y)[::-1];print('top 50 wins sum',s[:50].sum(),'top 5% ',s[:len(s)//20].sum(),'rest',s[len(s)//20:].sum())
# cost share
cost=[]
for t in T:cost.append(t[11])
# the day's big swings: greedy, move>=.5% of index, give-back <.2%
def swings(S,up=.005,dn=.002):
    out=[];i=0;n=len(S);lo=hi=0
    d=0;e=0;st=0
    for m in range(1,n):
        if d==0:
            if S[m]>S[hi]:hi=m
            if S[m]<S[lo]:lo=m
            if S[m]/S[lo]-1>=dn:d=1;st=lo;e=m
            elif 1-S[m]/S[hi]>=dn:d=-1;st=hi;e=m
        elif (S[m]-S[e])*d>0:e=m
        elif abs(S[m]/S[e]-1)>=dn and (S[m]-S[e])*d<0:
            if abs(S[e]/S[st]-1)>=up:out.append((st,e,d))
            st=e;d=-d;e=m
    if d and abs(S[e]/S[st]-1)>=up:out.append((st,e,d))
    return out
Q=dict(n=0,seen=0,take=0);rows=[]
for i,ix in enumerate(LOT):
    P=PP[ix];G=D[ix]['G'];by={}
    for g in range(len(G)):by.setdefault(int(G[g,1]),[]).append(g)
    tk={}
    for t in T:
        if t[1]==i:tk.setdefault(t[0],[]).append(t)
    m_=E(G)
    for d in range(15,len(P['day'])):
        for st,e,s in swings(P['S'][d]):
            if st>325:continue
            mv=abs(P['S'][d,e]-P['S'][d,st]);sg=[g for g in by.get(d,[]) if G[g,3]==s and st<=G[g,2]*5+4<e]
            first=min(((P['S'][d,int(G[g,2])*5+4]-P['S'][d,st])*s/mv for g in sg),default=np.nan)
            ok=[g for g in sg if m_[g]]
            mine=[t for t in tk.get(P['day'][d],[]) if t[3]==s and t[6]<e and t[7]>st]
            why='none'
            if sg and not ok:
                w=[('weak' if not G[g,J['volx']]>=.84 else 'day' if not(G[g,J['dayp']]>-.08 or G[g,0]==3) else 'dear') for g in sg];why='dear' if 'dear' in w else 'day' if 'day' in w else 'weak'
            elif ok and not mine:why='busy'
            elif mine:why='taken'
            rows.append((P['day'][d][:4],i,mv/P['S'][d,st]*100,first,why,sum(t[4] for t in mine),len(mine),e-st))
import collections
print('big swings >=0.5%:',len(rows),'per index',collections.Counter(r[1] for r in rows))
n=len(rows)
for w in('none','weak','day','dear','busy','taken'):
    q=[r for r in rows if r[4]==w];print('%-6s %5d %3.0f%%  median size %.2f%%  recognised after %.0f%% of move'%(w,len(q),100*len(q)/n,np.median([r[2] for r in q]) if q else 0,100*np.nanmedian([r[3] for r in q]) if q and w!='none' else 0))
q=[r for r in rows if r[4]=='taken'];v=np.array([r[5] for r in q]);print('taken swings: in gain',(v>0).sum(),'in loss',(v<=0).sum(),'sum',v.sum(),'avg gain',v[v>0].mean())
for lo,hi in((.5,.75),(.75,1),(1,1.5),(1.5,9)):
    q=[r for r in rows if lo<=r[2]<hi];t=[r for r in q if r[4]=='taken'];v=np.array([r[5] for r in t]);print('swing %.2f-%.2f%%: n%5d taken%4d gain%4d sum%9.0f dear%5d'%(lo,hi,len(q),len(t),(v>0).sum(),v.sum(),sum(r[4]=='dear' for r in q)))
