#include "moore_matrix.h"
#include "assert_utils.h"
#include "log_utils.h"
#include <stdio.h>
#include <string.h> /* mem functions */
#include <assert.h>
#include <inttypes.h>
#include <conio.h>

/*
 * Computes a Moore graph of degree degree K, if one exists.
 *
 * K is defined in moore_matrix.h.
 * The graph is computed by exhaustively searching through all possible graph configurations.
 * While this may sound like a suicide mission, the search is performed in a way that allows
 * the algorithm to skip forward through the search space in an efficient way. This is accomplished
 * by utilizing the imposed structure constraints of Moore graphs.
 *
 * This program can compute all Moore graphs in a fraction of a second.
 * The big Moore graph with K=57 is, unfortunately but expectedly, out of reach.
 *
 * While this program was specifically written to search for Moore graphs, the same techniques can be used to search for other discrete structures.
 * If you found this code useful for that or other purposes, please acknowledge the source.
 *
 */

/* Moore matrix */
static ViabilityMatrix vm;
static MooreMatrixState mm; /* this is where the final Moore matrix is stored */

/* pre-compute state counter variables, for efficiency and readability */
typedef struct {
  int i; // 0 .. K-1 (current submatrix row)
  int j; // 0 .. K-1 (current submatrix column)
  int row; // 0 .. K-2
} StateCountersContext;

// number of submatrices in the upper half times the number of rows within each submatrix
#define NUM_STATES (K * (K - 1) / 2 * (K - 1))

int start_state_after_initialization;

/* state counters point at  */
static StateCountersContext counter[NUM_STATES];
static u64 current_state = 0; // 0 .. NUM_STATES-1
static u64 max_current_state;

static int getVMEntry(int i, int j) {
  assert(i < N && "i-value too large");
  assert(j < N && "j-value too large");
  if (i <= j) {
    return vm.v[i][j];
  }
  return vm.v[j][i];
}

static void setVMEntry(int i, int j, int value) {
  assert(i < N && "i-value too large");
  assert(j < N && "j-value too large");
  if (i <= j) {
    vm.v[i][j] = value;
    return;
  }
  vm.v[j][i] = value;
}

static int getVMSMEntry(int i, int j, int row, int col) {
  assert(0 <= i && i < K && "i-value too large");
  assert(0 <= j && j < K && "j-value too large");
  assert(0 <= row && "row-value too small");
  assert(row < K-1 && "row-value too large");
  assert(0 <= col && "col-value too small");
  assert(col < K-1 && "col-value too large");
  int a = 1+K+i*(K-1)+row;
  int b = 1+K+j*(K-1)+col;
  assert(a < N && "a-value too large");
  assert(b < N && "b-value too large");
  if (i <= j) {
    return vm.v[a][b];
  }
  return vm.v[b][a];
}

#if 0
static void setVMSMEntry(int i, int j, int row, int col, int value) {
  assert(i < K && "i-value too large");
  assert(j < K && "j-value too large");
  assert(row < K-1 && "row-value too large");
  assert(col < K-1 && "col-value too large");
  assert(-1 <= value && "value too small");
  int a = 1+K+i*(K-1)+row;
  int b = 1+K+j*(K-1)+col;
  assert(a < N && "a-value too large");
  assert(b < N && "b-value too large");
  if (i <= j) {
    vm.v[a][b] = value;
    return;
  }
  vm.v[b][a] = value;
}
#endif

static void addVMSMEntry(int i, int j, int row, int col, int amount) {
  assert(i < K && "i-value too large");
  assert(j < K && "j-value too large");
  assert(row < K-1 && "row-value too large");
  assert(col < K-1 && "col-value too large");
  int a = 1+K+i*(K-1)+row;
  int b = 1+K+j*(K-1)+col;
  assert(a < N && "a-value too large");
  assert(b < N && "b-value too large");
  if (i <= j) {
    vm.v[a][b] = vm.v[a][b] + amount;
    assert(-1 <= vm.v[a][b] && "value too small");
    return;
  }
  vm.v[b][a] = vm.v[b][a] + amount;
  assert(-1 <= vm.v[b][a] && "value too small");
}

