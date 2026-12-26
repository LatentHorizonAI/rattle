/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <fenv.h>
#include <xmmintrin.h>
int main(void) {
 if (fegetround()!=FE_TONEAREST || (_mm_getcsr() & ((1u<<15)|(1u<<6)))) return 2;
 uint32_t m,a,b,z;
 while (fread(&m,4,1,stdin)==1 && fread(&a,4,1,stdin)==1 && fread(&b,4,1,stdin)==1) {
  float x,y; memcpy(&x,&a,4);memcpy(&y,&b,4);
  if(m>1)return 4;
  volatile float r=m==0?x+y:x-y; float q=r;
  memcpy(&z,&q,4);if(fwrite(&z,4,1,stdout)!=1)return 3;
 }
 return ferror(stdin)||ferror(stdout);
}

