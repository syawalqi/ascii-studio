CC = gcc
CFLAGS = -O3 -march=native -std=c11 -Wall -Wextra -Wpedantic
LDFLAGS = -lm

all: ascii-screensaver jellyfish

ascii-screensaver: ascii_screensaver.c
	$(CC) $(CFLAGS) ascii_screensaver.c -o ascii-screensaver $(LDFLAGS)

jellyfish: jellyfish.c
	$(CC) $(CFLAGS) jellyfish.c -o jellyfish $(LDFLAGS)

bench: ascii-screensaver
	./ascii-screensaver --bench 180 460 125

clean:
	rm -f ascii-screensaver jellyfish

.PHONY: all bench clean
