#include <math.h>
/* momentum of any length: over the last k bars the price went z usual moves, for the first time; in at the next open; stop 1.5 usual k-moves, then half of the best gain at a close; day: 1 = out at the day's last bar */
int run(int n,const double*o,const double*h,const double*l,const double*c,const int*d,int k,double zt,int day,int hold,double cost,const double*flt,double*R,double*P,int*I,int*S,int*L){
 int m=0;double pz=0;int i=80,j;
 while(i<n-1){double s=0,q=0;for(j=i-k-59;j<=i-k;j++){double r=log(c[j]/c[j-1]);s+=r;q+=r*r;}
  double sd=sqrt(fmax(q/60-(s/60)*(s/60),1e-14))*sqrt(k),z=log(c[i]/c[i-k])/sd;int sg=z>zt&&pz<=zt?1:z<-zt&&pz>=-zt?-1:0;pz=z;
  if(!sg||(flt&&flt[i]<.5)||(day&&d[i+1]!=d[i])){i++;continue;}
  double e=o[i+1],R0=1.5*sd,st=e*(1-sg*R0),best=0,x=0;int t;
  for(t=i+1;t<n;t++){ if(sg>0?l[t]<=st:h[t]>=st){x=sg>0?fmin(o[t],st):fmax(o[t],st);break;}
   double g=sg*(c[t]/e-1);if(g>best)best=g;double gb=fmax(R0,.5*best);
   if(best-g>=gb||t-i>=hold||t==n-1||(day&&d[t+1]!=d[t])){x=t+1<n&&!(day&&d[t+1]!=d[t])?o[t+1]:c[t];break;}}
  double p=sg*(x/e-1)-cost;P[m]=p;R[m]=p/R0;I[m]=i;S[m]=sg;L[m]=t-i;m++;i=t+1;pz=9*sg;}
 return m;}