#if 0
static void setVMSMIdentity(int i, int j) {
  int row, col;
  for (row=0; row<K-1; row++) {
    for (col=0; col<K-1; col++) {
      setVMSMEntry(i, j, row, col, row == col ? 1 : 0);
    }
  }
}
#endif

static void initializeViabilityMatrix(void) {  /* sets entries that can be trivially deduced */
  int i, j;
  /* set all entries to zero */
  for (i=0; i<N; i++) {
    for (j=0; j<N; j++) {
      setVMEntry(i, j, 0);
    }
  }
  /* set level zero adjacencies */
  for (i=0; i<K; i++) {
    setVMEntry(0, i+1, 1);
  }
  /* set level one adjacencies */
  for (i=0; i<K; i++) {
    for (j=0; j<K-1; j++) {
      setVMEntry(1+i, 1+K+i*(K-1)+j, 1);
    }
  }
#if 0
  /* set the level two adjacencies that can be deduced */
  /* wlog, first row of submatrices can be set to identity matrices */
  /* this accounts for ((K-1) * (K-1)) of the initial states */
  for (i=0; i<K-1; i++) { /* set identity sub-matrices */
    for (j=i+1; j<K; j++) {
      setVMSMIdentity(i, j);
    }
  }
#endif
}

static void initializeStateCounters(void) {
  int s;
  int current_submatrix_i = 0; // 0 .. K
  int current_submatrix_j = 1; // 0 .. K
  int current_submatrix_row = 0; // 0 .. K-1
  for (s=0; s<NUM_STATES; s++) {

    assert(0 <= current_submatrix_i && current_submatrix_i <= K-1 && "state counter index error in submatrix i");
    assert(0 <= current_submatrix_j && current_submatrix_j <= K-1 && "state counter index error in submatrix j");
    assert(current_submatrix_i < current_submatrix_j && "state counter index error in submatrix (i >= j)");
    assert(0 <= current_submatrix_row && current_submatrix_row <= K-2 && "state counter index error in submatrix row");

    counter[s].i = current_submatrix_i;
    counter[s].j = current_submatrix_j;
    counter[s].row = current_submatrix_row;

    /* move to the next submatrix on the right */
    current_submatrix_j++;
    if (current_submatrix_j < K) {
      continue;
    }

    /* if not possible, move to the next row within the same row of submatrices */
    current_submatrix_j = current_submatrix_i + 1;
    current_submatrix_row++;
    if (current_submatrix_row < K-1) {
      continue;
    }

    /* if not possible, move to the next row of submatrices */
    current_submatrix_row = 0;
    current_submatrix_i++;
    current_submatrix_j = current_submatrix_i + 1;
  }
  max_current_state = current_state = 0; // set current state
}

void vm_state_print(void) {
  int i, j;
  printf("Viability matrix state:\n");
  for (i=0; i<N; i++) {
    for (j=0; j<N; j++) {
      printf("%d", getVMEntry(i, j));
      if (j == 0 || ((j >= K) && ((j - K) % (K-1) == 0))) {
        printf(" ");
      }
    }
    printf("\n");
    if (i == 0 || ((i >= K) && ((i - K) % (K-1) == 0))) {
      printf("\n");
    }
  }
}

void mm_state_print(void) {
  int i, j, k;
  printf("Moore matrix state:\n");
  for (i=0; i<K; i++) {
    for (k=0; k<K-1; k++) {
      for (j=0; j<K; j++) {
        if (i >= j) {
          printf("   ");
        } else {
          printf("%2d ", mm.m[i][j][k]);
        }
      }
      printf("\n");
    }
    printf("\n");
  }
}

void state_print(void) {
  vm_state_print();
  mm_state_print();
}

static inline int reached_end_of_state(void) { return current_state == NUM_STATES; }

static inline int reached_beginning_of_state(void) { return current_state < start_state_after_initialization; }

static inline int get_current_mm_submatrix_row_entry(void) {
  return mm.m[counter[current_state].i][counter[current_state].j][counter[current_state].row];
}

