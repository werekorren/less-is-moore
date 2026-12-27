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
    if(getenv("MOORE_SNAPSHOT_DIR") && getenv("MOORE_COMPLETION_DIR"))
        moore_install_pause_handlers();
    setvbuf(stdout,NULL,_IOLBF,0);
    if(getenv("MOORE_FRONTIER_MANIFEST")) fputs("MOORE_PAUSE_PROTOCOL=1\n",stderr);
    int threads = argc > 1 ? atoi(argv[1]) : 0;
    int target_jobs = argc > 2 ? atoi(argv[2]) : 0;
    if (argc > 2 && target_jobs > 0)
        fprintf(stderr, "Requested balanced frontier: %d jobs\n", target_jobs);

    moore_ng_initialize();
    printf("Searching degree %d Moore graph with balanced-frontier CSP solver%s...\n", K, PATH_COVERAGE?" + exact path propagation":"");
    double t0 = wall_now();
    int found = moore_ng_find_parallel(threads, target_jobs);
    double elapsed = wall_now() - t0;
    if(found==3) return 0; /* manifest-only request */

    printf("nodes=%llu assignments=%llu\n",
           (unsigned long long)moore_ng_num_nodes(),
           (unsigned long long)moore_ng_num_assignments());
    if(found==4) {
        printf("Search paused safely; frontier not exhausted.\nWall time: %.6f seconds\n",elapsed);
        return 130;
    }
    if (!found) {
        printf("%s\n",getenv("MOORE_JOB_INDEX")?"Selected subtree exhausted; no global conclusion.":"No graph found.");
    } else {
        if(!moore_ng_verify_solution()) {
            fputs("ERROR: independent solution verification failed\n",stderr);
            return 2;
        }
        printf("Found graph.\n");
        moore_ng_print_state();
        moore_ng_print_sage();
    }
    printf("Wall time: %.6f seconds\n", elapsed);
    return 0;
}
