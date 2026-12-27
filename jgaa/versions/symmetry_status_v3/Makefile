CC ?= gcc
K ?= 9
CHECK ?= 1
STATUS_PRINTOUT ?= 1d
DEPTH_BIN ?= 0
DEPTH_SAMPLE_STRIDE ?= 65536
STATUS_DETAIL ?= 0
CFLAGS = -std=c11 -O3 -march=native -mtune=native -flto -fopenmp -DNDEBUG \
         -Wall -Wextra -Wshadow -Wconversion -Wno-sign-conversion \
         -DK=$(K) -DMOORE_CHECK_LEVEL=$(CHECK) -DSTATUS_PRINTOUT=\"$(STATUS_PRINTOUT)\" \
         -DDEPTH_BIN_SIZE=$(DEPTH_BIN) -DDEPTH_SAMPLE_STRIDE=$(DEPTH_SAMPLE_STRIDE) -DSTATUS_DETAIL=$(STATUS_DETAIL)
SRC = main.c moore_matrix.c
OUT = moore_k$(K)
LDLIBS ?= -lm

all: $(OUT)

$(OUT): $(SRC) moore_matrix.h
	$(CC) $(CFLAGS) $(SRC) -o $(OUT) $(LDLIBS)

fast:
	$(MAKE) K=$(K) CHECK=0 all

checked:
	$(MAKE) K=$(K) CHECK=1 all

paranoid:
	$(CC) $(filter-out -DMOORE_CHECK_LEVEL=%,$(CFLAGS)) -DMOORE_CHECK_LEVEL=2 -DMOORE_AUDIT_INTERVAL='(1ULL<<16)' \
	      -DMOORE_REGIN_SAMPLE_MASK=1023 $(SRC) -o $(OUT) $(LDLIBS)

clean:
	rm -f moore_k*
