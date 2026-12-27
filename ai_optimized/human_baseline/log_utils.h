#ifndef LOG_UTILS_H
#define LOG_UTILS_H
#include <stdint.h>
#include <time.h>
#include <stdio.h>
typedef uint64_t u64;
#define LOGALL 0
static inline void logDateRaw(void *unused, int mode) {
    (void)unused; (void)mode;
    time_t t=time(NULL); char buf[64]; strftime(buf,sizeof buf,"%a %H:%M:%S",localtime(&t)); fputs(buf,stdout);
}
static inline void logTimeRaw(void *unused, int mode, time_t start) {
    (void)unused; (void)mode;
    printf("%.0f sec",difftime(time(NULL),start));
}
#endif
