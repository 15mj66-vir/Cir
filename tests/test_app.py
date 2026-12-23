"""End-to-end tests against a fake Dhan server: no real broker, no real money."""
import os, sys, tempfile, threading, json, time, datetime as dt, http.server
import pytest
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,R)
class Fake:
    def __init__(s): s.reset()
    def reset(s): s.px=100.0; s.orders={}; s.fill='full'; s.reject=None; s.drop=False; s.age=0; s.n=0; s.funds=5e6; s.ip='1.2.3.4'; s.opt=100.0; s.placed=[]; s.guards={}; s.greject=None
F=Fake()
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a):pass
    def out(s,j,c=200):
        b=json.dumps(j).encode(); s.send_response(c); s.send_header('Content-Length',str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        p=s.path
        if p=='/profile':return s.out(dict(dhanClientId='1000000001')) if len(s.headers['access-token'])>49 and 'bad' not in s.headers['access-token'] else s.out(dict(errorCode='DH-901',errorMessage='x'),401)
        if p=='/fundlimit':return s.out(dict(availabelBalance=F.funds))
        if p=='/ip/getIP':return s.out(dict(primaryIP=F.ip))
        if p=='/holdings':return s.out([])
        if p=='/positions':return s.out([])
        if p.startswith('/orders/external/'):
            o=[o for o in F.orders.values() if o['correlationId']==p.split('/')[-1]]
            return s.out(o[0]) if o else s.out(dict(errorCode='DH-907',errorMessage='none'),404)
        if p.startswith('/orders/'):
            i=p.split('/')[-1];g=F.guards.get(i)
            if g and g['orderStatus']=='PENDING' and (F.px if g['exchangeSegment']=='NSE_EQ' else F.opt)<=g['triggerPrice']:g.update(orderStatus='TRADED',filledQty=g['quantity'],averageTradedPrice=g['triggerPrice'])
            return s.out(g or F.orders[i])
    def do_DELETE(s):
        i=s.path.split('/')[-1];o=F.guards.get(i) or F.orders[i]
        if o['orderStatus']=='PENDING':o['orderStatus']='CANCELLED'
        s.out(o)
    def do_POST(s):
        b=json.loads(s.rfile.read(int(s.headers['Content-Length']))); p=s.path
        if p=='/marketfeed/quote':
            t=(dt.datetime.now(dt.timezone(dt.timedelta(hours=5.5)))-dt.timedelta(seconds=F.age)).strftime('%d/%m/%Y %H:%M:%S')
            return s.out(dict(data={g:{str(i):dict(last_price=F.px if g=='NSE_EQ' else F.opt,last_trade_time=t,depth=dict(buy=[dict(price=(F.px if g=='NSE_EQ' else F.opt)-.1,quantity=9)],sell=[dict(price=(F.px if g=='NSE_EQ' else F.opt)+.1,quantity=9)])) for i in ids} for g,ids in b.items()}))
        if p=='/optionchain/expirylist':return s.out(dict(data=[(dt.date.today()+dt.timedelta(d)).isoformat() for d in(0,3,10,17,31)]))
        if p=='/optionchain':
            pr=lambda k,t:max(2,(k-25000 if t=='pe' else 25000-k)*.5+120)
            return s.out(dict(data=dict(last_price=25010,oc={f'{k}.000000':{t:dict(security_id=k*10+(t=='ce'),top_ask_price=pr(k,t)+.5,top_bid_price=pr(k,t)-.5) for t in('ce','pe')} for k in range(22000,28050,50)})))
        if p=='/orders' and b['orderType']=='STOP_LOSS':   # a stop-loss order waits at the exchange
            if F.greject:return s.out(dict(errorCode='DH-906',errorMessage=F.greject),400)
            F.n+=1;F.guards['g%d'%F.n]=dict(b,orderId='g%d'%F.n,orderStatus='PENDING',filledQty=0,averageTradedPrice=0);return s.out(dict(orderId='g%d'%F.n,orderStatus='TRANSIT'))
        if p=='/orders':
            F.placed.append(b)
            if F.reject:return s.out(dict(errorCode='DH-906',errorMessage=F.reject),400)
            F.n+=1;q=b['quantity'];f={'full':q,'none':0,'part':q//2,'oms':0}[F.fill if not isinstance(F.fill,list) else F.fill.pop(0) if len(F.fill)>1 else F.fill[0]]
            o=dict(b,orderId=str(F.n),orderStatus='TRADED' if f==q else 'REJECTED' if F.fill=='oms' else 'PENDING',filledQty=f,averageTradedPrice=b['price'] if f else 0,omsErrorDescription='IP not whitelisted' if F.fill=='oms' else '');F.orders[str(F.n)]=o
            if F.drop:F.drop=False;s.close_connection=True;s.connection.close();return
            return s.out(dict(orderId=str(F.n),orderStatus='TRANSIT'))
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
os.environ.update(MM_DHAN=f'http://127.0.0.1:{srv.server_port}',MM_LOOP='0',MM_DATA=tempfile.mkdtemp(),MM_SETUP='s'*24,MM_ORDER_WAIT='0.4')
import app as A, market as mk, strategies as st
from engine import Refuse
from fastapi.testclient import TestClient
E,S=A.E,A.S; T0=dt.datetime(2026,12,22,10,0,tzinfo=mk.IST); clock=[T0]
mk.now=lambda:clock[0]; mk.yahoo_quotes=lambda s:{}
TOK='t'*60
@pytest.fixture(autouse=True)
def clean():
    F.reset(); clock[0]=T0
    for t in('proposals','trades','orders','audit','kv','sessions'):
        if t=='kv':S.x("DELETE FROM kv WHERE k NOT IN('vapid','vapid_pub','pw')")
        else:S.x(f'DELETE FROM {t}')
    E.quotes={};E.bars={};E.err={};E.server_ip='1.2.3.4';E.dhan=None;E._y=0;A.tries.clear()
    S.set('dhan_client','1000000001');S.secret_set('dhan_token',TOK);E.load_dhan();E.check_dhan()
    E.dhan._q=0;S.set('auto_paper',False);S.set('forecast_gate',False)
import strategies as st_
RR_STOCK=list(st_.RULES)
def prop(sym='TITAN',ref=100.0,atr=2.0,qty=None,strat='pullback_ema20'):
    inst=dict(kind='EQ',key='NSE_EQ:3506',tick=.05,lot=1,name=sym);stop=ref-2.5*atr;q=qty or E.size(inst,ref,stop)
    return S.x("INSERT INTO proposals(symbol,strategy,signal_date,ref,atr,stop,qty,risk,reason,status,created,expires,inst) VALUES(?,?,?,?,?,?,?,?,'',?,?,?,?)",sym,strat,'2026-12-21',ref,atr,stop,q,q*(ref-stop),'new',time.time(),time.time()+9999,json.dumps(inst)).lastrowid
def live():S.set('mode','live');S.set('live_on',True)
def tr():return S.q('SELECT * FROM trades ORDER BY id DESC')[0]
def tick():E.dhan and setattr(E.dhan,'_q',0);E.tick()

def test_size_within_half_percent():
    inst=dict(kind='EQ');q=E.size(inst,100,95);assert q*5<10000 and q*5>8500
    assert E.size(inst,100,99.9)*100<=.2*2e6+1
def test_no_buy_without_yes(): prop();tick();assert not S.q('SELECT * FROM trades')
def test_paper_buy_stop_exit():
    i=prop();E.decide(i,True);tick();t=tr();assert t['status']=='open' and t['mode']=='paper' and not F.placed
    F.px=94;tick();t=tr();assert t['status']=='closed' and t['exit_reason']=='नुकसान शुरू होते ही काटा' and -13500<t['pnl']<-9000   # a sudden gap can still jump over the cut
def test_double_yes():
    i=prop();E.decide(i,True)
    with pytest.raises(Refuse):E.decide(i,True)
    tick();tick();assert len(S.q('SELECT * FROM trades'))==1
def test_stale_quote_blocks(): F.age=400;E.decide(prop(),True);tick();assert not S.q('SELECT * FROM trades')
def test_moved_price_blocks(): E.decide(prop(),True);F.px=103;tick();assert not S.q('SELECT * FROM trades') and S.q('SELECT * FROM proposals')[0]['status']=='blocked'
def test_expired(): i=prop();S.x('UPDATE proposals SET expires=1');pytest.raises(Refuse,E.decide,i,True)
def test_kill_blocks_entry_not_exit():
    E.decide(prop(),True);tick();S.set('kill',True);pytest.raises(Refuse,E.decide,prop('LT'),True);F.px=90;tick();assert tr()['status']=='closed'
def test_daily_loss_lock():
    for s in('A','B','C','D'):E.decide(prop(s),True)
    tick();assert len(E.open_trades())==4;F.px=94;tick();assert E.limit_hit('paper');pytest.raises(Refuse,E.decide,prop('X'),True)
    clock[0]=T0+dt.timedelta(days=1);assert not E.limit_hit('paper')
def test_live_gates():
    S.set('mode','live');pytest.raises(Refuse,E.decide,prop(),True);S.set('live_on',True);E.server_ip='9.9.9.9';pytest.raises(Refuse,E.decide,S.q('SELECT id FROM proposals')[0]['id'],True);assert not F.placed
def test_live_buy_sell():
    live();E.decide(prop(),True);tick();t=tr();assert t['status']=='open' and len(F.placed)==1 and F.placed[0]['productType']=='CNC'
    F.px=94;tick();assert tr()['status']=='closed' and [o['transactionType'] for o in F.placed]==['BUY','SELL'] and F.placed[1]['quantity']==t['bought']
def test_live_partial_then_rest():
    live();F.fill=['part','full'];E.decide(prop(),True);tick()
    for _ in range(4):S.x('UPDATE trades SET next_try=0');tick()
    t=tr();assert t['status']=='open' and t['bought']==t['qty']==sum(o['filledQty'] for o in F.orders.values())
def test_live_lost_reply_no_duplicate():
    live();F.drop=True;E.decide(prop(),True);tick()
    for _ in range(3):S.x('UPDATE trades SET next_try=0');tick()
    t=tr();assert t['status']=='open' and len(F.placed)==1 and t['bought']==F.placed[0]['quantity']
def test_live_never_fills():
    live();F.fill='none';E.decide(prop(),True);tick()
    for _ in range(6):S.x('UPDATE trades SET next_try=0');tick()
    assert tr()['status']=='failed' and len(F.placed)==3 and all(o['orderStatus']=='CANCELLED' for o in F.orders.values())
@pytest.mark.parametrize('how',['oms','api'])
def test_live_reject_stops(how):
    live()
    if how=='oms':F.fill='oms'
    else:F.reject='Invalid IP'
    E.decide(prop(),True);tick()
    for _ in range(3):S.x('UPDATE trades SET next_try=0');tick()
    assert tr()['status']=='failed' and len(F.placed)==1
def test_exit_reject_alerts_and_retries():
    live();E.decide(prop(),True);tick();F.reject='DDPI missing';F.px=94;tick();t=tr();assert t['status']=='exiting' and any('खुद बेचें' in a['text'] for a in S.q('SELECT * FROM audit'))
    F.reject=None;S.x('UPDATE trades SET next_try=0');tick();assert tr()['status']=='closed'
def test_restart_midorder():
    live();F.fill='none';E.decide(prop(),True);tick();o=list(F.orders.values())[0];o.update(orderStatus='TRADED',filledQty=o['quantity'],averageTradedPrice=o['price'])
    from engine import Engine
    e2=Engine(S);e2.server_ip='1.2.3.4';S.x('UPDATE trades SET next_try=0');e2.tick();assert tr()['status']=='open' and len(F.placed)==1
def test_manual_flow():
    S.set('mode','manual');E.decide(prop(),True);tick();t=tr();assert t['status']=='wait_buy';E.manual(t['id'],'BUY',100,101);t=tr();assert t['status']=='open' and abs(t['stop']-95.9)<.1
    F.px=95;tick();assert tr()['status']=='wait_sell';E.manual(t['id'],'SELL',100,95);assert tr()['status']=='closed' and not F.placed
def test_split_guard():
    E.decide(prop(),True);tick()
    class B:close=[100.0];dates=[mk.last_done(T0)]
    E.bars={'TITAN':B};F.px=50;tick();assert tr()['status']=='open'
class Bars_:
    def __init__(s,low,close,n0=dt.date(2026,12,22)):
        s.low=low;s.close=close;s.dates=[n0-dt.timedelta(days=len(low)-1-i) for i in range(len(low))];s.ind={'atr':[2.0]*len(low)}
    def __len__(s): return len(s.low)
def test_daily_zone_trailing():
    E.decide(prop(),True);tick();S.x("UPDATE trades SET opened=?",(T0-dt.timedelta(days=3)).timestamp());clock[0]=T0.replace(hour=16);a=tr()['stop']
    low=[100+i for i in range(12)]+[105,104,106,107,108,109,110];E.bars={'TITAN':Bars_(low,[x+3 for x in low])};E.trail();assert tr()['stop']==103.5>a
    S.x("UPDATE trades SET trail_day='2026-12-21',opened=?",T0.timestamp());low2=[100+i for i in range(12)]+[112,109,113,114,115,116,117,118];E.bars={'TITAN':Bars_(low2,[x+3 for x in low2])};E.trail();assert tr()['stop']==103.5   # confirmed before entry: not used
def test_entry_stop_at_demand():
    low=[96.0]*0+[95+abs(i-20)*.5 for i in range(32)];E.bars={'TITAN':Bars_(low,[100.0]*32,dt.date(2026,12,21))};E.decide(prop(),True);tick();t=tr();assert t['stop']==94.5;E.bars={}

OPT=dict(a=(dict(vix_rank=.2,side='up',squeeze=False,phase='up_slow'),['vix_low_put','vix_low_spread']),c=(dict(vix_rank=.5,side='up',squeeze=False,phase='up_slow',thrust=True),['thrust_call']),d=(dict(vix_rank=.8,side='down',squeeze=False,phase='down_slow'),['put_calendar']),e=(dict(vix_rank=.8,side='mid',squeeze=False,phase='choppy'),['fear_call','call_backspread']))
@pytest.mark.parametrize('k',list(OPT))
def test_options_propose(k,monkeypatch):
    import engine;monkeypatch.setattr(engine.time,'sleep',lambda *_:None)
    m,want=OPT[k];S.set('market',dict(m,day='2026-12-21',vix=13.0,rsi=50));clock[0]=T0;S.set('capital',2e6)
    monkeypatch.setattr(mk,'now',lambda:dt.datetime.now(mk.IST).replace(hour=10));monkeypatch.setattr(mk,'last_done',lambda n=None:dt.date(2026,12,21));monkeypatch.setattr(mk,'trading_day',lambda d:True)
    E.scan_options();P=S.q('SELECT * FROM proposals');got={p['strategy'] for p in P};logs=[a['text'] for a in S.q('SELECT * FROM audit')]
    assert got|{w for w in want if any('सीमा से ज़्यादा' in l or 'आज का भाव' in l for l in logs)}>=set(want),logs
    assert all(p['risk']<=10000 for p in P)
    for p in P:
        i=json.loads(p['inst']);assert i['ml']>0 and p['stop']<p['ref'] and (p['take'] is None or p['take']>p['ref'])
def test_option_paper_cycle():
    inst=dict(kind='OPT',key='NSE_FNO:5',legs=[dict(g=1,key='NSE_FNO:5',label='x')],tick=.05,lot=65,expiry='2026-12-31',name='P',ml=100,mp=300,und='NIFTY')
    i=S.x("INSERT INTO proposals(symbol,strategy,signal_date,ref,atr,stop,qty,risk,reason,status,created,expires,inst) VALUES('NIFTY','vix_low_put','x',100,0,50,130,7000,'','new',?,?,?)",time.time(),time.time()+999,json.dumps(inst)).lastrowid
    E.decide(i,True);tick();assert tr()['status']=='open';F.opt=300;tick();assert tr()['status']=='open';F.opt=180;tick();t=tr();assert t['status']=='closed' and t['pnl']>0
def test_web_security():
    S.x("DELETE FROM kv WHERE k='pw'");c=TestClient(A.app)
    assert c.get('/api/state').status_code==401 and c.post('/api/setup',json=dict(key='bad',password='x'*12)).status_code==403
    assert c.post('/api/setup',json=dict(key='s'*24,password='longpassword1')).status_code==200;assert c.post('/api/setup',json=dict(key='s'*24,password='longpassword1')).status_code==400
    h={'X-MM':'1'};assert c.post('/api/set',json=dict(k='kill',v=1)).status_code==403 and c.post('/api/set',json=dict(k='kill',v=1),headers=h).status_code==200
    r=c.get('/api/state');assert r.status_code==200 and TOK not in r.text and '1000000001' not in r.text
    assert c.post('/api/set',json=dict(k='mode',v='live'),headers=h).status_code==409
    assert c.post('/api/dhan',json=dict(client='1000000001',token='bad'+'x'*60),headers=h).status_code==409 and E.dhan.token==TOK
    assert c.post('/api/dhan',json=dict(client='1000000001',token='n'*60),headers=h).status_code==200 and E.dhan.token=='n'*60 and 'n'*60 not in str(S.q('SELECT v FROM kv'))
    c2=TestClient(A.app)
    for _ in range(8):c2.post('/api/login',json=dict(password='no'))
    assert c2.post('/api/login',json=dict(password='longpassword1')).status_code==429
def test_trial_strategy_paper_only():
    S.set('mode','manual');pytest.raises(Refuse,E.decide,prop(strat='thrust'),True);S.set('mode','paper');assert E.decide(prop('LT',strat='thrust'),True)
def test_min_risk_reward():
    for k in RR_STOCK: assert st_.RULES[k]['test']['atr']['rr']>=2
    assert [k for k in st_.OPTIONS if not st_.rr_ok(k)]==['vix_high_condor','call_butterfly','straddle','breakdown_put']
    with pytest.raises(Exception): E.guard(S.one('SELECT * FROM proposals WHERE id=?',prop(strat='straddle')),'paper')
    i=json.dumps(dict(kind='EQ',key='NSE_EQ:1',tick=.05,lot=1,name='x'));assert E.rr(json.loads(i),'keltner',100,95,1000)>=2>E.rr(json.loads(i),'keltner',100,95,10)

def test_fully_automatic_paper():
    S.x("DELETE FROM kv WHERE k='auto_paper'");prop();tick();assert tr()['status']=='open' and not F.placed;F.px=94;tick();assert tr()['status']=='closed'
def test_live_never_auto():
    S.x("DELETE FROM kv WHERE k='auto_paper'");live();prop();tick();assert not F.placed and not S.q('SELECT * FROM trades')

import learn
def closed(k,r,i,reg='bull',peak=100):
    inst=json.dumps(dict(kind='EQ',name='X'));S.x("INSERT INTO trades(symbol,strategy,mode,status,qty,bought,buy_value,sold,sell_value,stop,init_stop,costs,pnl,opened,closed,exit_reason,inst,peak,ctx) VALUES('X',?,'paper','closed',100,100,10000,100,?,95,95,0,?,?,?,'Stop-loss',?,?,?)",k,10000+500*r,500*r,time.time()-9e5,time.time()+i,inst,peak,json.dumps(dict(reg=reg,vix='कम',nifty=100)))
BAD=[-1,-.9,-1,.5,-1,-.8,-1,-.2]
def test_self_correction():
    for i,r in enumerate(BAD):closed('bos',r,i)
    for i in range(9):closed('hammer',1 if i%2 else -.4,i)
    F=learn.review(E);assert F['bos']['f']<1 and 'hammer' not in F and E.factor('bos')<1 and len(S.get('lessons'))==17
    F['bos'].update(f=0,until='2030-01-01');S.set('factors',F);pytest.raises(Refuse,E.decide,prop(strat='bos'),True)
    F['bos']['until']='2026-12-01';S.set('factors',F);assert learn.review(E)['bos']['f']==.5
def test_bad_condition_blocked():
    for i,r in enumerate(BAD):closed('volume_dry',r,i,'bull')
    for i in range(12):closed('volume_dry',1.5,i,'strong_bull')
    learn.review(E);assert not learn.allowed(S,'volume_dry','bull') and learn.allowed(S,'volume_dry','strong_bull') and S.get('conditions')['बढ़त']['r']<0<S.get('conditions')['तेज़ बढ़त']['r']
    S.set('market',dict(regime='bull'));pytest.raises(Refuse,E.decide,prop(strat='volume_dry'),True)
def test_reasons():
    S.set('market',dict(regime='bull',nifty=95));closed('bos',-1,0);closed('bos',-1,1,peak=106);closed('bos',2,2,peak=112);learn.review(E)
    assert [v['tag'] for v in S.get('lessons').values()]==['पूरा बाज़ार गिरा','मुनाफ़ा लौटा','बड़ी चाल पकड़ी']
def test_factor_never_raises_risk(): S.set('factors',dict(bos=dict(f=3)));assert E.factor('bos')==1
def test_half_factor_halves_size():
    S.set('factors',dict(pullback_ema20=dict(f=.5)));E.decide(prop(),True);tick();assert tr()['qty']*5<=5000 and json.loads(tr()['ctx']) is not None
def test_error_detection(monkeypatch):
    monkeypatch.setattr(E,'scan',lambda:None);pid=prop();learn.detect(E);assert S.get('safe');pytest.raises(Refuse,E.decide,pid,True)
    S.set('scan_day',mk.last_done(T0).isoformat());learn.detect(E);assert not S.get('safe'),S.get('checks');E.decide(pid,True);tick()
    S.x('UPDATE trades SET stop=1');learn.detect(E);assert tr()['stop']==tr()['init_stop']
    closed('bos',1,0);S.x("UPDATE trades SET pnl=99999 WHERE status='closed'");learn.detect(E);assert S.get('safe');F.px=90;tick();assert not E.open_trades()

import quant as Q
def test_greeks_against_numeric_derivatives():
    S,K,T,v,h=25500,25300,12/365,.14,1e-3
    for k in('ce','pe'):
        g=Q.greeks(S,K,T,v,k);p=lambda S=S,T=T,v=v,r=Q.R:Q.price(S,K,T,v,k,r);D=lambda f,x,e:(f(x+e)-f(x-e))/(2*e);d=lambda S=S,T=T,v=v:Q.greeks(S,K,T,v,k)['delta']
        for name,num in dict(delta=D(lambda x:p(S=x),S,1),gamma=D(lambda x:d(S=x),S,1),theta=-D(lambda x:p(T=x),T,1e-6)/365,vega=D(lambda x:p(v=x),v,1e-5)/100,rho=D(lambda x:p(r=x),Q.R,1e-5)/100,vanna=D(lambda x:d(v=x),v,1e-5)/100,vomma=D(lambda x:Q.greeks(S,K,T,x,k)['vega'],v,1e-5)/100,charm=-D(lambda x:d(T=x),T,1e-6)/365).items():
            assert g[name]==pytest.approx(num,rel=1e-3),(k,name)
        assert Q.iv(p(),S,K,T,k)==pytest.approx(v,abs=1e-6)
    import math;assert Q.price(S,K,T,v,'ce')-Q.price(S,K,T,v,'pe')==pytest.approx(S-K*math.exp(-Q.R*T))
def test_spread_probability():
    S,T,v=25500,12/365,.14;p=Q.price(S,25500,T,v,'pe');g=Q.spread([(1,25500,'pe',p)],S,T,p,65);import math
    be=25500-p;sd=v*math.sqrt(T);exact=Q.N((math.log(be/S)-(Q.R-v*v/2)*T)/sd);assert abs(g['pop']-100*exact)<=1 and abs(g['be'][0]-be)<30 and g['delta']<0<g['gamma'] and g['theta']<0
    assert Q.spread([(1,25500,'pe',9e5)],S,T,9e5,65) is None
def test_stats(): s=Q.stats([100,-50,200,-100,-100]+[10]*6,1e4);assert s['dd']==200 and s['mc95']>=0 and s['rr']==pytest.approx((360/8)/(250/3),abs=.01)

import radar
def bars5(px,day=dt.date(2026,12,22),start=(9,15)):
    t=dt.datetime.combine(day,dt.time(*start),mk.IST);o=[];p=px[0]
    for c in px:o.append((t,p,max(p,c)+3,min(p,c)-3,c));p=c;t+=dt.timedelta(minutes=5)
    return o
DAYS=[(dt.date(2026,12,1)+dt.timedelta(i),25000,25100+10*(i%3),24900-10*(i%4),25000) for i in range(20)]
def test_radar_trend_and_levels():
    up=radar.read(bars5([25000+4*i+(8 if i%7<3 else -8) for i in range(70)]),DAYS,T0);dn=radar.read(bars5([25000-4*i+(8 if i%7<3 else -8) for i in range(70)]),DAYS,T0)
    assert up['trend']['k']==1 and dn['trend']['k']==-1
    for r in(up,dn):
        assert [x['p'] for x in r['S']]==sorted((x['p'] for x in r['S']),reverse=True) and [x['p'] for x in r['R']]==sorted(x['p'] for x in r['R']) and r['S'][0]['p']<r['spot']<r['R'][0]['p'] and len(r['S'])==len(r['R'])==3
def test_big_candle_and_speed():
    b=bars5([25000+(6 if i%2 else -6) for i in range(69)]+[25090]);r=radar.read(b,DAYS,T0);assert 'बहुत बड़ी हरी' in r['candle']['name'] and r['candle']['dir']==1
    q=radar.speed(bars5([25000+(12 if i%2 else -12) for i in range(80)]+[25012]*8));assert q['x']<.6 and 'रुका' in q['name']
def test_gamma_blast_only_near_expiry():
    b=bars5([25000+(9 if i%2 else -9) for i in range(48)]+[25000+(2 if i%2 else -2) for i in range(12)]+[25030,25070]);n=b[-1][0]+dt.timedelta(minutes=5);assert n.hour>=13
    s=radar.speed(b);g=radar.gamma_blast(b,s,0,n);assert g['on'] and g['dir']==1 and not radar.gamma_blast(b,s,3,n)['on']
def test_oi_walls():
    oc={k:dict(ce=dict(oi=900 if k==25300 else 100,previous_oi=50),pe=dict(oi=800 if k==24800 else 100,previous_oi=900)) for k in range(24500,25600,50)};w=radar.oi_walls(oc,25010);assert w['seller']==25300 and w['buyer']==24800 and w['seller_add'] and not w['buyer_add']

def bars_(v,t0): return [(t0+dt.timedelta(hours=i),x,x+1,x-1,x) for i,x in enumerate(v)]
def test_swing_moves_only_with_trade():
    import trailing as tl;t0=T0-dt.timedelta(days=30);up=bars_([100,98,96,98,101,104,101,103,106,109],t0)
    assert tl.swing(up,2,True,t0)==100 and tl.swing(up[:7],2,True,t0)==95 and tl.swing(up,2,True,t0+dt.timedelta(hours=9)) is None
    dn=bars_([100,102,104,102,99,96,99,97,94,91],t0);assert tl.swing(dn,2,False,t0)==100 and tl.broken(100,False,101) and not tl.broken(100,False,99) and tl.broken(100,True,99)
def test_live_trailing_same_day():
    E.decide(prop(),True);tick();s0=tr()['stop'];F.px=112;tick();t=tr();assert t['status']=='open' and s0<E.avg(t)<t['stop']==111.2   # paper: 0.35 ATR (0.8 here) under the best price
    E.zone={t['id']:dict(level=108.0,up=True,spot=112,at=time.time())};tick();assert tr()['stop']>=107.44
    F.px=110;tick();assert tr()['stop']>=107.44;F.px=107;tick();assert tr()['status']=='closed' and tr()['pnl']>0 and tr()['exit_reason'] in('Trailing stop','मुनाफ़ा ऊपर से घटा: trailing stop');E.zone={}
def opt_(strat,ml=100,leg='x'):
    inst=dict(kind='OPT',key='NSE_FNO:5',legs=[dict(g=1,key='NSE_FNO:5',label=leg)],tick=.05,lot=65,expiry='2026-12-31',name='P',ml=ml,mp=3*ml,und='NIFTY')
    return S.x("INSERT INTO proposals(symbol,strategy,signal_date,ref,atr,stop,qty,risk,reason,status,created,expires,inst) VALUES('NIFTY',?,'x',100,0,50,130,7000,'','new',?,?,?)",strat,time.time(),time.time()+999,json.dumps(inst)).lastrowid
def test_option_stop_follows_premium_and_zone():
    E.decide(opt_('vix_low_put'),True);tick();F.opt=140;tick();t=tr();assert E.avg(t)<t['stop']<140
    E.zone={t['id']:dict(level=25100.0,up=False,spot=25200,at=time.time())};tick();assert tr()['status']=='closed' and tr()['exit_reason']=='Supply zone टूटा';E.zone={}
def test_auto_live_needs_consent():
    c=TestClient(A.app);tok='z'*40;S.x('INSERT INTO sessions VALUES(?,?)',A.sha(tok),time.time()+99);c.cookies.set('mm',tok);h={'X-MM':'1'}
    assert c.post('/api/set',json=dict(k='auto_live',v=True,confirm='AUTO'),headers=h).status_code==409
    live();prop();tick();assert not F.placed;assert c.post('/api/set',json=dict(k='auto_live',v=True,confirm='AUTO'),headers=h).status_code==409
    S.set('auto_live',True);tick();assert len(F.placed)==1;S.set('auto_live',False)

def test_calendar_greeks():
    S,v=25000,.14;T=[5/365,33/365];p=[Q.price(S,24600,t,v,'pe') for t in T];g=Q.spread([(-1,24600,'pe',p[0]),(1,24600,'pe',p[1])],S,T,p[1]-p[0],65)
    assert g['theta']>0 and g['vega']>0 and 0<g['pop']<100 and len(g['be'])==2
def test_every_option_has_map():
    assert set(st_.MAP)==set(st_.OPTIONS) and all(st_.rr_ok(k) for k,v in st_.MAP.items() if v['phases'])

def test_index_zone_both_ways():
    import trailing as tl;t0=dt.datetime(2026,12,1,9,15,tzinfo=mk.IST);b=[];w=[0,-30,-60,-30,0,30]
    for d in range(14): b+=[(t0+dt.timedelta(days=d,hours=i),p,p+10,p-10,p) for i,p in enumerate([1000+d*40+w[i] for i in range(6)])]
    op=b[35][0];a=tl.day_atr(b);l1=tl.index_level(b[:36],2,True,op,b[35][4]);l2=tl.index_level(b,2,True,op,b[-1][4]);assert l1<b[35][4]-.6*a+.1 and l1<l2<b[-1][4]
    m=[(t,3000-o,3000-l,3000-h,3000-c) for t,o,h,l,c in b];h1=tl.index_level(m[:36],2,False,op,m[35][4]);h2=tl.index_level(m,2,False,op,m[-1][4]);assert h1>h2>m[-1][4]
def test_first_stop_under_recent_demand():
    import trailing as tl
    low=[100+i for i in range(20)]+[110]+[112+i for i in range(12)]+[117]+[120,121,122,123]
    assert tl.first_stop(low,124,2)==109.5 and tl.first_stop(low+[124],126,2)==116.5 and tl.first_stop(low,140,2) is None
    assert next(tl.day_low(low))==110 and next(tl.day_low(low+[124]))==117
def test_zones_reads_live_bars(monkeypatch):
    t0=T0-dt.timedelta(days=20);b=[(t0+dt.timedelta(hours=i*4),x,x+5,x-5,x) for i,x in enumerate([25000-i*8 for i in range(130)])]
    monkeypatch.setattr(mk,'hourly',lambda y:(b,23950.0));E.decide(opt_('vix_low_put'),True);tick();S.x("UPDATE trades SET opened=?",(T0-dt.timedelta(days=5)).timestamp());E.zones();z=E.zone[tr()['id']];assert z['up'] is False and z['level']>z['spot'];E.zone={}

def test_short_swing_keeps_seven_days_and_long_ones_run_again():
    assert not st_.STOCKS_ON and set(st_.ACTIVE)==set(st_.OPTIONS) and st_.group('iron_fly')=='POS' and st_.group('vix_low_put')=='SWING' and st_.group('noise_break')=='INTRA'
    E.decide(opt_('vix_low_put'),True);tick();S.x("UPDATE trades SET opened=?",(T0-dt.timedelta(days=7)).timestamp());clock[0]=T0.replace(hour=15,minute=6);t=tr();i=json.loads(t['inst'])
    assert E.exit_reason(t,i,100,clock[0])=='7 दिन की सीमा' and E.exit_reason(dict(t,opened=T0.timestamp()),i,100,clock[0]) is None
def test_intraday_closes_same_day_and_model_is_paper_only():
    k=opt_('noise_break');i=json.loads(S.one('SELECT inst FROM proposals WHERE id=?',k)['inst']);i.update(intra=True,until=360,zone=12,up=True,legs=[dict(g=1,key='MODEL:NIFTY|25000|ce|2026-12-29|13.0',label='x')]);S.x('UPDATE proposals SET inst=? WHERE id=?',json.dumps(i),k)
    with pytest.raises(Refuse,match='अनुमानित'): E.guard(S.one('SELECT * FROM proposals WHERE id=?',k),'manual')
    t=dict(id=1,strategy='noise_break',bought=65,sold=0,buy_value=6500,sell_value=0,stop=50,init_stop=50,peak=100,take=None,opened=T0.timestamp(),bars=0)
    assert E.exit_reason(t,i,100,T0.replace(hour=15,minute=15))=='दिन का समय पूरा' and E.exit_reason(t,i,100,T0.replace(hour=15,minute=10)) is None
def test_expiry_calendar_and_market_time():
    assert mk.expiry('NIFTY',0,['2026-12-22','2026-12-29'])>=dt.date(2026,12,21);n=dt.datetime(2026,12,22,9,15,tzinfo=mk.IST)
    assert abs(mk.trading_years(dt.date(2026,12,22),n)*252-1)<1e-9 and abs(mk.trading_years(dt.date(2026,12,28),n)*252-4)<1e-9   # 25 Dec is a holiday
def test_option_sale_tax():
    from engine import cost
    i=dict(kind='OPT',legs=[dict(g=1)]);assert abs(cost(i,'SELL',[100.0],100)-(23.6+10000*(.00045+.0015)))<1e-6

def test_long_option_has_no_seven_day_exit():
    E.decide(opt_('vix_low_put'),True);tick();t=tr();i=json.loads(t['inst']);clock[0]=T0.replace(hour=15,minute=6)
    t=dict(t,strategy='month_put_spread',opened=(T0-dt.timedelta(days=9)).timestamp());i=dict(i,expiry=(T0+dt.timedelta(days=20)).date().isoformat())
    assert E.exit_reason(t,i,max(t['stop']+1,100),clock[0]) != '7 दिन की सीमा'
def test_min_rr_setting_lower_limit_only():
    old=st_.MIN_RR
    try:
        st_.MIN_RR=1.5;assert st_.rr_ok('straddle')   # 1.91
        st_.MIN_RR=2.0;assert not st_.rr_ok('straddle') and st_.rr_ok('wide_strangle')   # 6.68: no upper limit
    finally: st_.MIN_RR=old

def big(q=19900,px=100,stop=98): S.x("INSERT INTO trades(proposal_id,symbol,strategy,mode,status,qty,bought,buy_value,atr,stop,init_stop,inst,last,opened) VALUES(0,'BIG','pullback_ema20','paper','open',?,?,?,2,?,?,?,?,?)",q,q,q*100,stop,stop,json.dumps(dict(kind='EQ',key='NSE_EQ:1',tick=.05,lot=1,name='BIG')),px,time.time())
def test_total_cap_cuts_quantity():
    big(18500); r=E.room('paper'); assert E.total('paper')==1850000 and r==150000 and E.room('manual')==2e6
    E.decide(prop(qty=1900),True); tick(); t=tr(); assert t['symbol']=='TITAN' and t['bought']==int((2e6-18500*99.9)/100.1) and E.total('paper')<=2e6*1.001
def test_total_cap_refuses_then_frees():
    big(20000); i=prop(qty=1000)
    with pytest.raises(Refuse,match='100%'): E.decide(i,True)
    assert not S.q("SELECT * FROM trades WHERE symbol='TITAN'")
    S.x("UPDATE trades SET status='closed',pnl=0 WHERE symbol='BIG'"); E.decide(i,True); tick(); assert tr()['bought']==1000
def test_total_cap_never_blocks_exit():
    big(30000,100,99.95); assert E.room('paper')==0; tick(); t=tr(); assert t['symbol']=='BIG' and t['status']=='closed' and E.room('paper')==2e6
def test_option_counts_max_loss():
    o=dict(kind='OPT',ml=50.,lot=65,legs=[]); assert E.held(dict(inst=json.dumps(o),bought=130,sold=0,qty=130,last=9,buy_value=1,init_stop=1,atr=1))==6500

def test_demand_zone_is_recent():
    import trailing as tl;t0=T0-dt.timedelta(days=10);v=[110,108,106,104,102,100,102,104,106,108,110,112,114,112,110,109,111,113,115,117,119,121]
    b=bars_(v,t0);f=lambda n,op,last:tl.demand(b[:n],t0+dt.timedelta(hours=op),112,last)
    assert f(12,11,112)==99      # the zone before entry
    assert f(20,11,117)==99      # newer low not confirmed yet
    assert f(21,11,119)==108     # confirmed five candles later: stop follows
    assert f(21,18,119)==108     # formed before entry, confirmed after it: used too
    assert f(21,11,107)==99      # price already below it: not used
def test_profit_lock_share():
    E.decide(prop(),True);tick();t=tr();a=E.avg(t);r=a-t['init_stop'];F.px=a+.03*r;tick();assert tr()['stop']==E.cut_at(tr(),json.loads(t['inst']))<a
    F.px=a+.8*r;tick();s=tr()['stop'];assert s>a and E.kept(tr(),json.loads(t['inst']))>0;F.px=s+.2;tick();assert tr()['status']=='open' and tr()['stop']==s   # never goes back
    F.px=s-.05;tick();assert tr()['status']=='closed' and tr()['pnl']>-300 and tr()['exit_reason'] in('Trailing stop','मुनाफ़ा ऊपर से घटा: trailing stop')
def test_profit_lock_option():
    E.decide(opt_('month_put_spread'),True);tick();t=tr();a,r=E.avg(t),E.avg(t)-t['init_stop'];F.opt=a+1.4*r;tick();s=tr()['stop'];assert s>=a+.5*(tr()['peak']-a)-.06
    F.opt=s-1;tick();assert tr()['status']=='closed' and tr()['pnl']>0
def test_lock_never_sells_at_once():
    import trailing as tl;assert tl.lock_stop(90,100,90,120,105,.3,.5)==90 and tl.lock_stop(90,100,90,120,112,.3,.5)==110 and tl.lock_stop(115,100,90,120,118,.3,.5)==115

def test_loss_is_cut_at_once():
    E.decide(prop(),True);tick();t=tr();a=E.avg(t);tick();assert tr()['status']=='open' and 0<a-tr()['stop']<.45   # paper: only the bid-ask gap and 0.05 ATR
    F.px=a-.35;tick();t=tr();assert t['status']=='closed' and t['exit_reason']=='नुकसान शुरू होते ही काटा'
def test_profit_turning_to_loss_is_cut():
    E.decide(prop(),True);tick();a=E.avg(tr());F.px=a+1.3;tick();s=tr()['stop'];assert s>a;F.px=s-.05;tick();t=tr();assert t['status']=='closed' and t['pnl']>-300 and t['exit_reason'] in('Trailing stop','मुनाफ़ा ऊपर से घटा: trailing stop')   # near zero: only the gap between two quotes is lost
def test_structure_break_exits():
    import trailing as tl;t0=T0-dt.timedelta(days=10);b=bars_([100,101,103,105,104,102,104,106,108,107,109],t0);assert tl.structure(b,t0,109)==101 and tl.structure(b[:7],t0,104) is None and tl.structure(b,t0,100.5) is None
    E.decide(prop(),True);tick();F.px=102;tick();i=tr()['id'];E.zone={i:dict(level=None,up=True,spot=102,at=time.time(),choch=101.7)};tick();assert abs(tr()['stop']-101.7)<.06
    F.px=101.6;tick();t=tr();assert t['status']=='closed' and t['pnl']>0 and t['exit_reason']=='Trend टूटा (CHoCH)';E.zone={}
def test_option_loss_cut():
    E.decide(opt_('vix_low_put'),True);tick();t=tr();a,r=E.avg(t),E.avg(t)-t['init_stop'];F.opt=a-.15*r;tick();assert tr()['exit_reason']=='नुकसान शुरू होते ही काटा'

# ---------- the stop-loss order kept at the exchange ----------
def held():
    live();E.decide(prop(),True);tick();tick();t=tr();assert t['status']=='open' and len(F.guards)==1;return t
def again(t):   # let the minute between two looks at the guard pass
    k=f"guard{t['id']}";S.set(k,dict(S.get(k),at=0));tick()
def test_guard_waits_under_the_app_stop():
    t=held();g=list(F.guards.values())[0];assert g['transactionType']=='SELL' and g['quantity']==t['bought'] and g['price']<g['triggerPrice']<t['stop'];again(t);assert len(F.guards)==1 and tr()['status']=='open'
def test_guard_is_cancelled_before_the_app_sells():
    t=held();F.px=t['stop']-.05
    for _ in range(3):S.x('UPDATE trades SET next_try=0');tick()
    t=tr();assert t['status']=='closed' and [g['orderStatus'] for g in F.guards.values()]==['CANCELLED'] and t['sold']==t['bought']==sum(o['quantity'] for o in F.placed if o['transactionType']=='SELL')
def test_guard_sale_is_booked_once():
    t=held();F.px=list(F.guards.values())[0]['triggerPrice']-.1   # a crash: the exchange sold first
    for _ in range(3):S.x('UPDATE trades SET next_try=0');tick()
    t=tr();assert t['status']=='closed' and t['sold']==t['bought'] and not [o for o in F.placed if o['transactionType']=='SELL']
def test_guard_sold_while_app_was_away():
    t=held();g=list(F.guards.values())[0];g.update(orderStatus='TRADED',filledQty=g['quantity'],averageTradedPrice=g['triggerPrice']);again(t)
    t=tr();assert t['status']=='closed' and 'सुरक्षा stop' in t['exit_reason'] and len(F.placed)==1
def test_guard_follows_a_climbing_stop():
    t=held();F.px=130;S.update('trades',t['id'],stop=120.,peak=130.);again(t);tick();S.set(f"guard{t['id']}",dict(S.get(f"guard{t['id']}"),at=0));tick()
    a=[g for g in F.guards.values() if g['orderStatus']=='PENDING'];assert len(a)==1 and a[0]['triggerPrice']>110 and len(F.guards)==2
def test_guard_refusal_keeps_the_app_stop():
    live();F.greject='x';E.decide(prop(),True);tick();tick();t=tr();assert t['status']=='open' and any('सुरक्षा stop नहीं लगा' in a['text'] for a in S.q('SELECT * FROM audit'))
    F.px=t['stop']-.05
    for _ in range(3):S.x('UPDATE trades SET next_try=0');tick()
    assert tr()['status']=='closed'
def test_guard_new_day():
    t=held();g=list(F.guards.values())[0];g['orderStatus']='EXPIRED';clock[0]=T0+dt.timedelta(days=1);again(t);tick();assert len(F.guards)==2 and tr()['status']=='open'
def test_no_guard_in_paper(): S.set('auto_paper',True);prop();tick();tick();assert tr()['mode']=='paper' and not F.guards
def test_live_feed_price_can_open_a_live_trade(monkeypatch):
    live();monkeypatch.setattr(E.feed,'quote',lambda k,fresh=20:dict(ltp=100.,bid=None,ask=None,at=time.time(),src='Dhan live'));E.decide(prop(),True);tick();assert tr()['status']=='open' and tr()['mode']=='live'
def test_watchdog():
    b=E.beat;E.beat=time.time();assert not E.stuck();assert E.stuck(time.time()+901);clock[0]=T0.replace(hour=18);assert not E.stuck(time.time()+901);E.beat=b
def test_orders_go_through_fixed_ip_only():
    from dhan import Dhan
    seen=[];d=Dhan('1',TOK,'http://x',proxy='http://9.9.9.9:1')
    class R: status_code=200;text='{"orderId":"1"}';json=lambda s:dict(orderId='1')
    d.s.request=lambda m,u,**k:(seen.append((u,k['proxies'])),R())[1];d.place('BUY','NSE_EQ:1',1,1.,'c');d.profile();assert seen[0][1] and not seen[1][1]
