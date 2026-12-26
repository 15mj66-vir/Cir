import pickle,numpy as np,multiprocessing as mp
W='/home/claude/w/';z=np.load(W+'pan.npz');DS=[str(x) for x in z['d']];ix={s:i for i,s in enumerate(z['s'])};to,_=pickle.load(open(W+'cuts.pkl','rb'))
def rt(s):
    n=0
    while s in to and n<6:s=to[s];n+=1
    return s
def one(t):
    o=pickle.load(open(W+'day/'+DS[t],'rb'))['O'];o=o[(o.c>0)&(o.v>=5)];m={s:ix.get(rt(s),-1) for s in o.s.unique()};i=o.s.map(m).to_numpy();g=i>=0;o=o[g]
    return i[g].astype(np.int16),(o.e.values.astype('datetime64[D]').astype(np.int64)).astype(np.int32),o.K.to_numpy(np.float32),o.cp.to_numpy(np.int8),np.full(len(o),t,np.int16),o.c.to_numpy(np.float32),np.minimum(o.v,3e4).to_numpy(np.int16),o.lot.to_numpy(np.float32)
if __name__=='__main__':
    with mp.Pool(2) as P:R=P.map(one,range(len(DS)),32)
    A=[np.concatenate(x) for x in zip(*R)];s=np.lexsort((A[4],A[3],A[2],A[1],A[0]));A=[a[s] for a in A];np.savez(W+'so.npz',**{k:a for k,a in zip('i e K cp t c v lot'.split(),A)});print(len(A[0]))
