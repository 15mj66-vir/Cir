"""Every hedging strategy of the master class on NSE's real closing prices, NIFTY and BANK NIFTY monthly options, Jan 2018 to 24 Dec 2026.
Entry each fifth session with 12 to 36 days left. Costs: 23.6 a leg and side, taxes, half a point or 0.5% of the premium lost on each side of each leg. Size: today's lots at today's index level (every trade scaled to it).
Exits, all on closes: hold to four days before expiry (page 177), loss at half of the largest loss, gain at 60% of the largest gain, or the owner's rule of leaving when the trend that was traded breaks."""
import pickle,json,sys,datetime as dt,numpy as np,collections
sys.path.insert(0,'/home/claude/core'); import hedge as H, hmarket as M
D={}
for y in range(2018,2027): D.update(pickle.load(open(f'/home/claude/bt/{y}.pkl','rb')))
days=sorted(D); NOW=dict(NIFTY=(65,None),BANKNIFTY=(30,None)); C=collections.defaultdict(dict)
for d in days:
    for s,e,cp,k,c,v,S,st in D[d]: C[s,d].setdefault(e,{})[(cp,k if cp else 0.)]=(c,v,S,st)
IX={}
for s,f in(("NIFTY","%5ENSEI"),("BANKNIFTY","%5ENSEBANK")):
    j=json.load(open(f'/home/claude/bt/{f}.json'))['chart']['result'][0];q=j['indicators']['quote'][0];R=[]
    for i,t in enumerate(j['timestamp']):
        z=[q[k][i] for k in('open','high','low','close')]
        if None not in z: R.append((dt.datetime.utcfromtimestamp(t+19800).date(),*z,q['volume'][i] or 0))
    IX[s]=(np.array([r[0] for r in R]),*(np.array([r[k] for r in R],float) for k in range(1,6)))
def monthlies(s,d):
    """expiries that have a future = monthly"""
    return sorted(e for e,x in C[s,d].items() if (0,0.) in x)
def smile(x,S,T):
    """volatility by strike from traded out-of-the-money closes; None when thin"""
    F=x.get((0,0.),(0,))[0]
    if not F: return None
    q=H.carry(S,F,T); P=[]
    for (cp,k),(c,v,_,_) in x.items():
        if cp and v>20 and c>1 and (k-F)*cp>=0 and abs(k/F-1)<.12:
            z=H.iv(c,S,k,T,cp,q=q)
            if z: P.append((k,z))
    P.sort()
    if len(P)<8: return None
    K=np.array([p[0] for p in P]);V=np.array([p[1] for p in P]);return q,K,V,F
def px(x,sm,S,T,cp,k):
    if not cp: return sm[3]
    a=x.get((cp,k))
    if a and a[1]>50 and a[0]>0: return a[0]
    return H.price(S,k,T,float(np.interp(k,sm[1],sm[2])),cp,q=sm[0])
