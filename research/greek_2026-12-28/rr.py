# Few wins, large ones: average win at least twice the average loss and money left over. Chosen before 2025, judged after.
import numpy as np,pickle,itertools
from win import pick,SET,FORM,EXN,I
if __name__=='__main__':
    W=pickle.load(open('win.pkl','rb'));row=[];Lt={ix:np.array(W[ix][0])[W[ix][1][:,1].astype(int)]>='2025' for ix in W};pr=lambda y:y[y>0].mean()/-y[y<0].mean() if (y>0).any() and (y<0).any() else 0
    for sn,L in SET.items():
        for ip,(sl,sh),dy,ef,ds in itertools.product((0,.5,1.),((0,99),(0,1.),(1.,99)),(-99,.3),(0,.5),(0,2.)):
            ms={ix:np.isin(G[:,0],L)&(X[:,I['inPD']]>ip)&(X[:,I['strad']]>=sl)&(X[:,I['strad']]<sh)&(X[:,I['day']]>dy)&(X[:,I['eff']]>=ef)&(X[:,I['dist']]>=ds) for ix,(day,G,X,V,Z,ML) in W.items()}
            for f in range(len(FORM)):
                for e in(1,2,3,5):
                    A=[];B=[]
                    for ix,(day,G,X,V,Z,ML) in W.items():
                        m=ms[ix]&np.isfinite(V[:,f,e]);k=pick(G[:,1],G[:,2],Z[:,f,e],m,2);l=Lt[ix];A.append(V[k&~l,f,e]);B.append(V[k&l,f,e])
                    a,b=np.concatenate(A),np.concatenate(B)
                    if len(a)<60 or len(b)<30 or min(map(len,A+B))<10:continue
                    row.append((a.mean()/a.std()*len(a)**.5,sn,ip,sl,sh,dy,ef,ds,FORM[f],EXN[e],len(a),a.mean(),(a>0).mean(),pr(a),len(b),b.mean(),(b>0).mean(),pr(b),b.mean()/b.std()*len(b)**.5,min(x.mean() for x in A),min(x.mean() for x in B)))
    H=[r for r in row if r[13]>=2 and r[11]>0 and r[19]>0];H.sort(key=lambda r:-r[0]);print('rules',len(row),'1:2 and earning in both before 2025',len(H),'earned after',sum(r[15]>0 for r in H),'and 1:2 and both indices',sum(r[15]>0 and r[17]>=2 and r[20]>0 for r in H))
    for n in(20,100,300):print('best',n,'earned after',np.mean([r[15]>0 for r in H[:n]]).round(2))
    for sn in SET:
        z=[r for r in H if r[1]==sn];print('==',sn,len(z),'earned after',np.mean([r[15]>0 for r in z]).round(2) if z else '')
        for r in z[:4]:print('  t%5.2f %-14s far>%g prem %g-%g day>%g eff>%g stop>%g %s %-7s| n%4d %+5.0f w%.2f 1:%.1f | n%4d %+5.0f w%.2f 1:%.1f t%5.2f'%(*r[:8],*r[8:19]))
    for fm in('fut','cr','db','buy'):
        z=[r for r in H if r[8][0]==fm];print('form',fm,len(z),'earned after',np.mean([r[15]>0 for r in z]).round(2) if z else '')
