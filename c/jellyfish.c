/*
 * Bioluminescent Deep-Sea Jellyfish — Real-Time 60 FPS Pure-ASCII C Renderer
 *
 * Faithful C11 port of ../jellyfish.py with:
 *   - 24-bit TrueColor ANSI output (\x1b[38;2;R;G;Bm)
 *   - True real-time 60 FPS (no frame cache, no warmup delay, infinite motion)
 *   - Dirty-cell diffing (only sends cells that changed since the previous frame)
 *   - Single-write output buffer per frame (zero flicker, minimal syscalls)
 *
 * Build:
 *   gcc -O3 -march=native -Wall -Wextra jellyfish.c -lm -o jellyfish
 *
 * Usage:
 *   ./jellyfish                 # Live 60 FPS fullscreen (any key exits)
 *   ./jellyfish --fps 60        # Custom target FPS
 *   ./jellyfish --duration 5    # Auto-exit after 5 seconds
 *   ./jellyfish --bench 300     # Headless 220x80 benchmark (prints RSS & timing)
 */

#define _POSIX_C_SOURCE 200809L

#include <math.h>
#include <signal.h>
#include <stdbool.h>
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

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

typedef struct {
    uint8_t r;
    uint8_t g;
    uint8_t b;
} RGB;

typedef struct {
    char ch;
    uint8_t r;
    uint8_t g;
    uint8_t b;
} Cell;

static const char ORGANIC_RAMP[] = " .,:;!iltrfvxcnuoae8B$#@";
static const int RAMP_MAX = (int)(sizeof(ORGANIC_RAMP) - 2); /* 23 */

static const RGB CYAN_STOPS[6] = {
    {12, 32, 68},
    {18, 72, 132},
    {24, 138, 198},
    {52, 204, 242},
    {138, 240, 255},
    {234, 252, 255},
};

static const RGB VIOLET_STOPS[6] = {
    {36, 16, 68},
    {82, 28, 138},
    {148, 46, 206},
    {216, 76, 240},
    {255, 138, 246},
    {255, 224, 252},
};

static volatile sig_atomic_t g_stop = 0;
static volatile sig_atomic_t g_resized = 0;

static void on_signal(int sig) {
    if (sig == SIGWINCH) {
        g_resized = 1;
    } else {
        g_stop = 1;
    }
}