def run(s):
    dd,o,h,l,c,v=IX[s];pos={d:i for i,d in enumerate(dd)};lot=NOW[s][0];lastS=c[-1];step=50 if s=="NIFTY" else 100;out=[];ivs=[];T0=0
    usable=[d for d in days if d in pos]; SM={}
    def sm(d,e):
        if (d,e) not in SM:
            x=C[s,d].get(e);T=max((dt.date.fromisoformat(e)-d).days,.3)/365;SM[d,e]=smile(x,c[pos[d]],T) if x else None
        return SM[d,e]
    for n,d in enumerate(usable):
        i=pos[d];S=c[i];ms=[e for e in monthlies(s,d)];near=[e for e in ms if 12<=(dt.date.fromisoformat(e)-d).days<=36]
        e30=next((e for e in ms if (dt.date.fromisoformat(e)-d).days>=8),None);z=sm(d,e30) if e30 else None;av=float(np.interp(S,z[1],z[2])) if z else (ivs[-1] if ivs else .15);ivs.append(av)
        if n%5 or not near or n+3>=len(usable): continue
        e=near[0];far=ms[ms.index(e)+1] if ms.index(e)+1<len(ms) else None;x=C[s,d][e];z=sm(d,e);zf=sm(d,far) if far else None
        if not z or i<230: continue
        try: m=M.study(o[:i+1],h[:i+1],l[:i+1],c[:i+1],v[:i+1],av,ivs[:-1])
        except ValueError: continue
        T=(dt.date.fromisoformat(e)-d).days/365;at=round(S/step)*step;sd=S*np.interp(S,z[1],z[2])*T**.5
        path=[u for u in usable[n+1:] if u<=dt.date.fromisoformat(e)]
        for code in H.STRAT:
            for sw,ww in ((.5,.004),(1.,.004),(1.,.008),(.5,.015)):
                if code in("bull_call","bear_put","fly","collar","collar_dn") and sw==1. and ww==.004: continue
                if code in("calendar","straddle","prot_put","prot_call") and (sw,ww)!=(.5,.004): continue
                if code in("diagonal","covered","strangle") and ww!=.004 : continue
                w=max(step,round(S*ww/step)*step);sh=max(step,round(sd*sw/step)*step);L=[];X=[];bad=False
                for q,cp,off,fr in H.places(code,sh,w):
                    ex=far if fr else e;zz=zf if fr else z
                    if not zz: bad=True;break
                    k=at+off if cp else 0.;TT=(dt.date.fromisoformat(ex)-d).days/365
                    if cp and not (zz[1][0]<=k<=zz[1][-1]): bad=True;break
                    p=px(C[s,d][ex],zz,S,TT,cp,k);L.append(H.leg(q,cp,k,p,TT,float(np.interp(k,zz[1],zz[2])) if cp else .15));X.append(ex)
                if bad: continue
                f=lastS/S; fee=lambda P:sum(23.6+(.0022*p if g['cp'] else .0009*p)*lot*f*.5+max(.5*f,.005*p*f if g['cp'] else .0001*p*f)*lot for g,p in zip(L,P))
                r=H.profile(L,S,lot,0.,q=z[0]);ml=r['ml'];c0=fee([g['p'] for g in L]);ser=[]
                for u in path:
                    Su=c[pos[u]];P=[];ok=True
                    for g,ex in zip(L,X):
                        TT=max((dt.date.fromisoformat(ex)-u).days,0)/365
                        if TT==0: P.append(H.intrinsic(Su,g['K'],g['cp']) if g['cp'] else Su);continue
                        zz=sm(u,ex)
                        if not zz: ok=False;break
                        P.append(px(C[s,u][ex],zz,Su,TT,g['cp'],g['K']))
                    if not ok: continue
                    ser.append(((dt.date.fromisoformat(e)-u).days,sum(g['q']*(p-g['p']) for g,p in zip(L,P))*lot*f-c0-fee(P),Su,u))
                if len(ser)<3: continue
                M1=(ml*f+2*c0) if ml else None;G=r['mg']*f if r['mg'] else None;base=M1 or .06*lastS*lot;
                hold=next((y for y in ser if y[0]<=4),ser[-1]);R={}
                R['hold']=hold[1]
                R['stop']=next((y[1] for y in ser if y[1]<=-.5*base or G and y[1]>=.6*G or y[0]<=4),ser[-1][1])
                R['exp']=ser[-1][1]
                a=m['atr'];dv=dict(up=1,down=-1).get(H.STRAT[code][1],0);best=S*dv;tr=None
                for y in ser:
                    best=max(best,y[2]*dv)
                    if dv and (y[2]*dv<S*dv-1.5*a or y[2]*dv<best-3*a and best>S*dv) or not dv and H.STRAT[code][1]=="range" and abs(y[2]-S)>max(sh,w)+0*a or y[0]<=4: tr=y[1];break
                R['trail']=tr if tr is not None else ser[-1][1]
                out.append(dict(s=s,d=d.isoformat(),dte=(dt.date.fromisoformat(e)-d).days,k=code,sw=sw,ww=ww,ml=M1,mg=G,R=R,st=(m['dir'],m['stage'],m['phase'],m['comp'],m['hot'],m['score'],m['vol'].get('flow',0),bool(m['fol'] and m['fol']['ok'])),pop=r['pop'],mv=c[pos[hold[3]]]/S-1))
    return out
if __name__=="__main__":
    O=run(sys.argv[1]);pickle.dump(O,open(f'/home/claude/bt/res_{sys.argv[1]}.pkl','wb'));print(sys.argv[1],len(O),len({x['d'] for x in O}))
