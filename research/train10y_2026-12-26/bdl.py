import requests,os,concurrent.futures as cf
D=sorted(os.listdir('cm'))[-520:];h={"User-Agent":"Mozilla/5.0","Referer":"https://www.bseindia.com/"}
D=[d[:8] for d in D]
def g(d):
    p=f'bse/{d}.csv'
    if os.path.exists(p):return 1
    for _ in range(3):
        try:
            r=requests.get(f"https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{d}_F_0000.CSV",headers=h,timeout=25)
            if r.ok and len(r.content)>1e5:open(p,'wb').write(r.content);return 1
        except Exception:pass
    return 0
with cf.ThreadPoolExecutor(8) as ex:R=list(ex.map(g,D))
print(D[0],len(R),sum(R),[d for d,x in zip(D,R) if not x][:20])
