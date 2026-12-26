#include <math.h>
/* his compression: by time, the longest box back from yesterday that fits in w usual ranges (at least nmin candles, flat); by size, the last 5 candles inside q usual ranges. Out of it at a close beyond the box: in at the next open. Stop: the other side of the box, at most cap usual ranges; then half of the best gain given back at a close (or the first close back inside the box). */
int run(int n,const double*o,const double*h,const double*l,const double*c,const double*a,const int*d,double w,int nmin,double q5,int day,double cost,double cap,int ex,double*R,double*P,int*I,int*S,int*L,int*B,double*V,double*F){
 int m=0,i=60;while(i<n-1){double A=a[i-1];if(A<=0||(day&&d[i+1]!=d[i])){i++;continue;}
  double hi=h[i-1],lo=l[i-1];int k=i-1;while(k>0&&(!day||d[k-1]==d[i]||1)){double x=fmax(hi,h[k-1]),y=fmin(lo,l[k-1]);if(x-y>w*A||i-k>2000)break;hi=x;lo=y;k--;}
  int nb=i-k;int t1=nmin>0&&nb>=nmin&&fabs(c[i-1]-c[k])<=.6*(hi-lo);double h5=h[i-1],l5=l[i-1];for(int j=i-5;j<i;j++){h5=fmax(h5,h[j]);l5=fmin(l5,l[j]);}int t2=q5>0&&h5-l5<=q5*A;
  if(!t1&&!t2){i++;continue;} if(!t1){hi=h5;lo=l5;nb=5;}
  int s=c[i]>hi?1:c[i]<lo?-1:0;if(!s){i++;continue;}
  double e=o[i+1],st=s>0?lo:hi,r=s*(e-st);if(r>cap*A){r=cap*A;st=e-s*r;}if(r<.3*A){i++;continue;}
  double best=0,x=0,edge=s>0?hi:lo,fm=0;int t;for(t=i+1;t<n;t++){if(s>0?l[t]<=st:h[t]>=st){x=s>0?fmin(o[t],st):fmax(o[t],st);break;}
   double g=s*(c[t]-e);if(g>best)best=g;int end=t==n-1||(day&&d[t+1]!=d[t]);int out=ex==0?(best-g>=fmax(r,.5*best)):(s*(c[t]-edge)<0||(best>r&&best-g>=.5*best));if(end||out){x=end?c[t]:o[t+1];break;}}
  for(int j=i+1;j<n&&j<=i+10&&(!day||d[j]==d[i]);j++)fm=fmax(fm,s*(c[j]-e));
  double p=s*(x-e)/e-cost;P[m]=p;R[m]=p*e/r;I[m]=i;S[m]=s;L[m]=t-i;B[m]=nb;V[m]=t1?1:0;F[m]=fm/A;m++;i=t+1;}
 return m;}
