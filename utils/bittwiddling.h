#ifndef BITTWIDDLING_H
#define BITTWIDDLING_H
#include "platform_types.h"

#define BIT_ARRAY(name,size) u8 name[((size) + 7) / 8];

int isPowerOfTwo(u64 v);
unsigned int lg(u64 v);

unsigned int weightKR(u64 v);
unsigned int weight(u64 v);
unsigned int bufWeight(const u8 *buf, int n);

int numInitialZeroBits(const u8 *buf, int numBytes);
int numInitialZeroBitsByBlocks(const u8 *buf, int numBytes, int blockSize);

int getBufBit(const u8 *buf, int bit);
void setBufBit(u8 *buf, int bit, int value);
void flipBufBit(u8 *buf, int bit);

int getBit(const u64 *buf, int bit);
void setBit(u64 *buf, int bit);
void clearBit(u64 *buf, int bit);
void flipBit(u64 *buf, int bit);
void setBitValue(u64 *buf, int bit, int value);

#endif