static inline int get_mm_submatrix_row_entry(int i, int j, int row) {
  assert(0 <= i && i < K && "invalid i");
  assert(0 <= j && j < K && "invalid j");
  assert(0 <= row && row < K && "invalid row");
  assert(i <= j && "looking for row entry in lower part of mm");
  return mm.m[i][j][row];
}

static int getMMEntry(int i, int j) {
  int ii = (i - K - 1) / (K - 1);
  int jj = (j - K - 1) / (K - 1);
  int row = (i - K - 1) % (K - 1);
  int col = (j - K - 1) % (K - 1);
  int mm_row_entry;
  assert(0 <= ii && ii < K && "ii-value too large");
  assert(0 <= jj && jj < K && "jj-value too large");
  assert(0 <= row && "row-value too small");
  assert(row < K-1 && "row-value too large");
  assert(0 <= col && "col-value too small");
  assert(col < K-1 && "col-value too large");
  assert(i < N && "i-value too large");
  assert(j < N && "j-value too large");
  if (ii <= jj) {
    mm_row_entry = get_mm_submatrix_row_entry(ii, jj, row);
    return mm_row_entry == col;
  }
  mm_row_entry = get_mm_submatrix_row_entry(jj, ii, col);
  return mm_row_entry == row;
}

static int getMMSMEntry(int i, int j, int row, int col) {
  int mm_row_entry;
  assert(0 <= i && i < K && "i-value too large");
  assert(0 <=j && j < K && "j-value too large");
  assert(0 <= row && "row-value too small");
  assert(row < K-1 && "row-value too large");
  assert(0 <= col && "col-value too small");
  assert(col < K-1 && "col-value too large");
  if (i <= j) {
    mm_row_entry = get_mm_submatrix_row_entry(i, j, row);
    return mm_row_entry == col;
  }
  mm_row_entry = get_mm_submatrix_row_entry(j, i, col);
  return mm_row_entry == row;
}

void print_mm_state_in_sage_format(void) {
  int i, j;
  printf("matrix([\n");
  for (i=0; i<N; i++) {
    printf("[%d", getVMEntry(i,0));
    for (j=1; j<N; j++) {
      if (i<K+1 || j<K+1) {
        /* level 0 and 1 vertices are nicely represented in the vm, so use those for the initial rows and cols */
        printf(",%d", getVMEntry(i,j));
      } else {
        /* use mm for all level 3 interconnections */
        printf(",%d", getMMEntry(i,j));
      }
    }
    printf(i == N-1 ? "]\n" : "],\n");
  }
  printf("])\n");
}

static inline int get_next_viable_mm_submatrix_entry(int current_entry_index) {
  int k;
  int i= counter[current_state].i;
  int j = counter[current_state].j;
  int row = counter[current_state].row;

  /* check corresponding submatrix row in viability matrix */
  for (k = current_entry_index + 1; k < K-1; k++) {
    int e;

    assert(0 <= i && i < K && "i-value too large");
    assert(0 <= j && j < K && "j-value too large");
    assert(0 <= row && "row-value too small");
    assert(row < K-1 && "row-value too large");
    assert(0 <= k && "k-value too small");
    assert(k < K-1 && "k-value too large");

    e = getVMSMEntry(i, j, row, k);
    if (e == 0) {
      assert(0 <= k && k <= K-2 && "index out of bounds in viability matrix");
      return k;
    }
  }
  return -1; /* no other viable entry found in this submatrix row */
}

void print_state_counters(void) {
  if (current_state == -1) {
    printf("Went past the beginning (no solution)\n");
    return;
  }
  if (current_state >= NUM_STATES) {
    printf("Went past the end (Moore matrix found)\n");
    return;
  }
  printf("(%d,%d,%d)\n", counter[current_state].i, counter[current_state].j, counter[current_state].row);
}

static inline void update_current_mm_entry(int new_entry) {
  assert(-1 <= new_entry && new_entry <= K-2 && "");
  mm.m[counter[current_state].i][counter[current_state].j][counter[current_state].row] = new_entry;
}

static inline void remove_current_mm_entry(void) {
  update_current_mm_entry(-1);
}

