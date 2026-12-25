#include <math.h>
void rast(int W,int H,int nt,const float*P,const float*A,const int*T,const int*G,float*Z,float*O,int*M){
#define NA 6
for(int t=0;t<nt;t++){const float*a=P+3*T[3*t],*b=P+3*T[3*t+1],*c=P+3*T[3*t+2];
float d=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);if(fabsf(d)<1e-9)continue;
int x0=fmaxf(0,floorf(fminf(a[0],fminf(b[0],c[0])))),x1=fminf(W-1,ceilf(fmaxf(a[0],fmaxf(b[0],c[0])))),y0=fmaxf(0,floorf(fminf(a[1],fminf(b[1],c[1])))),y1=fminf(H-1,ceilf(fmaxf(a[1],fmaxf(b[1],c[1]))));
for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){float u=((x-a[0])*(c[1]-a[1])-(y-a[1])*(c[0]-a[0]))/d,v=((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]))/d,w=1-u-v;
if(u<-1e-4||v<-1e-4||w<-1e-4)continue;float z=w*a[2]+u*b[2]+v*c[2];int i=y*W+x;if(z>Z[i]){Z[i]=z;M[i]=G[t];for(int k=0;k<NA;k++)O[NA*i+k]=w*A[NA*T[3*t]+k]+u*A[NA*T[3*t+1]+k]+v*A[NA*T[3*t+2]+k];}}}}
#include <math.h>
#include <stdlib.h>
// strands: n x m x 3 screen pts, per point rgb; opaque-ish zbuffered splat
void hair(int W,int H,int n,int m,const float*P,const float*C,const float*wd,float*Z,float*I,float*A){
for(int s=0;s<n;s++)for(int j=0;j<m-1;j++){const float*a=P+3*(s*m+j),*b=a+3;const float*c=C+4*(s*m+j),*e=c+4;
float dx=b[0]-a[0],dy=b[1]-a[1];float L=sqrtf(dx*dx+dy*dy);int k=(int)(L*1.3)+1;float r=wd[s];
for(int q=0;q<k;q++){float t=(float)q/k,x=a[0]+t*dx,y=a[1]+t*dy,z=a[2]+t*(b[2]-a[2]);
for(int yy=floorf(y-r);yy<=ceilf(y+r);yy++)for(int xx=floorf(x-r);xx<=ceilf(x+r);xx++){if(xx<0||yy<0||xx>=W||yy>=H)continue;
float d=hypotf(xx-x,yy-y);float w=1-d/(r+.5f);if(w<=0)continue;int i=yy*W+xx;float al=(c[3]+t*(e[3]-c[3]))*w;
if(z<Z[i]-.03f)continue; if(al>.55f)Z[i]=fmaxf(Z[i],z);
if(al>.92f)al=.92f;al*=.6f;
for(int h=0;h<3;h++)I[3*i+h]=I[3*i+h]*(1-al)+al*(c[h]+t*(e[h]-c[h]));}}}}
