CC ?= gcc
K ?= 9
CHECK ?= 1
STATUS_PRINTOUT ?= 30sec
DEPTH_BIN ?= 0
DEPTH_SAMPLE_STRIDE ?= $(if $(filter 2 3 4 5 6 7 8 9 10 11,$(K)),1,65536)
STATUS_DETAIL ?= 0
ALGO ?= optimized
# Explicit overrides e.g. EXTRA='-DPATH_MIN_DEGREE=3 -DPATH_FULL_HALL=1'
EXTRA ?=
ifeq ($(ALGO),legacy)
ALGO_FLAGS = -DPATH_COVERAGE=0 -DFAST_BLOCK_MATCH=0 -DFAST_DIRTY=0
else ifeq ($(ALGO),optimized)
ALGO_FLAGS =
else
$(error ALGO must be optimized or legacy)
endif
CFLAGS ?= -std=c11 -O3 -march=native -mtune=native -flto -fopenmp -DNDEBUG -Wall -Wextra -Wshadow -Wconversion -Wno-sign-conversion
DEFS = -DK=$(K) -DMOORE_CHECK_LEVEL=$(CHECK) -DSTATUS_PRINTOUT=\"$(STATUS_PRINTOUT)\" -DDEPTH_BIN_SIZE=$(DEPTH_BIN) -DDEPTH_SAMPLE_STRIDE=$(DEPTH_SAMPLE_STRIDE) -DSTATUS_DETAIL=$(STATUS_DETAIL) $(ALGO_FLAGS) $(EXTRA)
SRC = main.c moore_matrix.c
OUT ?= moore_k$(K)
LDLIBS ?= -lm
.PHONY: all fast checked paranoid clean FORCE
all: $(OUT)
# Rebuild when sources or actual compile options change, not on every make.
# Replace the output only after a successful link. Persistent runs pin a copy.
$(OUT): $(SRC) moore_matrix.h checkpoint.inc snapshot.inc conflict_experiment.inc branch_experiment.inc deep_symmetry.inc FORCE
	@set -e; out='$(OUT)'; flags="$$out.build-flags"; \
	  printf '%s\n' '$(CC) $(CFLAGS) $(DEFS) $(SRC) $(LDLIBS)' > "$$flags.tmp"; \
	  rebuild=0; test -x "$$out" && cmp -s "$$flags" "$$flags.tmp" || rebuild=1; \
	  for f in $(SRC) moore_matrix.h checkpoint.inc snapshot.inc conflict_experiment.inc branch_experiment.inc deep_symmetry.inc; do \
	    if test "$$f" -nt "$$out"; then rebuild=1; fi; \
	  done; \
	  if test "$$rebuild" = 1; then \
	    echo 'Building $(OUT) (K=$(K), CHECK=$(CHECK), STATUS=$(STATUS_PRINTOUT))'; \
	    $(CC) $(CFLAGS) $(DEFS) $(SRC) -o "$$out.new" $(LDLIBS); \
	    mv -f "$$out.new" "$$out"; mv -f "$$flags.tmp" "$$flags"; \
	  else rm -f "$$flags.tmp"; echo "$(OUT) is up to date"; fi
fast:
	$(MAKE) K=$(K) CHECK=0 OUT=$(OUT) all
checked:
	$(MAKE) K=$(K) CHECK=1 OUT=$(OUT) all
paranoid:
	$(MAKE) K=$(K) CHECK=2 OUT=$(OUT) EXTRA='$(EXTRA) -DMOORE_AUDIT_INTERVAL=65536 -DMOORE_REGIN_SAMPLE_MASK=1023' all
clean:
	rm -f $(OUT) $(OUT).build-flags $(OUT).build-flags.tmp $(OUT).new
.PHONY: test test-filters
test:
	python3 regression.py
