#ifndef PRESS_ANY_KEY_H
#define PRESS_ANY_KEY_H

#if defined(WIN32) || defined(_WIN32) || defined(WIN64) || defined(_WIN64)
#include <conio.h>
void pressAnyKey(void);
#else
void pressAnyKey(void);
void kbhit(void);
int getch(void);
#endif

#endif

