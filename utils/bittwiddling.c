/*
 * Copyright (c) Paul Stankovski
 * Free for all non-commercial use unless this directive conflicts with
 * other applicable copyright statement(s), patent holders, laws or such.
 */
#include "bittwiddling.h"
#include <string.h>
#include "memory_utils.h"

int isPowerOfTwo(u64 v) { return v == 0 || !(v & (v - 1)); }

unsigned int lg(u64 v) {
  unsigned int l = 0;
  while (v >>= 1) {
    l++;
  }
  return l;
}

unsigned int weightKR(u64 v) { /* fast if low weight */
  unsigned int c;
  for (c=0; v; c++) {
    v &= v - 1;
  }
  return c;
}

unsigned int weight(u64 v) { /* constant speed, weight oblivious */
#if 0 /* straightforward parallel implementation */
  v = ((v >> 1) & 0x5555555555555555ULL) + (v & 0x5555555555555555ULL);
  v = ((v >> 2) & 0x3333333333333333ULL) + (v & 0x3333333333333333ULL);
  v = ((v >> 4) & 0x0F0F0F0F0F0F0F0FULL) + (v & 0x0F0F0F0F0F0F0F0FULL);
  return (v * 0x0101010101010101ULL) >> 56;
//TODO: improve according to https://graphics.stanford.edu/~seander/bithacks.html#CountBitsSetParallel
#endif
#if 0
  v = v - ((v >> 1) & 0x5555555555555555ULL);
  v = ((v >> 2) & 0x3333333333333333ULL) + (v & 0x3333333333333333ULL);
  return (((v + (v >> 4)) & 0x0F0F0F0F0F0F0F0FULL) * 0x0101010101010101ULL) >> 56;
#endif
#if 0
  v -= (v >> 1) & 0x5555555555555555ULL;
  v = ((v >> 2) & 0x3333333333333333ULL) + (v & 0x3333333333333333ULL);
  return (((v + (v >> 4)) & 0x0F0F0F0F0F0F0F0FULL) * 0x0101010101010101ULL) >> 56;
#endif
#if 0
  v -= (v >> 1) & 0x5555555555555555ULL;
  v -= 3 * ((v >> 2) & 0x3333333333333333ULL); // generalizing the trick used for the first line
  return (((v + (v >> 4)) & 0x0F0F0F0F0F0F0F0FULL) * 0x0101010101010101ULL) >> 56;
#endif
#if 1
  v -= (v >> 1) & 0x5555555555555555;
  v -= 3 * ((v >> 2) & 0x3333333333333333); // generalizing the trick used for the first line (generalizable to any given word size)
  return (((v + (v >> 4)) & 0x0F0F0F0F0F0F0F0F) * 0x0101010101010101) >> 56;
#endif
}

unsigned int bufWeight(const u8 *buf, int n) {
  int u = n / sizeof(u64), r = n % sizeof(u64);
  int i;
  unsigned int w = 0;
  u64 *p = (u64*)buf;

  for (i=0; i<u; i++) {
    w += weight(*p++);
  }

  if (r > 0) {
    u64 t = 0;
    MEMCPY(&t, buf + n - r, r);
    w += weight(t);
  }

  return w;
}

int numInitialZeroBits(const u8 *buf, int numBytes) {
  int n = 0;
  int i;

  if (!buf)
    return -1;

  for (i=0; i<numBytes; i++, buf++) {
    if (*buf != 0) break;
    n += 8;
  }
  if (i == numBytes) { return n; }
  if ((*buf) & 0x01) { return n; } n++;
  if ((*buf) & 0x02) { return n; } n++;
  if ((*buf) & 0x04) { return n; } n++;
  if ((*buf) & 0x08) { return n; } n++;
  if ((*buf) & 0x10) { return n; } n++;
  if ((*buf) & 0x20) { return n; } n++;
  if ((*buf) & 0x40) { return n; } n++;
  if ((*buf) & 0x80) { return n; } n++;
  return n;
}

int numInitialZeroBitsByBlocks(const u8 *buf, int numBytes, int blockSize) {
  int i, n = 0;
  const int numBlocks = numBytes / blockSize;

  if (!buf) return -1;

  for (i=0; i<numBlocks; i++) {
    int w = (int)bufWeight(buf, blockSize);
    n += blockSize * 8 - w;
    if (w) return n;
    buf += blockSize;
  }

  return n;
}

inline int getBufBit(const u8 *buf, int bit) {
  return (buf[bit / 8] >> (bit & 7)) & 1;
}

inline void setBufBit(u8 *buf, int bit, int value) {
  if (value)
    buf[bit / 8] |= (u8)(1 << (bit & 7));
  else
    buf[bit / 8] &= (u8)(0xFF ^ (1 << (bit & 7)));
}

inline void flipBufBit(u8 *buf, int bit) {
  buf[bit / 8] ^= (u8)(1 << (bit & 7));
}

inline int getBit(const u64 *buf, int bit) { return (buf[bit / 64] >> (bit & 63)) & 1; }

inline void setBit(u64 *buf, int bit) { buf[bit / 64] |= (u64)1 << (bit & 63); }

inline void clearBit(u64 *buf, int bit) { buf[bit / 64] &= (u64)0xFFFFFFFFFFFFFFFF ^ ((u64)1 << (bit & 63)); }

inline void flipBit(u64 *buf, int bit) { buf[bit / 64] ^= (u64)1 << (bit & 63); }

inline void setBitValue(u64 *buf, int bit, int value) { if (value) { setBit(buf, bit); } else { clearBit(buf, bit); } }










#if 0
#endif
#if 0 /* for measuring the performance of weight */
#include "rdtsc.h"
u64 timing2(int bits) {
  u64 c1, c2;
  long i;
  u64 min = 1000000;
  u64 term = bits == 0 ? 0 : bits == 64 ? 0xFFFFFFFFFFFFFFFF : ((u64)1 << bits) - 1;

  for (i=0; i<WARMUP_ROUNDS+N; i++) {
    u64 c1, c2, diff;
    c1 = rdtsc();
    weight(term);
    c2 = rdtsc();
    if (i >= WARMUP_ROUNDS) {
      if (c1 < c2) { /* the expected case */
        diff = c2 - c1;
        if (diff < min) min = diff;
      }
    }
  }
  return min - 10;
}

void timing3(void) {
  int i;

  printf("Bits in word   Execution time of weight in cycles\n\n");
  for (i=0; i<65; i++)
    printf("%7d %24Ld\n", i, timing2(i));
}
#endif