static inline double clampd(double v, double lo, double hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline RGB lerp_rgb(RGB a, RGB b, double t) {
    t = clampd(t, 0.0, 1.0);
    RGB out;
    out.r = (uint8_t)(a.r + (b.r - a.r) * t);
    out.g = (uint8_t)(a.g + (b.g - a.g) * t);
    out.b = (uint8_t)(a.b + (b.b - a.b) * t);
    return out;
}

static inline RGB sample_stops(const RGB stops[6], double u) {
    u = clampd(u, 0.0, 0.9999);
    double s = u * 5.0;
    int idx = (int)s;
    return lerp_rgb(stops[idx], stops[idx + 1], s - (double)idx);
}

static inline void plot_max(Cell *cells, float *lum_buf, int cols, int rows,
                            int c, int r, char ch, RGB rgb, float lum) {
    if ((unsigned)c < (unsigned)cols && (unsigned)r < (unsigned)rows) {
        int idx = r * cols + c;
        if (lum > lum_buf[idx]) {
            cells[idx].ch = ch;
            cells[idx].r = rgb.r;
            cells[idx].g = rgb.g;
            cells[idx].b = rgb.b;
            lum_buf[idx] = lum;
        }
    }
}

static void generate_jellyfish(Cell *cells, float *lum_buf, int cols, int rows,
                               double t, double tilt_deg) {
    int total = cols * rows;
    for (int i = 0; i < total; i++) {
        cells[i].ch = ' ';
        cells[i].r = 0;
        cells[i].g = 0;
        cells[i].b = 0;
        lum_buf[i] = 0.0f;
    }

    const double cx = cols * 0.50;
    const double cy = rows * 0.38;
    const double aspect = 1.65;
    double r1 = rows * 0.23;
    double r2 = (cols / aspect) * 0.145;
    const double bell_r = r1 < r2 ? r1 : r2;
    const double inv_r = 1.0 / (bell_r > 1.0 ? bell_r : 1.0);

    const double tilt_rad = tilt_deg * (M_PI / 180.0);
    const double cos_t = cos(tilt_rad);
    const double sin_t = sin(tilt_rad);

    const double pulse = 1.0 + 0.045 * sin(t);
    const double bell_rx = pulse;
    const double bell_ry = 0.78 / pulse;

    /* 1. Sparse deep-sea bioluminescent plankton motes & tiny bubbles. */
    for (int i = 0; i < 95; i++) {
        int px = (int)((((i * 137 + 19) % 997) / 997.0) * cols);
        int py = (int)((((i * 83 + 31) % 991) / 991.0) * rows);
        if ((unsigned)px >= (unsigned)cols || (unsigned)py >= (unsigned)rows) {
            continue;
        }
        double tw = 0.5 + 0.5 * sin(t + i * 0.9);
        if (tw < 0.35) {
            continue;
        }
        int idx = py * cols + px;
        char ch = (tw > 0.90) ? '*' : ((i % 11 == 0) ? 'o' : ((tw > 0.68) ? '+' : '.'));
        double b = 0.25 + 0.55 * tw;
        RGB base = (i % 3 != 0) ? (RGB){90, 225, 255} : (RGB){215, 115, 255};
        cells[idx].ch = ch;
        cells[idx].r = (uint8_t)(base.r * b);
        cells[idx].g = (uint8_t)(base.g * b);
        cells[idx].b = (uint8_t)(base.b * b);
        lum_buf[idx] = (float)(0.45 * b);
    }

    /* 2. Fourteen delicate flowing trailing tentacles with glowing beads. */
    const int num_tentacles = 14;
    for (int ti = 0; ti < num_tentacles; ti++) {
        double u_t = ((double)ti / (num_tentacles - 1)) * 2.0 - 1.0;
        double anchor_x = u_t * bell_rx * 0.92;
        double length = (2.25 - 0.55 * fabs(u_t)) + 0.25 * sin(ti * 2.3);
        double freq = 1.9 + (ti % 4) * 0.35;
        double phase = ti * 0.85;
        double amp = 0.16 + 0.12 * fabs(u_t);

        int steps = (int)(length * bell_r * 2.4);
        if (steps < 45) steps = 45;
        double inv_steps = 1.0 / (steps > 1 ? (steps - 1) : 1);

        for (int s = 0; s < steps; s++) {
            double frac = s * inv_steps;
            double ly = 0.06 + frac * length;
            double ang = frac * freq * M_PI - t + phase;
            double wave = sin(ang) * amp * (0.25 + 0.95 * frac)
                        + sin(frac * 5.2 - t * 2.0 + phase * 1.4) * 0.04 * frac;
            double lx = anchor_x * (1.0 - 0.14 * frac) + wave;

            double sx = cx + (lx * cos_t - ly * sin_t) * bell_r * aspect;
            double sy = cy + (lx * sin_t + ly * cos_t) * bell_r;
            int sc = (int)llround(sx);
            int sr = (int)llround(sy);

            double fade = pow(1.0 - frac, 1.15);
            bool is_bead = (s % 11 == 3) && frac > 0.08 && frac < 0.92;
            if (is_bead) {
                double lum = 0.55 + 0.45 * fade;
                if (lum > 1.0) lum = 1.0;
                RGB col = sample_stops((ti % 3 == 0) ? VIOLET_STOPS : CYAN_STOPS,
                                       lum + 0.15 > 1.0 ? 1.0 : lum + 0.15);
                plot_max(cells, lum_buf, cols, rows, sc, sr,
                         (lum > 0.72) ? '*' : 'o', col, (float)lum);
            } else {
                double lum = (0.22 + 0.50 * fade) * (0.75 + 0.25 * sin(frac * 12.0 - t * 2.0 + ti));
                if (lum < 0.08) continue;
                double slope = cos(ang);
                char ch = (slope < -0.35) ? '/' : ((slope > 0.35) ? '\\' : ((lum > 0.40) ? '|' : ':'));
                RGB col = sample_stops((ti % 2 == 0) ? CYAN_STOPS : VIOLET_STOPS, lum);
                plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)lum);
            }
        }
    }

    /* 3. Four lush undulating frilly oral arms. */
    const double arm_anchors[4] = {-0.34, -0.11, 0.12, 0.35};
    const double bell_r_aspect = bell_r * aspect;
    const double inv_bell_r_aspect = 1.0 / (bell_r_aspect > 1.0 ? bell_r_aspect : 1.0);

    for (int ai = 0; ai < 4; ai++) {
        double ax = arm_anchors[ai];
        double arm_len = (fabs(ax) < 0.2) ? 1.95 : 1.65;
        int steps = (int)(arm_len * bell_r * 2.6);
        if (steps < 55) steps = 55;
        double inv_steps = 1.0 / (steps > 1 ? (steps - 1) : 1);

        for (int s = 0; s < steps; s++) {
            double frac = s * inv_steps;
            double ly = 0.02 + frac * arm_len;
            double sway = sin(frac * 4.8 - t + ai * 1.35) * (0.14 + 0.20 * frac);
            double lx_center = ax * (1.0 - 0.18 * frac) + sway;
            double half_w = (0.13 + 0.05 * sin(frac * 14.0 - t * 2.0 + ai)) * (1.0 - frac * 0.72);
            int px_span = (int)llround(half_w * bell_r_aspect);
            if (px_span < 1) px_span = 1;
            double fade = pow(1.0 - frac * 0.78, 1.05);

            for (int dx_i = -px_span; dx_i <= px_span; dx_i++) {
                double u_w = (double)dx_i / (double)px_span;
                double lx = lx_center + (double)dx_i * inv_bell_r_aspect;
                double sx = cx + (lx * cos_t - ly * sin_t) * bell_r_aspect;
                double sy = cy + (lx * sin_t + ly * cos_t) * bell_r;
                int sc = (int)llround(sx);
                int sr = (int)llround(sy);

                double edge_boost = 0.65 + 0.35 * fabs(u_w);
                double lum = (0.35 + 0.60 * fade) * edge_boost;
                if (lum > 1.0) lum = 1.0;
                if (lum < 0.10) continue;

                int r_idx = (int)(lum * RAMP_MAX);
                if (r_idx < 1) r_idx = 1;
                if (r_idx > RAMP_MAX) r_idx = RAMP_MAX;
                char ch = ORGANIC_RAMP[r_idx];

                RGB c_vio = sample_stops(VIOLET_STOPS, lum);
                RGB c_cya = sample_stops(CYAN_STOPS, lum);
                double mix = frac * 0.85 + fabs(u_w) * 0.25;
                if (mix > 1.0) mix = 1.0;
                RGB col = lerp_rgb(c_vio, c_cya, mix);
                plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)lum);
            }
        }
    }

    /* 4. Translucent 3D bioluminescent umbrella bell (Fresnel rim + ribs + core). */
    const double inv_aspect = 1.0 / aspect;
    const double inv_bell_rx = 1.0 / bell_rx;
    const double inv_bell_ry = 1.0 / bell_ry;
    const double min_ly = -bell_ry * 1.06;
    const double max_lx = bell_rx * 1.08;

    for (int row = 0; row < rows; row++) {
        double dy = (row + 0.5) - cy;
        int row_off = row * cols;
        for (int col = 0; col < cols; col++) {
            double dx = ((col + 0.5) - cx) * inv_aspect;
            double lx = (dx * cos_t + dy * sin_t) * inv_r;
            double ly = (-dx * sin_t + dy * cos_t) * inv_r;

            if (ly < min_ly || ly > 0.28 || fabs(lx) > max_lx) {
                continue;
            }

            double nx = lx * inv_bell_rx;
            double edge_taper = 1.0 - nx * nx;
            if (edge_taper < 0.0) edge_taper = 0.0;
            double rim_y = 0.08 + 0.065 * cos(lx * 9.5) * edge_taper;
            if (ly > rim_y) {
                continue;
            }

            double ny = ly * inv_bell_ry;
            double dome_d = sqrt(nx * nx + (ny < 0.0 ? ny * ny : 0.0));
            if (dome_d > 1.0) {
                continue;
            }

            double z_sq = 1.0 - dome_d * dome_d;
            double z_surf = z_sq > 0.0 ? sqrt(z_sq) : 0.0;
            double fresnel = pow(1.0 - z_surf, 1.45);

            double rim_dist = fabs(ly - rim_y);
            double rim_glow = exp(-(rim_dist * 14.0) * (rim_dist * 14.0)) * 0.92;

            double rib_den = -ny + 0.35;
            if (rib_den < 0.08) rib_den = 0.08;
            double rib_ang = atan2(nx, rib_den);
            double rib_c = 0.5 + 0.5 * cos(rib_ang * 14.0);
            double ribs = (rib_c * rib_c * rib_c) * (0.28 + 0.45 * (1.0 - dome_d));

            double cx_core = nx * 1.45;
            double cy_core = (ny + 0.22) * 1.8;
            double core_d2 = cx_core * cx_core + cy_core * cy_core;
            double core_glow = exp(-core_d2 * 2.8) * 0.82;

            double lum = fresnel * 0.95;
            if (rim_glow > lum) lum = rim_glow;
            if (ribs + 0.18 > lum) lum = ribs + 0.18;
            if (core_glow > lum) lum = core_glow;
            if (lum > 1.0) lum = 1.0;
            if (lum < 0.12) {
                continue;
            }

            char ch;
            if (dome_d > 0.90 && ny < 0.05) {
                double tang = atan2(dx, -dy);
                double a_norm = fmod(fmod(tang, M_PI) + M_PI, M_PI);
                if (a_norm < 0.39 || a_norm >= 2.75) {
                    ch = '-';
                } else if (a_norm < 1.18) {
                    ch = '\\';
                } else if (a_norm < 1.96) {
                    ch = '|';
                } else {
                    ch = '/';
                }
            } else if (rim_glow > 0.65) {
                ch = (col % 2 == 0) ? '~' : '=';
            } else {
                int jitter = (col * 13 + row * 29) & 1;
                int r_idx = (int)(lum * RAMP_MAX) - jitter;
                if (r_idx < 1) r_idx = 1;
                if (r_idx > RAMP_MAX) r_idx = RAMP_MAX;
                ch = ORGANIC_RAMP[r_idx];
            }

            RGB c_cyan = sample_stops(CYAN_STOPS, lum);
            RGB c_vio = sample_stops(VIOLET_STOPS, lum + 0.1 > 1.0 ? 1.0 : lum + 0.1);
            double vio_mix = clampd(core_glow * 1.15 - fresnel * 0.45, 0.0, 1.0);
            RGB col_rgb = lerp_rgb(c_cyan, c_vio, vio_mix);

            int idx = row_off + col;
            cells[idx].ch = ch;
            cells[idx].r = col_rgb.r;
            cells[idx].g = col_rgb.g;
            cells[idx].b = col_rgb.b;
            lum_buf[idx] = (float)lum;
        }
    }
}

