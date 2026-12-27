#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
/* Rattle bridge candidate -- C reference, not formally verified. Values are canonical
   unsigned base 2^16 limbs. Input: RLN1, op byte (1=add,2=sub,3=mul,4=divmod,5=gcd),
   three zero reserved bytes, little-endian u32 lengths a,b, packed u16 limbs.
   Output: u32 lengths x,y followed by their limbs (y empty unless divmod).
   Caller owns buffers; on all failures output and written are untouched.
   Scratch allocations, including transient remainder, bounded by budget limbs.
   C caller must provide valid allocated buffers; no pointer validity claim. */
enum {OK=0,BAD=1,DOMAIN=2,RESOURCE=3,OUT_SMALL=4};
typedef struct {uint16_t *v; size_t n,cap;} N;
static uint32_t r32(const uint8_t*p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void w32(uint8_t*p,uint32_t x){for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(x>>(8*i));}
static uint16_t r16(const uint8_t*p){return (uint16_t)((uint32_t)p[0]|(uint32_t)p[1]<<8);}
static void trim(N*a){while(a->n && !a->v[a->n-1])--a->n;}
static void drop(N*a){free(a->v);*a=(N){0};}
static int make(N*a,size_t cap,size_t *left){
 if(cap>*left || cap>SIZE_MAX/sizeof(uint16_t))return RESOURCE;
 a->v=cap?calloc(cap,sizeof(uint16_t)):NULL;
 if(cap&&!a->v)return RESOURCE;
 a->cap=cap;a->n=0;*left-=cap;return OK;
}
static void release(N*a,size_t*left){*left+=a->cap;drop(a);}
static int cmp(const N*a,const N*b){
 if(a->n!=b->n)return a->n>b->n?1:-1;
 for(size_t i=a->n;i-->0;)if(a->v[i]!=b->v[i])return a->v[i]>b->v[i]?1:-1;
 return 0;
}
static uint16_t get(const N*a,size_t i){return i<a->n?a->v[i]:0;}
static int copy(N*a,const N*b){if(b->n>a->cap)return RESOURCE;if(b->n)memcpy(a->v,b->v,b->n*sizeof(uint16_t));a->n=b->n;return OK;}
static int add(const N*a,const N*b,N*z,size_t*left){
 size_t n=a->n>b->n?a->n:b->n;if(n==SIZE_MAX)return RESOURCE;
 int s=make(z,n+1,left);if(s)return s;
 uint32_t c=0;for(size_t i=0;i<n;i++){uint32_t t=(uint32_t)get(a,i)+get(b,i)+c;z->v[i]=(uint16_t)t;c=t>>16;}
 z->n=n; if(c)z->v[z->n++]=(uint16_t)c;return OK;
}
/* a>=b, exact in-place subtract. No underflow from the signed cell. */
static int sub_inplace(N*a,const N*b){
 if(cmp(a,b)<0)return DOMAIN;int32_t borrow=0;
 for(size_t i=0;i<a->n;i++){int32_t t=(int32_t)a->v[i]-get(b,i)-borrow;borrow=(t<0);a->v[i]=(uint16_t)(t+borrow*65536);}
 if(borrow)return DOMAIN;trim(a);return OK;
}
static int sub(const N*a,const N*b,N*z,size_t*left){
 if(cmp(a,b)<0)return DOMAIN;int s=make(z,a->n,left);if(s)return s;
 if((s=copy(z,a)))return s; return sub_inplace(z,b);
}
static int mul(const N*a,const N*b,N*z,size_t*left){
 if(!a->n||!b->n)return make(z,0,left);
 if(a->n>SIZE_MAX-b->n)return RESOURCE;
 int s=make(z,a->n+b->n,left);if(s)return s;
 for(size_t i=0;i<a->n;i++){uint32_t c=0;
  for(size_t j=0;j<b->n;j++){uint64_t t=(uint64_t)z->v[i+j]+(uint64_t)a->v[i]*b->v[j]+c;
   if(t>UINT32_MAX)return DOMAIN;z->v[i+j]=(uint16_t)t;c=(uint32_t)(t>>16);}
  if(z->v[i+b->n])return DOMAIN;z->v[i+b->n]=(uint16_t)c;
 }
 z->n=z->cap;trim(z);return OK;
}
static int shlbit(N*a,unsigned bit){
 uint32_t c=bit;
 for(size_t i=0;i<a->n;i++){uint32_t t=(uint32_t)a->v[i]*2+c;a->v[i]=(uint16_t)t;c=t>>16;}
 if(c){if(a->n==a->cap)return RESOURCE;a->v[a->n++]=(uint16_t)c;}return OK;
}
static int divmod(const N*a,const N*b,N*q,N*r,size_t*left){
 if(!b->n)return DOMAIN;
 int s=make(q,a->n,left);if(s)return s;
 /* r < b invariant; a shift can have b->n+1 digits */
 if(b->n==SIZE_MAX)return RESOURCE;
 if((s=make(r,b->n+1,left)))return s;
 q->n=a->n;
 for(size_t i=a->n;i-->0;)for(unsigned k=16;k-->0;){
  if((s=shlbit(r,(a->v[i]>>k)&1)))return s;
  if(cmp(r,b)>=0){if((s=sub_inplace(r,b)))return s;q->v[i]|=(uint16_t)(UINT32_C(1)<<k);}
  if(cmp(r,b)>=0)return DOMAIN;
 }
 trim(q);return OK;
}
static int gcd(const N*a,const N*b,N*z,size_t*left){
 N x={0},y={0};int s=make(&x,a->n,left);
 if(s)goto done;if((s=make(&y,b->n,left)))goto done;
 if((s=copy(&x,a))||(s=copy(&y,b)))goto done;
 while(y.n){N q={0},r={0};s=divmod(&x,&y,&q,&r,left);
  release(&q,left);if(s){release(&r,left);goto done;}
  if(cmp(&r,&y)>=0){release(&r,left);s=DOMAIN;goto done;}
  release(&x,left);x=y;y=r;
 }
 *z=x;x=(N){0};
done:release(&x,left);release(&y,left);return s;
}
int rln_eval(const uint8_t*in,size_t inlen,uint8_t*out,size_t outcap,size_t budget,size_t *written){
 if(!in||!out||!written||inlen<16||memcmp(in,"RLN1",4)||in[5]||in[6]||in[7])return BAD;
 unsigned op=in[4];if(op<1||op>5)return BAD;
 size_t na=r32(in+8),nb=r32(in+12);
 if(na>SIZE_MAX-nb || na+nb>(SIZE_MAX-16)/2 || 16+2*(na+nb)!=inlen)return BAD;
 if((na&&!r16(in+16+2*(na-1)))||(nb&&!r16(in+16+2*na+2*(nb-1))))return BAD;
 N a={0},b={0},x={0},y={0}; size_t left=budget;
 int s=make(&a,na,&left);if(s)goto done;
 if((s=make(&b,nb,&left)))goto done;
 a.n=na;b.n=nb;for(size_t i=0;i<na;i++)a.v[i]=r16(in+16+2*i);for(size_t i=0;i<nb;i++)b.v[i]=r16(in+16+2*na+2*i);
 switch(op){case 1:s=add(&a,&b,&x,&left);break;case 2:s=sub(&a,&b,&x,&left);break;case 3:s=mul(&a,&b,&x,&left);break;case 4:s=divmod(&a,&b,&x,&y,&left);break;case 5:s=gcd(&a,&b,&x,&left);break;}
 if(s)goto done;
 if(x.n>UINT32_MAX||y.n>UINT32_MAX||x.n>SIZE_MAX-y.n||x.n+y.n>(SIZE_MAX-8)/2){s=RESOURCE;goto done;}
 size_t len=8+2*(x.n+y.n);if(len>outcap){s=OUT_SMALL;goto done;}
 /* input may alias output: all input is already staged in fresh allocation. */
 w32(out,(uint32_t)x.n);w32(out+4,(uint32_t)y.n);
 for(size_t i=0;i<x.n;i++){out[8+2*i]=(uint8_t)x.v[i];out[9+2*i]=(uint8_t)(x.v[i]>>8);}
 for(size_t i=0;i<y.n;i++){out[8+2*x.n+2*i]=(uint8_t)y.v[i];out[9+2*x.n+2*i]=(uint8_t)(y.v[i]>>8);}
 *written=len;
 done:release(&a,&left);release(&b,&left);release(&x,&left);release(&y,&left);return s;
}