static inline void update_vm_triangles(int amount) {
  int i = counter[current_state].i;
  int j = counter[current_state].j;
  int row = counter[current_state].row;
  int x = get_current_mm_submatrix_row_entry();
  // let a and c are given by the edge that was just added (before calling this function)
  // consider all triangles with vertices a, b and c with a < b < c
  // submatrix coordinates for edge between a and c are (i,j,row,x)
  int k;

  // block the corresponding row and col of the newly added edge in the submatrix
  for (k=0; k<K-1; k++) {
    addVMSMEntry(i, j, k, x, amount); // row
    addVMSMEntry(i, j, row, k, amount); // col
  } // newly added edge is marked twice here, but that is ok since we rewind the same way
  addVMSMEntry(i, j, row, x, -amount); // compensate for adding the center twice (superfluous but for ease of debugging)

  // scan through the current submatrix row to the left to loop through the possible choices for b
  for (k=j-1;k>i;k--) { // for each submatrix to the left of the current one
    int y;

    assert(i < k && k < j && "look index check");

    y = get_mm_submatrix_row_entry(i,k,row);
    // submatrix coordinates for edge between a and (one of several possible) b are (i,k,row,y)

    // the corresponding edge from b to c is (k,j,y,x)
    addVMSMEntry(k, j, y, x, amount);
  }
}

/* block quadrangles
 *
 * marks edges non-viable if they induce a quadrangles (together with the newly added edge)
 * assumption: a new edge that was added at (i,j,row,col)
 */
static inline void update_vm_quadrangles(int amount) {
  int i = counter[current_state].i;
  int j = counter[current_state].j;
  int row = counter[current_state].row;
  int col = get_current_mm_submatrix_row_entry();
  int k, l, r, c;

  /* marks edges non-viable if they induce a quadrangles (together with the newly added edge)
   * assumption: a new edge that was added at (i,j,row,col)
   *
   * starting at the current position in mm, check for 1s in the column above.
   * vm: For every row that has a 1 in that position, for every non-zero entry on the right part of that (mm) row, add <amount> into the corresponding positions (but in the current row) in vm.
   */
  for (k=i-1; k>=0; k--) {
    for (r=K-2; r>=0; r--) {
      if (get_mm_submatrix_row_entry(k, j, r) != col) {
        continue;
      }
      /* We have found a 1 in the column above (at row k,r).
       * So what we want to do now is to 'add' this row to the current row in vm,
       * because all those edges are non-viable since they generate quadrangles when added to the current mm.
       * Note that we do not need to 'add' the whole row, just the right part of it, since we only care about maintaining the invariant.
       * Invariant: keeping the current state of the mm graph triangle- and quadrangle free with every edge that is added, so we only
       * need to consider quadrangles with an edge in the part of mm that has not yet been completed.
       */
      for (l=j+1; l<K; l++) {
        int f = get_mm_submatrix_row_entry(k, l, r);
        assert(f >= 0 && "unexpected value for f");
        addVMSMEntry(i, l, row, f, amount);
      }
    }
  }

  /* same thing here but transposed; look for ones in the *row* to the left, then 'add' those columns... */
  for (k=j-1; k>=0; k--) {
    for (c=K-2; c>=0; c--) {
      if (getMMSMEntry(i, k, row, c) < 1) {
        continue;
      }
      for (l=i+1; l<K; l++) { // for all submatrices below the current one
        for (r=0; r<K-1; r++) { // for all rows in each such submatrix
          int f = getMMSMEntry(l, k, r, c);
          if (f < 1) {
            continue;
          }
          addVMSMEntry(l, j, r, col, amount);
        }
      }
    }
  }
}

static inline void update_vm(int amount) {
  update_vm_triangles(amount);
  update_vm_quadrangles(amount);
}