/* Fast integer-to-ASCII helper (avoids snprintf overhead inside hot loop). */
static inline char *append_uint(char *p, unsigned int v) {
    if (v >= 100) {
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
    if (a.ch != b.ch) return false;
    if (a.ch == ' ') return true;
    return a.r == b.r && a.g == b.g && a.b == b.b;
}

/*
 * Encode frame into ANSI escape codes using dirty-cell diffing.
 * Returns byte length written to `out`, and optionally stores dirty cell count.
 */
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

static int run_benchmark(int frames, int cols, int rows) {
    int total = cols * rows;
    Cell *cur = calloc((size_t)total, sizeof(Cell));
    Cell *prev = calloc((size_t)total, sizeof(Cell));
    float *lum = calloc((size_t)total, sizeof(float));
    /* Worst-case ~34 bytes per cell (cursor + fg RGB + char) + margin */
    char *out = malloc((size_t)total * 36 + 64);
    if (!cur || !prev || !lum || !out) {
        fprintf(stderr, "Out of memory\n");
        return 1;
    }

    const double omega = 2.0 * M_PI * (18.0 / 60.0); /* Matches Python 18/60 cycle speed */
    const double dt = 1.0 / 60.0;

    double t_gen_total = 0.0;
    double t_enc_total = 0.0;
    size_t total_bytes = 0;
    long long total_dirty = 0;

    for (int f = 0; f < frames; f++) {
        double phase = f * dt * omega;
        double t0 = now_monotonic();
        generate_jellyfish(cur, lum, cols, rows, phase, -13.0);
        double t1 = now_monotonic();
        int dirty = 0;
        size_t nbytes = encode_diff(cur, prev, cols, rows, f == 0, out, &dirty);
        double t2 = now_monotonic();

        t_gen_total += (t1 - t0);
        t_enc_total += (t2 - t1);
        total_bytes += nbytes;
        total_dirty += dirty;

        Cell *tmp = prev;
        prev = cur;
        cur = tmp;
    }

    struct rusage ru;
    getrusage(RUSAGE_SELF, &ru);

    double avg_gen_ms = (t_gen_total / frames) * 1000.0;
    double avg_enc_ms = (t_enc_total / frames) * 1000.0;
    double avg_total_ms = avg_gen_ms + avg_enc_ms;
    double avg_bytes = (double)total_bytes / frames;
    double avg_dirty_pct = 100.0 * ((double)total_dirty / ((double)frames * total));

    printf("C Jellyfish Benchmark (%dx%d = %d cells, %d frames @ 60 FPS)\n",
           cols, rows, total, frames);
    printf("  Render math : %.3f ms/frame\n", avg_gen_ms);
    printf("  Diff encode : %.3f ms/frame\n", avg_enc_ms);
    printf("  Total CPU   : %.3f ms/frame (%.1f%% of 1 core @ 60 FPS)\n",
           avg_total_ms, (avg_total_ms / 16.6667) * 100.0);
    printf("  Dirty cells : %.1f%% of screen changed per frame\n", avg_dirty_pct);
    printf("  ANSI output : %.1f KB/frame (%.2f MB/s @ 60 FPS)\n",
           avg_bytes / 1024.0, (avg_bytes * 60.0) / (1024.0 * 1024.0));
    printf("  Peak RSS    : %.2f MB\n", (double)ru.ru_maxrss / 1024.0);

    free(cur);
    free(prev);
    free(lum);
    free(out);
    return 0;
}

int main(int argc, char **argv) {
    double target_fps = 60.0;
    double duration = 0.0;
    int bench_frames = 0;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--fps") == 0 && i + 1 < argc) {
            target_fps = atof(argv[++i]);
            if (target_fps < 5.0) target_fps = 5.0;
            if (target_fps > 144.0) target_fps = 144.0;
        } else if (strcmp(argv[i], "--duration") == 0 && i + 1 < argc) {
            duration = atof(argv[++i]);
        } else if (strcmp(argv[i], "--bench") == 0 && i + 1 < argc) {
            bench_frames = atoi(argv[++i]);
        }
    }

    if (bench_frames > 0) {
        return run_benchmark(bench_frames, 220, 80);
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

    /* Pure black background, alternate screen buffer, hide cursor, clear. */
    const char init_seq[] = "\x1b]11;rgb:00/00/00\x07\x1b[?1049h\x1b[?25l\x1b[2J";
    write_all(STDOUT_FILENO, init_seq, sizeof(init_seq) - 1);

    int cols = 0, rows = 0;
    get_term_size(&cols, &rows);
    int total = cols * rows;

    Cell *cur = calloc((size_t)total, sizeof(Cell));
    Cell *prev = calloc((size_t)total, sizeof(Cell));
    float *lum = calloc((size_t)total, sizeof(float));
    char *out = malloc((size_t)total * 36 + 64);

    bool full_redraw = true;
    const double target_dt = 1.0 / target_fps;
    const double omega = 2.0 * M_PI * (18.0 / 60.0);
    const double start_time = now_monotonic();

    while (!g_stop) {
        double frame_start = now_monotonic();
        double elapsed = frame_start - start_time;
        if (duration > 0.0 && elapsed >= duration) {
            break;
        }
        if (is_tty && has_keypress()) {
            break;
        }

        if (g_resized) {
            g_resized = 0;
            int nc = 0, nr = 0;
            get_term_size(&nc, &nr);
            if (nc != cols || nr != rows) {
                cols = nc;
                rows = nr;
                total = cols * rows;
                free(cur);
                free(prev);
                free(lum);
                free(out);
                cur = calloc((size_t)total, sizeof(Cell));
                prev = calloc((size_t)total, sizeof(Cell));
                lum = calloc((size_t)total, sizeof(float));
                out = malloc((size_t)total * 36 + 64);
                const char clr[] = "\x1b[2J";
                write_all(STDOUT_FILENO, clr, sizeof(clr) - 1);
                full_redraw = true;
            }
        }

        generate_jellyfish(cur, lum, cols, rows, elapsed * omega, -13.0);
        size_t nbytes = encode_diff(cur, prev, cols, rows, full_redraw, out, NULL);
        if (nbytes > 0) {
            write_all(STDOUT_FILENO, out, nbytes);
        }
        full_redraw = false;

        Cell *tmp = prev;
        prev = cur;
        cur = tmp;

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

    free(cur);
    free(prev);
    free(lum);
    free(out);
    return 0;
}
