import sys,time,json,numpy as np
sys.path.insert(0,'/home/claude/cir'); import evolve as V
z=np.load('/home/claude/w/tac/panel.npz'); X=z['x'].astype(np.float32); d=z['d']; n=X.shape[2]
k0,k1=int(sys.argv[1]),int(sys.argv[2])
def uni(X):
    to=np.nan_to_num(X[5]).astype(float); cs=np.cumsum(np.insert(to,0,0,axis=1),1); T=np.zeros(to.shape); T[:,60:]=(cs[:,61:]-cs[:,1:-60])/60
    return (T>1e8)&~np.isnan(X[3])&(np.nan_to_num(X[3])>20)
W=430; NEXT=63; R=[]
E=list(range(W,n-NEXT-13,NEXT))
for e in E[k0::k1]:
    t=time.time(); w=X[:,:,e-W:e]; al=np.nanmax(np.nan_to_num(w[5]),1)>3e7; w=w[:,al]; U=uni(w); r=V.lab(w,U,seed=e)
    x=X[:,:,e-W:e+NEXT+12][:,al]; F,c=V.terms(x,uni(x)); Y=V.ahead(c,uni(x)); D=np.arange(W-1,W-1+NEXT-3,V.HOLD); b=V.basket(V.ev(r['T'],F),Y,D)
    m=V.basket(F['r126'],Y,D)
    R.append(dict(day=str(d[e]),ok=r['ok'],s=r['s'],bar=r['bar'],t=r['t'],a=r['a'],T=r['say'],next=[round(float(v),4) for v in b],mom=[round(float(v),4) for v in m])); print(R[-1],round(time.time()-t,1),flush=True)
json.dump(R,open(f'/home/claude/w/wf{k0}.json','w'),ensure_ascii=False)
E</parameter>
<parameter name="description">Refine the luck test and write the walk-forward check</parameter>
</tool>
<tool name="Bash">
<parameter name="command">cat /tmp/claude-0/-home-claude/*/tasks/btt3mmycx.output; ls /home/claude/w/tac/raw | wc -l; sed -n '1,12p' catalog.py | cut -c1-600; grep -n "def \|^SEEN\|^STAT\|^GROUPS" catalog.py | cut -c1-300; python3 - <<'E'
import catalog as C
v=C.view({}) 
print(type(v), list(v)[:10]); 
g=v.get('groups') or v.get('rows'); print(str(g)[:900])