test-filters:
	$(CC) -std=c11 -O2 -fopenmp -DNDEBUG -DK=9 test_filters.c -o moore_filter_test9 $(LDLIBS)
	./moore_filter_test9
	$(CC) -std=c11 -O2 -fopenmp -DNDEBUG -DK=10 test_filters.c -o moore_filter_test10 $(LDLIBS)
	./moore_filter_test10

# Creates a new directory; refuses to overwrite an existing test run.
CHECKPOINT_TEST_DIR ?= checkpoint_test
.PHONY: test-checkpoints
test-checkpoints:
	python3 checkpoint_tests.py --output $(CHECKPOINT_TEST_DIR)


# User-facing workflow. New runs compile and pin a solver; resumes use
# that run's pinned executable regardless of later builds in this directory.
RUN_DIR ?= run_k$(K)
THREADS ?=
JOBS ?=
SHUFFLE ?= 57
CHECKPOINT_SECONDS ?= 120
PILOT_SECONDS ?= 300
CORES ?=
TUNE_OUTPUT ?= moore_k$(K)_tuning.csv
TUNE_REPEATS ?= 3
RUN_ARGS = --directory "$(RUN_DIR)" $(if $(THREADS),--threads $(THREADS)) $(if $(JOBS),--target $(JOBS)) --shuffle $(SHUFFLE) --checkpoint-seconds $(CHECKPOINT_SECONDS)
.PHONY: run resume audit pilot tune profile
run:
	@set -e; if test -x "$(RUN_DIR)/solver"; then b="$(RUN_DIR)/solver"; echo "Using pinned solver $$b"; \
	  else $(MAKE) all; b="$(OUT)"; fi; \
	  exec python3 run.py --binary "$$b" $(RUN_ARGS)
resume: run
audit:
	@test -f "$(RUN_DIR)/config.json" || { echo "No run configuration in $(RUN_DIR)"; exit 2; }
	@python3 run.py $(RUN_ARGS) --audit
pilot:
	@set -e; if test -x "$(RUN_DIR)/solver"; then b="$(RUN_DIR)/solver"; echo "Using pinned solver $$b"; \
	  else $(MAKE) all; b="$(OUT)"; fi; \
	  rc=0; timeout --signal=INT --preserve-status "$(PILOT_SECONDS)s" \
	    python3 run.py --binary "$$b" $(RUN_ARGS) || rc=$$?; \
	  if test "$$rc" = 130; then echo "Timed pilot stopped; check the PAUSED acknowledgement above."; else exit "$$rc"; fi
tune: all
	@if test "$(K)" != 8 && test "$(K)" != 9; then echo "Use K=8 or K=9 for full tuning; use make pilot for K=10."; exit 2; fi
	python3 tune.py --binary "$(OUT)" $(if $(CORES),--cores $(CORES)) --output "$(TUNE_OUTPUT)" --repeats $(TUNE_REPEATS)
profile: tune

GRACEFUL_TEST_DIR ?= graceful_test
.PHONY: test-graceful
test-graceful:
	python3 graceful_tests.py --output "$(GRACEFUL_TEST_DIR)"

.PHONY: test-sumj
test-sumj:
	python3 sumj_regression.py

.PHONY: test-composed
test-composed:
	python3 composed_regression.py

# Runs exhaustive small-degree and fixed-subtree CHECK=2 regressions.
NEXT_ROUND_TEST_DIR ?= next_round_validation
.PHONY: test-next-round
test-next-round:
	python3 next_round_regression.py --output "$(NEXT_ROUND_TEST_DIR)" --probe10

# Machine-specific profile-guided optimization experiment. CHECK=1 retained.
# A separate directory holds training profiles, the PGO binary and raw results.
PGO_DIR ?= pgo_k$(K)
PGO_REPEATS ?= 3
PGO_THREADS ?= 4
.PHONY: pgo-local
pgo-local:
	python3 pgo_eval.py --output "$(PGO_DIR)" --k "$(K)" --threads "$(PGO_THREADS)" --repeats "$(PGO_REPEATS)" --extra="$(EXTRA)"
