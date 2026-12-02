CC = gcc
CFLAGS = -O3 -march=native -std=c11 -Wall -Wextra -Wpedantic
LDFLAGS = -lm

all: jellyfish

jellyfish: jellyfish.c
	$(CC) $(CFLAGS) jellyfish.c -o jellyfish $(LDFLAGS)

bench: jellyfish
	./jellyfish --bench 300

clean:
	rm -f jellyfish

.PHONY: all bench clean
