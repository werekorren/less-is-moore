#include <stdio.h>
#include <stdlib.h>
#include "moore_matrix.h"
#include "log_utils.h"
#include "press_any_key.h"

int main() {
  logDateRaw(NULL, LOGALL);
  printf(": Searching for a graph of degree %d with girth at least 5...\n", K);
  initialize();

  int found = find_moore_matrix();
  if (found) {
    mm_state_print();
  }
  logDateRaw(NULL, LOGALL);
  if (!found) {
    printf(": No graph of degree %d with girth at least 5 exists\n", K);
    return 0;
  }

  printf(": Found graph of degree %d with girth 5 (or possibly more)\n", K);
  logDateRaw(NULL, LOGALL);
  printf(": Printing matrix in SAGE format\n");
  print_mm_state_in_sage_format();
//  pressAnyKey();
  return 0;
}
