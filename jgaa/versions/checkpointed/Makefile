CC ?= gcc
K ?= 9
CHECK ?= 1
STATUS_PRINTOUT ?= 1d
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
# Rebuild even if only compile-time options changed.
$(OUT): $(SRC) moore_matrix.h checkpoint.inc snapshot.inc FORCE
	$(CC) $(CFLAGS) $(DEFS) $(SRC) -o $(OUT) $(LDLIBS)
fast:
	$(MAKE) K=$(K) CHECK=0 OUT=$(OUT) all
checked:
	$(MAKE) K=$(K) CHECK=1 OUT=$(OUT) all
paranoid:
	$(MAKE) K=$(K) CHECK=2 OUT=$(OUT) EXTRA='$(EXTRA) -DMOORE_AUDIT_INTERVAL=65536 -DMOORE_REGIN_SAMPLE_MASK=1023' all
clean:
	rm -f $(OUT)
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
