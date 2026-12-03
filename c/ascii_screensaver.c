/*
 * Pure-ASCII Real-Time 60 FPS Screensaver (C23)
 *
 * Cycles seamlessly between:
 *   1. Bioluminescent Deep-Sea Jellyfish (translucent 3D Fresnel bell, oral arms, 14 beaded tentacles)
 *   2. 17-deg Tilted Blue Gargantua Black Hole (Keplerian disk, lensed arches, directional photon ring)
 *
 * Connected by a smooth 60 FPS radial stardust cross-dissolve.
 * Features:
 *   - 24-bit TrueColor ANSI output (\x1b[38;2;R;G;Bm)
 *   - True real-time 60 FPS (zero warmup, zero frame cache, infinite continuous motion)
 *   - Dirty-cell diffing (only sends cells that changed since the previous frame)
 *   - Instant clean exit on any keypress or SIGINT/SIGTERM
 *   - Live terminal resize support (SIGWINCH)
 */

#define _POSIX_C_SOURCE 200809L

#include <math.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/select.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#include "scenes.h"

static volatile sig_atomic_t g_stop = 0;
static volatile sig_atomic_t g_resized = 0;

static void on_signal(int sig) {
    if (sig == SIGWINCH) {
        g_resized = 1;
    } else {
        g_stop = 1;
    }
}

/* ============================================================================
 * Fast Dirty-Cell ANSI Encoder
 * ============================================================================ */

static inline char *append_uint(char *p, unsigned int v) {
    if (v >= 1000) {
        *p++ = (char)('0' + (v / 1000));
        v %= 1000;
        *p++ = (char)('0' + (v / 100));
        v %= 100;
        *p++ = (char)('0' + (v / 10));
        *p++ = (char)('0' + (v % 10));
    } else if (v >= 100) {
        *p++ = (char)('0' + (v / 100));
        v %= 100;
        *p++ = (char)('0' + (v / 10));
        *p++ = (char)('0' + (v % 10));
    } else if (v >= 10) {
        *p++ = (char)('0' + (v / 10));
        *p++ = (char)('0' + (v % 10));
    } else {
        *p++ = (char)('0' + v);
    }
    return p;
}

static inline char *append_cursor(char *p, int row1, int col1) {
    *p++ = '\x1b';
    *p++ = '[';
    p = append_uint(p, (unsigned int)row1);
    *p++ = ';';
    p = append_uint(p, (unsigned int)col1);
    *p++ = 'H';
    return p;
}

static inline char *append_fg_rgb(char *p, uint8_t r, uint8_t g, uint8_t b) {
    memcpy(p, "\x1b[38;2;", 7);
    p += 7;
    p = append_uint(p, r);
    *p++ = ';';
    p = append_uint(p, g);
    *p++ = ';';
    p = append_uint(p, b);
    *p++ = 'm';
    return p;
}

static inline bool cell_equal(Cell a, Cell b) {
    return memcmp(&a, &b, sizeof(Cell)) == 0;
}

static size_t encode_diff(const Cell *cur, const Cell *prev, int cols, int rows,
                          bool full_redraw, char *out, int *dirty_out) {
    char *p = out;
    int dirty = 0;
    int last_r = -1, last_g = -1, last_b = -1;
    int cur_row = -1, cur_col = -1;

    if (full_redraw) {
        memcpy(p, "\x1b[H", 3);
        p += 3;
        cur_row = 0;
        cur_col = 0;
    }

    for (int r = 0; r < rows; r++) {
        int base = r * cols;
        for (int c = 0; c < cols; c++) {
            Cell cell = cur[base + c];
            if (!full_redraw && cell_equal(cell, prev[base + c])) {
                continue;
            }
            dirty++;

            if (r != cur_row || c != cur_col) {
                p = append_cursor(p, r + 1, c + 1);
                cur_row = r;
                cur_col = c;
            }

            if (cell.ch == ' ') {
                *p++ = ' ';
            } else {
                if (cell.r != last_r || cell.g != last_g || cell.b != last_b) {
                    p = append_fg_rgb(p, cell.r, cell.g, cell.b);
                    last_r = cell.r;
                    last_g = cell.g;
                    last_b = cell.b;
                }
                *p++ = cell.ch;
            }
            cur_col++;
        }
    }

    if (dirty > 0) {
        memcpy(p, "\x1b[0m", 4);
        p += 4;
    }

    if (dirty_out) *dirty_out = dirty;
    return (size_t)(p - out);
}

