import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as sw
for ix in('NIFTY','SENSEX'):
    z=np.load(ix+'.npz');q={k:z[k] for k in z.files};S=q['S'];P=np.pad(S,((0,0),(7,7)),mode='edge');m=np.median(sw(P,15,axis=1),2);b=np.abs(S/m-1)>.008;S=np.where(b,np.nan,S);i=np.where(np.isfinite(S),np.arange(375),0);np.maximum.accumulate(i,1,out=i);S=np.take_along_axis(S,i,1);S[:,0]=np.where(np.isfinite(S[:,0]),S[:,0],m[:,0]);print(ix,'faulty minutes',b.sum(),np.isnan(S).sum());q['S']=S;np.savez(ix+'.npz',**q)
