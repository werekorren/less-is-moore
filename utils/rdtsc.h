#ifndef RDTSC_H
#define RDTSC_H

#include "platform_types.h"

//extern u64(*const rdtsc)(void);
u64 rdtsc(void);

/*#define TEST*/
#ifdef TEST
void testRdtsc(void);
#endif

#endif