/* ============================================================================
 * Terminal & Timing Helpers
 * ============================================================================ */

static double now_monotonic(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static void get_term_size(int *cols, int *rows) {
    struct winsize ws;
    if (ioctl(STDOUT_FILENO, TIOCGWINSZ, &ws) == 0 && ws.ws_col > 0 && ws.ws_row > 0) {
        *cols = ws.ws_col < 48 ? 48 : ws.ws_col;
        *rows = ws.ws_row < 18 ? 18 : ws.ws_row;
        if (ws.ws_xpixel > 0 && ws.ws_ypixel > 0) {
            double cw = (double)ws.ws_xpixel / (double)ws.ws_col;
            double ch = (double)ws.ws_ypixel / (double)ws.ws_row;
            double a = ch / cw;
            if (a >= 1.2 && a <= 3.5) g_aspect = a;
        }
    } else {
        *cols = 180;
        *rows = 68;
    }
}

static bool has_keypress(void) {
    fd_set rfds;
    FD_ZERO(&rfds);
    FD_SET(STDIN_FILENO, &rfds);
    struct timeval tv = {0, 0};
    if (select(STDIN_FILENO + 1, &rfds, NULL, NULL, &tv) > 0) {
        char buf[64];
        ssize_t n = read(STDIN_FILENO, buf, sizeof(buf));
        (void)n;
        return true;
    }
    return false;
}

static void write_all(int fd, const char *buf, size_t len) {
    size_t off = 0;
    while (off < len) {
        ssize_t w = write(fd, buf + off, len - off);
        if (w <= 0) break;
        off += (size_t)w;
    }
}

typedef struct {
    Cell *cur;
    Cell *prev;
    Cell *aux;
    float *lum;
    float *rmap;
    char *out;
    BhCache bh;
    EarthCache earth;
    GmsCache gms;
    int cols;
    int rows;
} Buffers;

static bool alloc_buffers(Buffers *b, int cols, int rows) {
    memset(b, 0, sizeof(*b));
    init_palettes();
    size_t total = (size_t)cols * (size_t)rows;
    b->cur = calloc(total, sizeof(Cell));
    b->prev = calloc(total, sizeof(Cell));
    b->aux = calloc(total, sizeof(Cell));
    b->lum = calloc(total, sizeof(float));
    b->rmap = calloc(total, sizeof(float));
    b->out = malloc(total * 24 + 128);
    b->cols = cols;
    b->rows = rows;
    if (!b->cur || !b->prev || !b->aux || !b->lum || !b->rmap || !b->out) {
        return false;
    }
    build_radial_map(b->rmap, cols, rows);
    build_blackhole_cache(&b->bh, cols, rows, 17.0, 0.21);
    build_earth_cache(&b->earth, cols, rows);
    build_gms_cache(&b->gms, cols, rows);
    return true;
}

static void free_buffers(Buffers *b) {
    free(b->cur);
    free(b->prev);
    free(b->aux);
    free(b->lum);
    free(b->rmap);
    free(b->out);
    free_blackhole_cache(&b->bh);
    free_earth_cache(&b->earth);
    free_gms_cache(&b->gms);
    memset(b, 0, sizeof(*b));
}

/* ============================================================================
 * Benchmark Mode
 * ============================================================================ */

static int run_benchmark(int frames, int cols, int rows) {
    double t_init0 = now_monotonic();
    Buffers b;
    if (!alloc_buffers(&b, cols, rows)) {
        fprintf(stderr, "Out of memory\n");
        return 1;
    }
    double init_ms = (now_monotonic() - t_init0) * 1000.0;

    const int total = cols * rows;
    const double dt = 1.0 / 60.0;
    const char *names[SCENE_COUNT] = {
        "Jellyfish", "Blue Black Hole", "Twin Koi",
        "Rotating Earth", "Moonlit Banner", "Biolum Fern",
        "GMS Emblem", "Amber Eye", "Dyson Swarm", "Lorenz Butterfly"
    };

    printf("C Screensaver Benchmark (%dx%d = %d cells, %d frames @ 60 FPS)\n",
           cols, rows, total, frames);
    printf("  One-time init   : %.2f ms (BH: %d px, Earth: %d px, GMS: %d px)\n",
           init_ms, b.bh.pixel_count, b.earth.pixel_count, b.gms.count);

    for (int sc = 0; sc < SCENE_COUNT; sc++) {
        double t_gen = 0.0, t_enc = 0.0;
        size_t bytes = 0;
        long long dirty_sum = 0;
        for (int f = 0; f < frames; f++) {
            double t0 = now_monotonic();
            generate_scene(sc, b.cur, b.lum, &b.bh, &b.earth, &b.gms, cols, rows, f * dt);
            double t1 = now_monotonic();
            int dirty = 0;
            size_t nb = encode_diff(b.cur, b.prev, cols, rows, f == 0, b.out, &dirty);
            double t2 = now_monotonic();
            t_gen += (t1 - t0);
            t_enc += (t2 - t1);
            bytes += nb;
            dirty_sum += dirty;
            Cell *tmp = b.prev; b.prev = b.cur; b.cur = tmp;
        }
        double ms_gen = (t_gen / frames) * 1000.0;
        double ms_enc = (t_enc / frames) * 1000.0;
        double ms_tot = ms_gen + ms_enc;
        double avg_kb = ((double)bytes / frames) / 1024.0;
        printf("  %-16s: %.2f ms math + %.2f ms diff = %.2f ms/frame (%.1f%% of 1 core), %.1f%% dirty, %.2f MB/s\n",
               names[sc], ms_gen, ms_enc, ms_tot, (ms_tot / 16.6667) * 100.0,
               100.0 * ((double)dirty_sum / ((double)frames * total)),
               (avg_kb * 60.0) / 1024.0);
    }

    /* Transition benchmark (60 frames) */
    int tf = 60;
    double t_tr = 0.0;
    size_t tr_bytes = 0;
    for (int f = 0; f < tf; f++) {
        double t0 = now_monotonic();
        generate_scene(SCENE_JELLYFISH, b.cur, b.lum, &b.bh, &b.earth, &b.gms, cols, rows, f * dt);
        generate_scene(SCENE_BLACKHOLE, b.aux, b.lum, &b.bh, &b.earth, &b.gms, cols, rows, f * dt);
        blend_transition(b.cur, b.cur, b.aux, b.rmap, total, (double)f / (tf - 1));
        size_t nb = encode_diff(b.cur, b.prev, cols, rows, f == 0, b.out, NULL);
        double t1 = now_monotonic();
        t_tr += (t1 - t0);
        tr_bytes += nb;
        Cell *tmp = b.prev; b.prev = b.cur; b.cur = tmp;
    }
    double ms_tr = (t_tr / tf) * 1000.0;
    printf("  %-16s: %.2f ms/frame (%.1f%% of 1 core), %.2f MB/s\n",
           "Transition", ms_tr, (ms_tr / 16.6667) * 100.0,
           (((double)tr_bytes / tf) * 60.0) / (1024.0 * 1024.0));

    struct rusage ru;
    getrusage(RUSAGE_SELF, &ru);
    printf("  Peak RSS        : %.2f MB\n", (double)ru.ru_maxrss / 1024.0);

    free_buffers(&b);
    return 0;
}

/* ============================================================================
 * Main Loop
 * ============================================================================ */

int main(int argc, char **argv) {
    double target_fps = 60.0;
    double hold_seconds = 14.0;
    double transition_seconds = 1.25;
    double duration = 0.0;
    int forced_scene = -1; /* -1 = cycle both */
    int bench_frames = 0;
    int bench_cols = 460;
    int bench_rows = 125;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--fps") == 0 && i + 1 < argc) {
            target_fps = clampd(atof(argv[++i]), 5.0, 144.0);
        } else if (strcmp(argv[i], "--hold") == 0 && i + 1 < argc) {
            hold_seconds = clampd(atof(argv[++i]), 2.0, 3600.0);
        } else if (strcmp(argv[i], "--transition") == 0 && i + 1 < argc) {
            transition_seconds = clampd(atof(argv[++i]), 0.2, 10.0);
        } else if (strcmp(argv[i], "--duration") == 0 && i + 1 < argc) {
            duration = atof(argv[++i]);
        } else if (strcmp(argv[i], "--scene") == 0 && i + 1 < argc) {
            const char *s = argv[++i];
            if (strcmp(s, "jellyfish") == 0) forced_scene = SCENE_JELLYFISH;
            else if (strcmp(s, "blackhole") == 0) forced_scene = SCENE_BLACKHOLE;
            else if (strcmp(s, "koi") == 0) forced_scene = SCENE_KOI;
            else if (strcmp(s, "earth") == 0) forced_scene = SCENE_EARTH;
            else if (strcmp(s, "bonsai") == 0 || strcmp(s, "sakura") == 0 || strcmp(s, "banner") == 0) forced_scene = SCENE_BONSAI;
            else if (strcmp(s, "fern") == 0) forced_scene = SCENE_FERN;
            else if (strcmp(s, "gms") == 0) forced_scene = SCENE_GMS;
            else if (strcmp(s, "eye") == 0) forced_scene = SCENE_EYE;
            else if (strcmp(s, "dyson") == 0) forced_scene = SCENE_DYSON;
            else if (strcmp(s, "lorenz") == 0 || strcmp(s, "butterfly") == 0) forced_scene = SCENE_LORENZ;
            else forced_scene = -1;
        } else if (strcmp(argv[i], "--bench") == 0 && i + 1 < argc) {
            bench_frames = atoi(argv[++i]);
            if (i + 2 < argc && argv[i + 1][0] != '-' && argv[i + 2][0] != '-') {
                bench_cols = atoi(argv[++i]);
                bench_rows = atoi(argv[++i]);
            }
        }
    }

    if (bench_frames > 0) {
        return run_benchmark(bench_frames, bench_cols, bench_rows);
    }

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_signal;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGWINCH, &sa, NULL);

    bool is_tty = isatty(STDIN_FILENO);
    struct termios old_termios;
    if (is_tty) {
        tcgetattr(STDIN_FILENO, &old_termios);
        struct termios raw = old_termios;
        raw.c_iflag &= (tcflag_t)~(IGNBRK | BRKINT | PARMRK | ISTRIP | INLCR | IGNCR | ICRNL | IXON);
        raw.c_oflag &= (tcflag_t)~OPOST;
        raw.c_lflag &= (tcflag_t)~(ECHO | ECHONL | ICANON | ISIG | IEXTEN);
        raw.c_cflag &= (tcflag_t)~(CSIZE | PARENB);
        raw.c_cflag |= CS8;
        raw.c_cc[VMIN] = 0;
        raw.c_cc[VTIME] = 0;
        tcsetattr(STDIN_FILENO, TCSANOW, &raw);
    }

    const char init_seq[] = "\x1b]11;rgb:00/00/00\x07\x1b[?1049h\x1b[?25l\x1b[2J";
    write_all(STDOUT_FILENO, init_seq, sizeof(init_seq) - 1);

    int cols = 0, rows = 0;
    get_term_size(&cols, &rows);
    Buffers b;
    if (!alloc_buffers(&b, cols, rows)) {
        return 1;
    }

    srand((unsigned int)(time(NULL) ^ getpid()));
    int cur_scene = (forced_scene >= 0) ? forced_scene : (rand() % SCENE_COUNT);
    int next_scene = (cur_scene + 1) % SCENE_COUNT;
    bool in_transition = false;
    double hold_elapsed = 0.0;
    double trans_elapsed = 0.0;
    bool full_redraw = true;

    const double target_dt = 1.0 / target_fps;
    const double start_time = now_monotonic();
    double last_time = start_time;

    while (!g_stop) {
        double frame_start = now_monotonic();
        double dt = frame_start - last_time;
        if (dt < 0.001) dt = 0.001;
        if (dt > 0.05) dt = 0.05;
        last_time = frame_start;

        double elapsed = frame_start - start_time;
        if (duration > 0.0 && elapsed >= duration) break;
        if (is_tty && has_keypress()) break;

        if (g_resized) {
            g_resized = 0;
            int nc = 0, nr = 0;
            get_term_size(&nc, &nr);
            if (nc != b.cols || nr != b.rows) {
                free_buffers(&b);
                if (!alloc_buffers(&b, nc, nr)) break;
                const char clr[] = "\x1b[2J";
                write_all(STDOUT_FILENO, clr, sizeof(clr) - 1);
                full_redraw = true;
            }
        }

        if (!in_transition) {
            generate_scene(cur_scene, b.cur, b.lum, &b.bh, &b.earth, &b.gms, b.cols, b.rows, elapsed);
            hold_elapsed += dt;
            if (forced_scene < 0 && hold_elapsed >= hold_seconds) {
                in_transition = true;
                trans_elapsed = 0.0;
                next_scene = (cur_scene + 1) % SCENE_COUNT;
            }
        } else {
            trans_elapsed += dt;
            double progress = trans_elapsed / transition_seconds;
            if (progress > 1.0) progress = 1.0;

            generate_scene(cur_scene, b.cur, b.lum, &b.bh, &b.earth, &b.gms, b.cols, b.rows, elapsed);
            generate_scene(next_scene, b.aux, b.lum, &b.bh, &b.earth, &b.gms, b.cols, b.rows, elapsed);
            blend_transition(b.cur, b.cur, b.aux, b.rmap, b.cols * b.rows, progress);

            if (progress >= 1.0) {
                cur_scene = next_scene;
                in_transition = false;
                hold_elapsed = 0.0;
            }
        }

        size_t nbytes = encode_diff(b.cur, b.prev, b.cols, b.rows, full_redraw, b.out, NULL);
        if (nbytes > 0) {
            write_all(STDOUT_FILENO, b.out, nbytes);
        }
        full_redraw = false;

        Cell *tmp = b.prev;
        b.prev = b.cur;
        b.cur = tmp;

        double frame_end = now_monotonic();
        double sleep_s = target_dt - (frame_end - frame_start);
        if (sleep_s > 0.0005) {
            struct timespec req;
            req.tv_sec = (time_t)sleep_s;
            req.tv_nsec = (long)((sleep_s - (double)req.tv_sec) * 1e9);
            nanosleep(&req, NULL);
        }
    }

    const char cleanup_seq[] = "\x1b[0m\x1b[?25h\x1b[?1049l";
    write_all(STDOUT_FILENO, cleanup_seq, sizeof(cleanup_seq) - 1);
    if (is_tty) {
        tcsetattr(STDIN_FILENO, TCSADRAIN, &old_termios);
    }

    free_buffers(&b);
    return 0;
}
