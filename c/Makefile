CC = gcc
CFLAGS = -O3 -march=native -std=c23 -Wall -Wextra -Wpedantic
LDFLAGS = -lm

GL_CFLAGS := $(shell pkg-config --cflags sdl2 freetype2 glesv2)
GL_LDFLAGS := $(shell pkg-config --libs sdl2 freetype2 glesv2) -lm

all: ascii-screensaver ascii-screensaver-gl jellyfish

ascii-screensaver: ascii_screensaver.c scenes.h
	$(CC) $(CFLAGS) ascii_screensaver.c -o ascii-screensaver $(LDFLAGS)

ascii-screensaver-gl: ascii_screensaver_gl.c scenes.h
	$(CC) $(CFLAGS) $(GL_CFLAGS) ascii_screensaver_gl.c -o ascii-screensaver-gl $(GL_LDFLAGS)

jellyfish: jellyfish.c
	$(CC) $(CFLAGS) jellyfish.c -o jellyfish $(LDFLAGS)

bench: ascii-screensaver
	./ascii-screensaver --bench 180 460 125

clean:
	rm -f ascii-screensaver ascii-screensaver-gl jellyfish

.PHONY: all bench clean
