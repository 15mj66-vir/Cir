import requests,datetime as D,os,sys,threading,queue,time
W='/home/claude/w/'
M='JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()
def urls(d):
    m=M[d.month-1];y=d.year;s=f'{d.day:02d}{m}{y}'
    new=d>=D.date(2024,7,8);b='https://nsearchives.nseindia.com/content/'
    q=f'{d:%Y%m%d}'
    return {'cm':b+(f'cm/BhavCopy_NSE_CM_0_0_0_{q}_F_0000.csv.zip' if new else f'historical/EQUITIES/{y}/{m}/cm{s}bhav.csv.zip'),
            'fo':b+(f'fo/BhavCopy_NSE_FO_0_0_0_{q}_F_0000.csv.zip' if new else f'historical/DERIVATIVES/{y}/{m}/fo{s}bhav.csv.zip'),
            'ix':b+f'indices/ind_close_all_{d:%d%m%Y}.csv'}
Q=queue.Queue();d=D.date(2026,12,24)
while d>=D.date(2015,6,1):
    if d.weekday()<5 or True:
        for k,u in urls(d).items(): Q.put((k,d,u))
    d-=D.timedelta(1)
bad=open(W+'bad.txt','a')
def run():
    s=requests.Session();s.headers['User-Agent']='Mozilla/5.0'
    while 1:
        try:k,d,u=Q.get_nowait()
        except queue.Empty:return
        f=f'{W}{k}/{d:%Y%m%d}'
        if os.path.exists(f):continue
        for t in range(4):
            try:
                r=s.get(u,timeout=40)
                if r.status_code==200 and len(r.content)>500 and not r.content[:20].lstrip().startswith(b'<'):
                    open(f+'.t','wb').write(r.content);os.rename(f+'.t',f);break
                if r.status_code==404:
                    if d.weekday()<5:bad.write(f'{k} {d}\n');bad.flush()
                    break
            except Exception:pass
            time.sleep(1.5*(t+1))
        else:bad.write(f'FAIL {k} {d}\n');bad.flush()
T=[threading.Thread(target=run) for _ in range(12)]
[t.start() for t in T];[t.join() for t in T];print('done')
