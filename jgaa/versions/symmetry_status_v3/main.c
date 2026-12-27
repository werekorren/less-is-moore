#include "moore_matrix.h"
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#ifdef _OPENMP
#include <omp.h>
#endif

static double wall_now(void) {
#ifdef _OPENMP
    return omp_get_wtime();
#else
    struct timespec ts;
    timespec_get(&ts, TIME_UTC);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
#endif
}

int main(int argc, char **argv) {
    int threads = argc > 1 ? atoi(argv[1]) : 0;
    int target_jobs = argc > 2 ? atoi(argv[2]) : 0;
    if (argc > 2 && target_jobs > 0)
        fprintf(stderr, "Requested balanced frontier: %d jobs\n", target_jobs);

    moore_ng_initialize();
    printf("Searching degree %d Moore graph with balanced-frontier CSP solver + full residual-orbit symmetry...\n", K);
    double t0 = wall_now();
    int found = moore_ng_find_parallel(threads, target_jobs);
    double elapsed = wall_now() - t0;

    printf("nodes=%llu assignments=%llu\n",
           (unsigned long long)moore_ng_num_nodes(),
           (unsigned long long)moore_ng_num_assignments());
    if (!found) {
        printf("No graph found.\n");
    } else {
        printf("Found graph.\n");
        moore_ng_print_state();
        moore_ng_print_sage();
    }
    printf("Wall time: %.6f seconds\n", elapsed);
    return 0;
}
