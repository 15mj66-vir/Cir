import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/claude/cir')
R=pd.read_pickle('/home/claude/w10/exall.pkl');R=R[R.s.isin(['NIFTY','BANKNIFTY'])]
for lim in(0,1000):
    T=[]
    for (s,d),g in R[R.v>lim].groupby(['s','d']):
        p=g.pivot_table(index='K',columns='t',values=['o','c','v'],aggfunc='first').dropna()
        if len(p)<5:continue
        k=(p['c']['CE']*0+abs(p['o']['CE']-p['o']['PE'])/(p['o']['CE']+p['o']['PE'])).idxmin();q=p.loc[k];T.append((s,d,k,q['o']['CE'],q['o']['PE'],q['c']['CE'],q['c']['PE'],(q['c']['CE']+q['c']['PE'])/(q['o']['CE']+q['o']['PE'])))
    T=pd.DataFrame(T,columns='s d K oc op cc cp m'.split());T['y']=T.d.str[:4];print(lim,T.groupby('s').m.agg(['mean','median','size','max']).round(2).to_string());print(T.sort_values('m').tail(5).to_string());print(T.pivot_table(index='y',columns='s',values='m').round(2).to_string())
