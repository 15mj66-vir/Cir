import requests,pickle,concurrent.futures as cf,json
L=[r for r in pickle.load(open('/home/claude/w/now.pkl','rb'))['L'] if r['ex']=='NSE']
T="annualTotalRevenue,annualNetIncome,annualStockholdersEquity,annualTotalDebt,annualOperatingCashFlow,quarterlyTotalRevenue,quarterlyNetIncome,annualBasicAverageShares,quarterlyBasicAverageShares,trailingMarketCap,trailingPeRatio"
def g(r):
    for _ in range(3):
        try:
            j=requests.get(f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{requests.utils.quote(r['s'])}.NS",params=dict(type=T,period1=1500000000,period2=1800000000),headers={"User-Agent":"Mozilla/5.0"},timeout=15).json();o={}
            for x in j['timeseries']['result']:
                k=x['meta']['type'][0];o[k]=[(q['asOfDate'],q['reportedValue']['raw']) for q in x.get(k,[]) if q]
            return o
        except Exception as e:er=e
    return {}
with cf.ThreadPoolExecutor(6) as ex:
    for r,o in zip(L,ex.map(g,L)):r['F']=o
def m(r):
    o=r['F'];v=lambda k:[x[1] for x in o.get(k,[])];R,N,E_,D_,O_,QR,QN=(v(k) for k in("annualTotalRevenue","annualNetIncome","annualStockholdersEquity","annualTotalDebt","annualOperatingCashFlow","quarterlyTotalRevenue","quarterlyNetIncome"));z={}
    cg=lambda a:(a[-1]/a[-4])**(1/3)-1 if len(a)>=4 and a[-4]>0 and a[-1]>0 else None
    z['rev3']=cg(R);z['np3']=cg(N);z['roe']=N[-1]/E_[-1] if N and E_ and E_[-1]>0 else None;z['de']=D_[-1]/E_[-1] if D_ and E_ else 0 if E_ else None;z['ocf']=O_[-1]/N[-1] if O_ and N and N[-1]>0 else None
    q=o.get("quarterlyNetIncome",[]);z['qn']=q[-1][1]/q[-5][1]-1 if len(q)>=5 and q[-5][1]>0 else None;z['qd']=q[-1][0] if q else None;p=v("trailingPeRatio");z['pe']=p[-1] if p else None;c=v("trailingMarketCap");z['mc']=c[-1]/1e7 if c else None;z['fy']=(o.get("annualNetIncome") or [[None]])[-1][0];z['loss']=sum(x<0 for x in N[-4:]);return z
f=lambda x:'—' if x is None else f'{100*x:.0f}%'
for r in L:
    r['m']=m(r);z=r['m'];0 and print(f"{r['s']:11s} st {r['st']:.2f} rev3 {f(z['rev3'])} np3 {f(z['np3'])} roe {f(z['roe'])} D/E {z['de'] if z['de'] is None else round(z['de'],2)} ocf {f(z['ocf'])} qNP {f(z['qn'])} {z['qd']} pe {z['pe'] and round(z['pe'])} mc {z['mc'] and round(z['mc'])} fy {z['fy']}")
pickle.dump(L,open('/home/claude/w/fund.pkl','wb'))

q=[]
for r in L:
    z=r['m'];o=r['F'];sh=(o.get('quarterlyBasicAverageShares') or o.get('annualBasicAverageShares') or [[0,0]])[-1][1];tt=sum(x[1] for x in o.get('quarterlyNetIncome',[])[-4:]) if len(o.get('quarterlyNetIncome',[]))>=4 else None
    z['mc']=sh*r['c']/1e7;z['pe']=z['mc']*1e7/tt if tt and tt>0 else None;fin=r['s'] in('ICICIBANK','KOTAKBANK','FEDERALBNK','UNIONBANK','ANANDRATHI','MOTILALOFS','POONAWALLA')
    r['ok']=bool(z['np3'] and z['np3']>=.15 and z['roe'] and z['roe']>=.15 and (fin or z['de']<=1 and z['ocf'] and z['ocf']>=.5) and z['qn'] and z['qn']>0 and not z['loss'])
    if r['ok']:q.append(r);print(r['s'],r['n'],round(r['st'],2),f(z['np3']),f(z['roe']),round(z['de'],2),f(z['qn']),z['qd'],'PE',z['pe'] and round(z['pe']),'mc',round(z['mc']),'cr; 12m',f(r['g252']),'c',round(r['c'],1))
print(len(L),len(q));pickle.dump(L,open('/home/claude/w/fund.pkl','wb'))