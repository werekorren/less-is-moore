/* No keyboard polling in unattended Linux benchmark. */
static inline int kbhit(void){return 0;}
static inline int getch(void){return -1;}
