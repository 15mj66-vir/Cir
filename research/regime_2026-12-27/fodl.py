import requests,os,sys,time,concurrent.futures as cf,io,zipfile,pickle,numpy as np
sys.path[:0]=['/home/claude/cir'];import train as TR
def one(d):
    p=f'fo/{d}.zip'
    if os.path.exists(p):return 1
    for k in range(4):
        try:
            r=requests.get(f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{d.replace('-','')}_F_0000.csv.zip",headers={'User-Agent':'Mozilla/5.0'},timeout=40)
            if r.status_code==200 and len(r.content)>5000:open(p,'wb').write(r.content);return 1
        except Exception:pass
        time.sleep(1.5*(k+1))
    return 0
with cf.ThreadPoolExecutor(10) as ex:R=list(ex.map(one,TR.DAYS))
print(len(R),sum(R))