static void initializeMooreMatrixState(void) {  /* sets entries that can be trivially deduced */
  int i, j, k;
  /* set all entries to -1 */
  for (i=0; i<K; i++) {
    for (j=0; j<K; j++) {
      for (k=0; k<K-1; k++) {
        mm.m[i][j][k] = -1;
      }
    }
  }
  /* set identity matrices on the first submatrix row */
  for (k=0; k<K-1; k++) {
    for (j=1; j<K; j++) {
      assert(getVMSMEntry(0,j,k,k) == 0 && "trying to add non-viable entry here");
      update_current_mm_entry(k);
      update_vm(+1);
      current_state++;
    }
  }
  /* set first row of second submatrix row */
  for (j=2; j<K; j++) { // set the entries in the first row (can be deduced)
//    assert(getVMSMEntry(1,j,0,j-1) == 0 && "trying to add non-viable entry here");
    update_current_mm_entry(j-1);
    update_vm(+1);
    current_state++;
  }
  /* update initial state counters */
  max_current_state = current_state; // update max state
  start_state_after_initialization = current_state; // store starting state (prevent backtracking to back up further than this to avoid unnecessary computation in case of searching for non-existent graphs)
//  vm_state_print();
//  mm_state_print();
//  print_mm_state_in_sage_format();
}

void initialize(void) {
  initializeStateCounters();
  initializeViabilityMatrix();
  initializeMooreMatrixState();
}

int find_moore_matrix(void) {

  time_t start_time = time(NULL);
  u64 num_steps;

  for (num_steps = 0;;num_steps++) {

    if (reached_end_of_state()) {
      logDateRaw(NULL, LOGALL);
      printf(", ");
      logTimeRaw(NULL, LOGALL, start_time);
      printf(": Found graph of degree %d with girth 5 (or possibly more)\n", K);
      return 1; // Moore matrix stored in variable mm
    }

    if (reached_beginning_of_state()) {
      logDateRaw(NULL, LOGALL);
      printf(", ");
      logTimeRaw(NULL, LOGALL, start_time);
      printf(": No graph of degree %d with girth at least 5 exists\n", K);
      return 0;
    }

    /* remove the previously used edge at this submatrix row */
    int current_entry_index = get_current_mm_submatrix_row_entry();
    if (current_entry_index > -1)
    {
      /* we got here by backtracking, meaning that an edge that we added inevitably induces a short cycle at some point further down the search tree (regardless of which other edges we add) */
      /* so now we first need to remove that edge and update mm and vm accordingly */
      update_vm(-1);
    }

    /* get current and next viable entry */
    int next_viable_entry_index = get_next_viable_mm_submatrix_entry(current_entry_index);
#if 0
    if (current_state >= 12) {
      printf("%" PRIu64 ": current_entry_index=%d, next_viable_entry_index=%d\n", current_state, current_entry_index, next_viable_entry_index);
      vm_state_print();
      mm_state_print();
    }
#endif
    remove_current_mm_entry();

    if (next_viable_entry_index == -1) { // no next viable entry found
      current_state--; // backtrack
      continue;
    }

    /* next viable entry found */
    assert(next_viable_entry_index > current_entry_index && "error in bit indexing");
    update_current_mm_entry(next_viable_entry_index);
    update_vm(+1);
    current_state++; // move forward to next state
    if (current_state > max_current_state) {
      max_current_state = current_state;
#if 1
      logDateRaw(NULL, LOGALL);
      printf(", ");
      logTimeRaw(NULL, LOGALL, start_time);
      printf(": iteration %15" PRIu64 ", state depth max = %5.2f%% = %" PRIu64 " (of %d)\n", num_steps, (u64)100 * current_state / (float)NUM_STATES, current_state, NUM_STATES);
//      state_print();
//      print_mm_state_in_sage_format();
#endif
    }
    if (kbhit()) {
      switch (getch()) {
        case 'v': vm_state_print(); break;
        case 'm': mm_state_print(); break;
        case 'p': state_print(); break;
        case 's': print_mm_state_in_sage_format(); break;
      }
      logDateRaw(NULL, LOGALL);
      printf(", ");
      logTimeRaw(NULL, LOGALL, start_time);
      printf(": iteration %15" PRIu64 ", state depth (current, max) = (%5.2f%%, %5.2f%%) = (%" PRIu64 ", %" PRIu64 ") [of %d]\n", num_steps, (u64)100 * current_state / (float)NUM_STATES, (u64)100 * max_current_state / (float)NUM_STATES, current_state, max_current_state, NUM_STATES);
    }
  }
}
