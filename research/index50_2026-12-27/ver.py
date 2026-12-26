import zipfile,csv,io,numpy as np,glob,datetime as dt
z=np.load('NIFTY.npz');day=list(z['day']);C=z['C'];K0=z['K0'];S=z['S'];E=[];n=0
for d in day[-600::25]:
    f=f'/home/claude/mom/fo/{d}.zip'
    try: q=zipfile.ZipFile(f)
    except Exception: continue
    R=[r for r in csv.DictReader(io.TextIOWrapper(q.open(q.namelist()[0]))) if r['TckrSymb']=='NIFTY' and r['OptnTp'] in('CE','PE')];e=min(r['XpryDt'] for r in R);a=day.index(d);n+=1
    for r in R:
        if r['XpryDt']!=e: continue
        j=int(round((float(r['StrkPric'])-K0[a])/50))
        if 0<=j<64 and abs(float(r['StrkPric'])-S[a,-1])<150:
            c=C[a,0 if r['OptnTp']=='CE' else 1,j];c=c[np.isfinite(c)]
            if len(c) and float(r['LastPric'])>5: E.append(c[-1]/float(r['LastPric'])-1)
print(n,'days',len(E),'prices; median gap to the official file',np.median(np.abs(E)),'90%',np.quantile(np.abs(E),.9))
