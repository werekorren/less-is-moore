#ifndef MOORE_MATRIX_H
#define MOORE_MATRIX_H

#define K 8

#define N ((K)*(K) + 1)

#if (K>63)
#error "There are no Moore graphs of this size."
#endif

/*
 * Consider a Moore graph of degree K.
 * Choose one root vertex to hang the graph in.
 * You can think of the root vertex as being at level 0.
 * The root vertex is adjacent to K other vertices, at level 1.
 * So there are K level 1 vertices.
 * Each of those K vertices are adjacent to K-1 (unique) vertices at level 2.
 * That is, we can partition all level 2 vertices into K disjoint groups (vertex sets), each group containing K-1 vertices,
 * such that each level 1 vertex connects to all vertices in one level 2 group.
 * So there are K*(K-1) level 2 vertices.
 * There are no other vertices, the total number of vertices in a Moore graph is 1 + K + K*(K - 1) = K^2 + 1.
 *
 * The level 0 and level 1 vertices are not so interesting - they are already fully accounted for in terms of edges.
 * But consider the K vertex groups at level 2.
 * Each vertex in a vertex set must connect to K-1 other vertices.
 * Level 0 and level 1 vertices are barred, so they must connect to other level 2 vertices.
 * We can immediately see that
 * - there can be no edge between two vertices in the same (level 2) group
 *   - (or that edge would form a triangle),
 * - each vertex must sport an edge to precisely one vertex in each other group
 *   - (or those two edges will form a quadrangle together with the (common) parent of the adjacent vertices).
 *
 * It can actually be seen that the adjacencies between the vertices in (any) two level 2 vertex groups form a
 * doubly stochastic (K - 1)x(K - 1) matrix (since quadrangles will form if the corresponding edges are "re-used" in more than one submatrix).
 *
 */

/* This storage structure is used to keep track of which edges that may be added without creating short loops (state invariant: no tri- or quadrangles). */
typedef struct {
  int v[N][N];
} ViabilityMatrix;

typedef struct {
  int m[K][K][K-1]; // storing the index 0..K-1 of the current entry of each submatrix row (-1 = no index chosen yet)
} MooreMatrixState;

void initialize(void); /* initialize search state (sets entries that can be trivially deduced) */
int find_moore_matrix(void); /* search for the Moore matrix of degree K (0 = does not exist, 1 = found it) */
void vm_state_print(void); /* print current viability matrix state */
void mm_state_print(void); /* print current moore matrix state */
void state_print(void); /* print both vm and mm state */
void print_mm_state_in_sage_format(void); /* output mm state in sage format */

#endif
