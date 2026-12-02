/*
 * Pure-ASCII Real-Time 60 FPS Screensaver (C11)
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

enum SceneId {
    SCENE_JELLYFISH = 0,
    SCENE_BLACKHOLE = 1,
    SCENE_KOI = 2,
    SCENE_ROSE = 3,
    SCENE_COUNT = 4
};

/* Jellyfish organic ramp & palettes */
static const char JF_RAMP[] = " .,:;!iltrfvxcnuoae8B$#@";
static const int JF_RAMP_MAX = (int)(sizeof(JF_RAMP) - 2); /* 23 */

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

/* Black hole organic ramp & Blue Quasar palette */
static const char BH_RAMP[] = ".:;!litrfvxcznuoae8B$#@Q";
static const int BH_RAMP_MAX = (int)(sizeof(BH_RAMP) - 2); /* 23 */

static const RGB BLUE_QUASAR_STOPS[7] = {
    {12, 24, 68},
    {18, 48, 128},
    {24, 88, 188},
    {36, 148, 232},
    {74, 206, 252},
    {156, 238, 255},
    {238, 252, 255},
};

/* Twin Koi palettes: Sun Koi (ember-gold-ivory + ruby markings) & Moon Koi (cyan-frost + violet) */
static const RGB KOI_GOLD_STOPS[6] = {
    {62, 18, 8},
    {138, 46, 14},
    {214, 98, 22},
    {248, 162, 42},
    {255, 214, 118},
    {255, 246, 214},
};

static const RGB KOI_RUBY_STOPS[6] = {
    {58, 10, 18},
    {124, 20, 32},
    {196, 36, 48},
    {242, 68, 62},
    {255, 134, 96},
    {255, 220, 198},
};

static const RGB KOI_RIPPLE_STOPS[6] = {
    {10, 24, 48},
    {16, 48, 88},
    {26, 86, 138},
    {48, 144, 196},
    {102, 204, 238},
    {196, 242, 255},
};

/* Spinning 3D Rose palettes: deep velvet crimson (no pink!) + natural botanical forest green */
static const RGB ROSE_PETAL_STOPS[6] = {
    {24, 2, 4},
    {66, 5, 8},
    {122, 9, 13},
    {178, 14, 18},
    {224, 22, 24},
    {250, 52, 42},
};

static const RGB ROSE_STEM_STOPS[6] = {
    {8, 18, 6},
    {16, 36, 12},
    {28, 62, 18},
    {44, 92, 26},
    {68, 124, 38},
    {104, 158, 56},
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

static inline RGB sample_stops(const RGB *stops, int count, double u) {
    u = clampd(u, 0.0, 0.9999);
    double s = u * (double)(count - 1);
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

static inline void clear_grid(Cell *cells, float *lum_buf, int total) {
    for (int i = 0; i < total; i++) {
        cells[i].ch = ' ';
        cells[i].r = 0;
        cells[i].g = 0;
        cells[i].b = 0;
        lum_buf[i] = 0.0f;
    }
}

/* ============================================================================
 * Scene 1: Bioluminescent Deep-Sea Jellyfish
 * ============================================================================ */

static void generate_jellyfish(Cell *cells, float *lum_buf, int cols, int rows,
                               double t, double tilt_deg) {
    clear_grid(cells, lum_buf, cols * rows);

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

    /* 1. Sparse deep-sea bioluminescent plankton motes. */
    for (int i = 0; i < 95; i++) {
        int px = (int)((((i * 137 + 19) % 997) / 997.0) * cols);
        int py = (int)((((i * 83 + 31) % 991) / 991.0) * rows);
        if ((unsigned)px >= (unsigned)cols || (unsigned)py >= (unsigned)rows) continue;
        double tw = 0.5 + 0.5 * sin(t + i * 0.9);
        if (tw < 0.35) continue;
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
                RGB col = sample_stops((ti % 3 == 0) ? VIOLET_STOPS : CYAN_STOPS, 6,
                                       lum + 0.15 > 1.0 ? 1.0 : lum + 0.15);
                plot_max(cells, lum_buf, cols, rows, sc, sr,
                         (lum > 0.72) ? '*' : 'o', col, (float)lum);
            } else {
                double lum = (0.22 + 0.50 * fade) * (0.75 + 0.25 * sin(frac * 12.0 - t * 2.0 + ti));
                if (lum < 0.08) continue;
                double slope = cos(ang);
                char ch = (slope < -0.35) ? '/' : ((slope > 0.35) ? '\\' : ((lum > 0.40) ? '|' : ':'));
                RGB col = sample_stops((ti % 2 == 0) ? CYAN_STOPS : VIOLET_STOPS, 6, lum);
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

                int r_idx = (int)(lum * JF_RAMP_MAX);
                if (r_idx < 1) r_idx = 1;
                if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
                char ch = JF_RAMP[r_idx];

                RGB c_vio = sample_stops(VIOLET_STOPS, 6, lum);
                RGB c_cya = sample_stops(CYAN_STOPS, 6, lum);
                double mix = frac * 0.85 + fabs(u_w) * 0.25;
                if (mix > 1.0) mix = 1.0;
                RGB col = lerp_rgb(c_vio, c_cya, mix);
                plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)lum);
            }
        }
    }

    /* 4. Translucent 3D bioluminescent umbrella bell. */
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

            if (ly < min_ly || ly > 0.28 || fabs(lx) > max_lx) continue;

            double nx = lx * inv_bell_rx;
            double edge_taper = 1.0 - nx * nx;
            if (edge_taper < 0.0) edge_taper = 0.0;
            double rim_y = 0.08 + 0.065 * cos(lx * 9.5) * edge_taper;
            if (ly > rim_y) continue;

            double ny = ly * inv_bell_ry;
            double dome_d = sqrt(nx * nx + (ny < 0.0 ? ny * ny : 0.0));
            if (dome_d > 1.0) continue;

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
            if (lum < 0.12) continue;

            char ch;
            if (dome_d > 0.90 && ny < 0.05) {
                double tang = atan2(dx, -dy);
                double a_norm = fmod(fmod(tang, M_PI) + M_PI, M_PI);
                if (a_norm < 0.39 || a_norm >= 2.75) ch = '-';
                else if (a_norm < 1.18) ch = '\\';
                else if (a_norm < 1.96) ch = '|';
                else ch = '/';
            } else if (rim_glow > 0.65) {
                ch = (col % 2 == 0) ? '~' : '=';
            } else {
                int jitter = (col * 13 + row * 29) & 1;
                int r_idx = (int)(lum * JF_RAMP_MAX) - jitter;
                if (r_idx < 1) r_idx = 1;
                if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
                ch = JF_RAMP[r_idx];
            }

            RGB c_cyan = sample_stops(CYAN_STOPS, 6, lum);
            RGB c_vio = sample_stops(VIOLET_STOPS, 6, lum + 0.1 > 1.0 ? 1.0 : lum + 0.1);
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

/* ============================================================================
 * Scene 2: 17-deg Tilted Blue Gargantua Black Hole (Precomputed Static Geometry)
 * ============================================================================ */

enum BhFlags {
    BH_HAS_FRONT = 1 << 0,
    BH_HAS_ARCH  = 1 << 1,
    BH_HAS_RING  = 1 << 2,
    BH_IN_SHADOW = 1 << 3,
    BH_JITTER    = 1 << 4
};

/* 64-byte cache-line-aligned active pixel record (skips all empty background space). */
typedef struct {
    int32_t idx;
    uint8_t flags;
    char ring_ch;
    uint16_t _pad;
    /* Front accretion disk static terms */
    float f_rad_dop;
    float f_isco_dop;
    float f_omega;
    float f_base1;
    float f_base2;
    float f_base3;
    /* Gravitationally lensed arch static terms */
    float a_rad_dop;
    float a_isco_dop;
    float a_omega;
    float a_base1;
    float a_base2;
    float a_base3;
    /* Photon ring static terms */
    float ring_base;
    float ring_ang3;
} BhPixel;

typedef struct {
    int32_t idx;
    float phase;
    uint8_t r;
    uint8_t g;
    uint8_t b;
    uint8_t _pad;
} BhStar;

typedef struct {
    BhPixel *pixels;
    int pixel_count;
    BhStar stars[220];
    int star_count;
    RGB lut[256];
} BhCache;

static void build_blackhole_cache(BhCache *cache, int cols, int rows,
                                  double tilt_deg, double inclination) {
    memset(cache, 0, sizeof(*cache));

    for (int i = 0; i < 256; i++) {
        cache->lut[i] = sample_stops(BLUE_QUASAR_STOPS, 7, (double)i / 255.0);
    }

    const double cx = cols * 0.5;
    const double cy = rows * 0.5;
    const double aspect = 1.65;
    double r1 = rows * 0.195;
    double r2 = (cols / aspect) * 0.115;
    const double shadow_r = r1 < r2 ? r1 : r2;
    const double inv_shadow = 1.0 / (shadow_r > 1.0 ? shadow_r : 1.0);

    const double tilt_rad = tilt_deg * (M_PI / 180.0);
    const double cos_t = cos(tilt_rad);
    const double sin_t = sin(tilt_rad);
    const double inv_inc = 1.0 / (inclination > 0.10 ? inclination : 0.10);
    const double max_disk_r = 4.55;
    const double bound_sq = (max_disk_r * 1.15) * (max_disk_r * 1.15);

    /* 1. Precompute gravitationally lensed star positions. */
    for (int i = 0; i < 220; i++) {
        double ux = ((((i * 131 + 17) % 997) / 997.0) - 0.5) * (cols / aspect);
        double uy = ((((i * 73 + 29) % 991) / 991.0) - 0.5) * rows;
        double sr = hypot(ux, uy) * inv_shadow;
        if (sr < 1.15) continue;
        double defl = 0.48 / (sr * sr + 0.22);
        int sc = (int)(cx + ux * (1.0 + defl) * aspect);
        int srw = (int)(cy + uy * (1.0 + defl));
        if ((unsigned)sc < (unsigned)cols && (unsigned)srw < (unsigned)rows) {
            RGB tint = (i % 5 == 0) ? (RGB){242, 248, 255}
                     : ((i % 2 == 0) ? (RGB){155, 212, 255} : (RGB){182, 168, 255});
            BhStar *st = &cache->stars[cache->star_count++];
            st->idx = srw * cols + sc;
            st->phase = (float)(((i * 19) % 100) / 14.0);
            st->r = tint.r;
            st->g = tint.g;
            st->b = tint.b;
        }
    }

    /* 2. Precompute compact list of active Black Hole pixels. */
    int cap = (cols * rows) / 2 + 256;
    cache->pixels = malloc((size_t)cap * sizeof(BhPixel));
    if (!cache->pixels) return;

    const double inv_aspect = 1.0 / aspect;
    for (int row = 0; row < rows; row++) {
        double dy = (row + 0.5) - cy;
        double dy_n = dy * inv_shadow;
        double dy_n2 = dy_n * dy_n;
        if (dy_n2 > bound_sq) continue;
        int row_off = row * cols;

        for (int col = 0; col < cols; col++) {
            double dx = ((col + 0.5) - cx) * inv_aspect;
            double dx_n = dx * inv_shadow;
            if (dx_n * dx_n + dy_n2 > bound_sq) continue;

            double rx = dx_n * cos_t + dy_n * sin_t;
            double ry = -dx_n * sin_t + dy_n * cos_t;
            double r = sqrt(rx * rx + ry * ry);
            double yd = ry * inv_inc;
            double r_disk = sqrt(rx * rx + yd * yd);

            BhPixel px;
            memset(&px, 0, sizeof(px));
            px.idx = row_off + col;
            if (((col * 17 + row * 31) & 1) != 0) px.flags |= BH_JITTER;
            if (r < 0.97) px.flags |= BH_IN_SHADOW;

            double doppler = 0.78 - 0.32 * clampd(rx / 2.6, -1.0, 1.0);

            /* A. Front accretion disk static geometry. */
            if (r_disk >= 1.03 && r_disk <= max_disk_r && (r >= 1.0 || yd > 0.0)) {
                double front_scale = 1.0;
                if (r < 1.0) {
                    double f = yd / 0.24;
                    front_scale = (f < 1.0) ? f : 1.0;
                }
                double inner_fade = (r_disk - 1.03) / 0.14;
                if (inner_fade > 1.0) inner_fade = 1.0;
                double outer_fade = 1.0 - (r_disk - 1.12) / (max_disk_r - 1.12);
                if (outer_fade < 0.0) outer_fade = 0.0;
                double radial = inner_fade * pow(outer_fade, 1.55);
                double d_isco = (r_disk - 1.16) * 4.8;
                double isco = 0.32 * exp(-(d_isco * d_isco));
                double ang_disk = atan2(yd, rx);

                px.flags |= BH_HAS_FRONT;
                px.f_rad_dop = (float)(radial * doppler * front_scale);
                px.f_isco_dop = (float)(isco * doppler * front_scale);
                px.f_omega = (float)(2.8 / pow(r_disk, 1.15));
                px.f_base1 = (float)(ang_disk * 2.0 - log(r_disk) * 8.5);
                px.f_base2 = (float)(ang_disk * 4.0 - r_disk * 3.8);
                px.f_base3 = (float)(ang_disk * 3.0 + r_disk * 2.2);
            }

            /* B. Gravitationally lensed upper & lower arches (only needed for r >= 0.97). */
            if (r >= 0.97 && r <= 1.85) {
                double arch_r = 1.05 + (r - 0.98) * 2.9;
                if (arch_r >= 1.03 && arch_r <= 3.7) {
                    double arch_ang = atan2(-fabs(ry) - 0.12, rx);
                    double arch_weight = (ry < 0.0) ? 0.96 : 0.64;
                    double ratio = fabs(ry) / (r > 0.15 ? r : 0.15);
                    if (ratio > 1.0) ratio = 1.0;
                    double arch_env = pow(sin(ratio * (M_PI * 0.5)), 0.65);
                    double scale = arch_weight * arch_env * doppler;

                    double inner_fade = (arch_r - 1.03) / 0.14;
                    if (inner_fade > 1.0) inner_fade = 1.0;
                    double outer_fade = 1.0 - (arch_r - 1.12) / (3.7 - 1.12);
                    if (outer_fade < 0.0) outer_fade = 0.0;
                    double radial = inner_fade * pow(outer_fade, 1.55);
                    double d_isco = (arch_r - 1.16) * 4.8;
                    double isco = 0.32 * exp(-(d_isco * d_isco));

                    px.flags |= BH_HAS_ARCH;
                    px.a_rad_dop = (float)(radial * scale);
                    px.a_isco_dop = (float)(isco * scale);
                    px.a_omega = (float)(2.8 / pow(arch_r, 1.15));
                    px.a_base1 = (float)(arch_ang * 2.0 - log(arch_r) * 8.5);
                    px.a_base2 = (float)(arch_ang * 4.0 - arch_r * 3.8);
                    px.a_base3 = (float)(arch_ang * 3.0 + arch_r * 2.2);
                }
            }

            /* C. Thin blazing photon ring (only needed for r >= 0.97). */
            if (r >= 0.97 && r <= 1.16) {
                double rd = fabs(r - 1.00);
                double dop_r = 0.94 - 0.14 * (rx / (r > 0.2 ? r : 0.2));
                double ring_b = exp(-(rd * 16.5) * (rd * 16.5)) * 0.98 * dop_r;
                if (ring_b > 0.04) {
                    double tang = atan2(dx, -dy);
                    double a_norm = fmod(fmod(tang, M_PI) + M_PI, M_PI);
                    char rch;
                    if (a_norm < 0.39 || a_norm >= 2.75) rch = '-';
                    else if (a_norm < 1.18) rch = '\\';
                    else if (a_norm < 1.96) rch = '|';
                    else rch = '/';

                    px.flags |= BH_HAS_RING;
                    px.ring_base = (float)ring_b;
                    px.ring_ang3 = (float)(atan2(ry, rx) * 3.0);
                    px.ring_ch = rch;
                }
            }

            if ((px.flags & (BH_HAS_FRONT | BH_HAS_ARCH | BH_HAS_RING)) == 0) {
                continue;
            }

            if (cache->pixel_count >= cap) {
                cap = cap * 2;
                BhPixel *grown = realloc(cache->pixels, (size_t)cap * sizeof(BhPixel));
                if (!grown) break;
                cache->pixels = grown;
            }
            cache->pixels[cache->pixel_count++] = px;
        }
    }

    /* Shrink allocation to exact active pixel count to keep RSS minimal. */
    if (cache->pixel_count > 0) {
        BhPixel *shrunk = realloc(cache->pixels, (size_t)cache->pixel_count * sizeof(BhPixel));
        if (shrunk) cache->pixels = shrunk;
    }
}

static void free_blackhole_cache(BhCache *cache) {
    free(cache->pixels);
    memset(cache, 0, sizeof(*cache));
}

static void generate_blackhole_fast(Cell *cells, const BhCache *cache,
                                    int cols, int rows, float t) {
    int total = cols * rows;
    for (int i = 0; i < total; i++) {
        cells[i].ch = ' ';
        cells[i].r = 0;
        cells[i].g = 0;
        cells[i].b = 0;
    }

    /* 1. Twinkling lensed starfield. */
    const float t_star = t * 1.9f;
    for (int i = 0; i < cache->star_count; i++) {
        const BhStar *st = &cache->stars[i];
        float tw = 0.5f + 0.5f * sinf(t_star + st->phase);
        if (tw < 0.22f) continue;
        float b = 0.45f + 0.55f * tw;
        Cell *dst = &cells[st->idx];
        dst->ch = (tw > 0.88f) ? '*' : ((tw > 0.62f) ? '+' : '.');
        dst->r = (uint8_t)(st->r * b);
        dst->g = (uint8_t)(st->g * b);
        dst->b = (uint8_t)(st->b * b);
    }

    /* 2. Active Black Hole pixels only (pure sinf/cosf + multiply-adds!). */
    const float t_08 = t * 0.8f;
    const float t_12 = t * 1.2f;
    const float t_40 = t * 4.0f;
    const int n = cache->pixel_count;
    const BhPixel *pixels = cache->pixels;

    for (int i = 0; i < n; i++) {
        const BhPixel *px = &pixels[i];
        uint8_t fl = px->flags;

        float front_lum = 0.0f;
        if (fl & BH_HAS_FRONT) {
            float wt = t * px->f_omega;
            float s1 = 0.5f + 0.5f * sinf(px->f_base1 + wt * 2.0f);
            float s2 = 0.5f + 0.5f * sinf(px->f_base2 + wt * 4.0f + t_08);
            float s3 = 0.5f + 0.5f * cosf(px->f_base3 + wt * 3.0f - t_12);
            float fil = 0.34f + 0.38f * s1 + 0.18f * s2 + 0.10f * s3;
            front_lum = px->f_rad_dop * fil + px->f_isco_dop;
            if (front_lum > 1.0f) front_lum = 1.0f;
        }

        float lensed_lum = 0.0f;
        if (fl & BH_HAS_ARCH) {
            float wt = t * px->a_omega;
            float s1 = 0.5f + 0.5f * sinf(px->a_base1 + wt * 2.0f);
            float s2 = 0.5f + 0.5f * sinf(px->a_base2 + wt * 4.0f + t_08);
            float s3 = 0.5f + 0.5f * cosf(px->a_base3 + wt * 3.0f - t_12);
            float fil = 0.34f + 0.38f * s1 + 0.18f * s2 + 0.10f * s3;
            lensed_lum = px->a_rad_dop * fil + px->a_isco_dop;
            if (lensed_lum > 1.0f) lensed_lum = 1.0f;
        }

        float ring_lum = 0.0f;
        if (fl & BH_HAS_RING) {
            ring_lum = px->ring_base * (0.86f + 0.14f * sinf(px->ring_ang3 - t_40));
        }

        float lum;
        bool is_ring = false;
        if (fl & BH_IN_SHADOW) {
            lum = front_lum;
            if (lum <= 0.06f) continue;
        } else {
            lum = front_lum;
            if (lensed_lum > lum) lum = lensed_lum;
            if (ring_lum > lum) lum = ring_lum;
            if (ring_lum >= front_lum && ring_lum >= lensed_lum && ring_lum > 0.45f) {
                is_ring = true;
            }
            if (front_lum > 0.22f && ring_lum > 0.22f) {
                lum += 0.22f;
                if (lum > 1.0f) lum = 1.0f;
            }
            if (lum <= 0.06f) continue;
        }

        char ch;
        if (is_ring) {
            ch = px->ring_ch;
        } else {
            int jitter = (fl & BH_JITTER) ? 1 : 0;
            int r_idx = (int)(lum * (float)BH_RAMP_MAX) - jitter;
            if (r_idx < 0) r_idx = 0;
            if (r_idx > BH_RAMP_MAX) r_idx = BH_RAMP_MAX;
            ch = BH_RAMP[r_idx];
        }

        int lut_idx = (int)(lum * 255.0f);
        if (lut_idx < 0) lut_idx = 0;
        if (lut_idx > 255) lut_idx = 255;
        RGB col = cache->lut[lut_idx];

        Cell *dst = &cells[px->idx];
        dst->ch = ch;
        dst->r = col.r;
        dst->g = col.g;
        dst->b = col.b;
    }
}

/* ============================================================================
 * Scene 3: Glowing Twin Koi (Yin-Yang Orbit)
 * ============================================================================ */

static void draw_single_koi(Cell *cells, float *lum_buf, int cols, int rows,
                            double cx, double cy, double aspect, double orbit_r,
                            double head_ang, double t, bool is_gold) {
    const RGB *main_stops = is_gold ? KOI_GOLD_STOPS : CYAN_STOPS;
    const RGB *accent_stops = is_gold ? KOI_RUBY_STOPS : VIOLET_STOPS;

    /* Angular span of the fish along the Yin-Yang orbit circle (~1.52 rad ≈ 87 deg). */
    const double arc_span = 1.52;
    const double swim_phase = t * 4.2 + (is_gold ? 0.0 : M_PI);
    const double body_scale = orbit_r;

    /* Pre-sample smooth spine points & tangents for body + fins + whiskers. */
    enum { SPINE_N = 150 };
    double sp_x[SPINE_N], sp_y[SPINE_N];
    double sp_nx[SPINE_N], sp_ny[SPINE_N]; /* Outward unit normal to spine */
    double sp_tx[SPINE_N], sp_ty[SPINE_N]; /* Forward unit tangent */

    for (int i = 0; i < SPINE_N; i++) {
        double s = (double)i / (double)(SPINE_N - 1); /* 0 = nose, 1 = tail tip */
        double ang = head_ang - s * arc_span;
        /* Traveling sinusoidal swimming wave: steady head, graceful tail whip! */
        double wave = sin(s * 6.0 - swim_phase) * (0.015 + 0.145 * s * s);
        double rad = orbit_r * (1.0 + wave);
        sp_x[i] = rad * cos(ang);
        sp_y[i] = rad * sin(ang);
    }

    for (int i = 0; i < SPINE_N; i++) {
        int i0 = (i > 0) ? (i - 1) : 0;
        int i1 = (i < SPINE_N - 1) ? (i + 1) : (SPINE_N - 1);
        /* Forward tangent points from tail toward head (i1 -> i0). */
        double tx = sp_x[i0] - sp_x[i1];
        double ty = sp_y[i0] - sp_y[i1];
        double len = hypot(tx, ty);
        if (len < 1e-6) len = 1.0;
        sp_tx[i] = tx / len;
        sp_ty[i] = ty / len;
        /* Normal perpendicular to spine */
        sp_nx[i] = -sp_ty[i];
        sp_ny[i] = sp_tx[i];
    }

    /* A. Luminous wake droplets trailing gracefully behind the tail tip. */
    for (int w = 1; w <= 38; w++) {
        double wf = (double)w / 38.0;
        double ang = head_ang - arc_span - wf * 0.95;
        double curl = sin(wf * 9.0 - swim_phase) * (0.08 + 0.10 * wf);
        double rad = orbit_r * (1.0 + curl);
        double wx = rad * cos(ang);
        double wy = rad * sin(ang);
        int sc = (int)llround(cx + wx * aspect);
        int sr = (int)llround(cy + wy);
        double lum = (1.0 - wf) * (0.42 + 0.20 * sin(wf * 14.0 - t * 5.0));
        if (lum < 0.08) continue;
        char ch = (w % 7 == 0) ? '*' : ((wf < 0.45) ? '~' : ((w % 2 == 0) ? ':' : '.'));
        RGB col = lerp_rgb(sample_stops(KOI_RIPPLE_STOPS, 6, lum),
                           sample_stops(main_stops, 6, lum), 0.45 * (1.0 - wf));
        plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)(lum * 0.72));
    }

    /* B. Flowing translucent pectoral silk fins (sweeping out from shoulders). */
    const int fin_anchor = (int)(0.24 * (SPINE_N - 1));
    const double fin_len = body_scale * 0.42;
    const int fin_rays = 24;
    const int fin_steps = 36;
    for (int side = -1; side <= 1; side += 2) {
        double ax = sp_x[fin_anchor];
        double ay = sp_y[fin_anchor];
        double nx = sp_nx[fin_anchor] * (double)side;
        double ny = sp_ny[fin_anchor] * (double)side;
        double bx = -sp_tx[fin_anchor];
        double by = -sp_ty[fin_anchor];

        for (int r_i = 0; r_i < fin_rays; r_i++) {
            double rf = (double)r_i / (double)(fin_rays - 1); /* 0 = leading edge, 1 = trailing */
            /* Fan angle sweeps gracefully outward and backward */
            double sweep = 0.25 + rf * 1.15;
            double flutter = 0.14 * sin(t * 3.8 - rf * 3.2 + (is_gold ? 0.0 : M_PI));
            double ray_len = fin_len * (0.55 + 0.45 * sin(rf * M_PI * 0.85));
            double dir_x = nx * cos(sweep) + bx * sin(sweep);
            double dir_y = ny * cos(sweep) + by * sin(sweep);

            for (int k = 2; k < fin_steps; k++) {
                double kf = (double)k / (double)(fin_steps - 1);
                double curve = flutter * kf * kf * body_scale;
                double px = ax + dir_x * (kf * ray_len) + bx * (kf * kf * fin_len * 0.22) + nx * curve;
                double py = ay + dir_y * (kf * ray_len) + by * (kf * kf * fin_len * 0.22) + ny * curve;
                int sc = (int)llround(cx + px * aspect);
                int sr = (int)llround(cy + py);

                double edge_glow = (r_i == 0 || r_i == fin_rays - 1 || k > fin_steps - 4) ? 1.25 : 0.85;
                double lum = (0.58 * (1.0 - kf * 0.68)) * edge_glow;
                if (lum > 0.82) lum = 0.82;
                if (lum < 0.09) continue;

                int ch_i = (int)(lum * JF_RAMP_MAX);
                if (ch_i < 1) ch_i = 1;
                if (ch_i > JF_RAMP_MAX) ch_i = JF_RAMP_MAX;
                char ch = (kf > 0.72) ? ((k % 2 == 0) ? ':' : '.') : JF_RAMP[ch_i];
                RGB col = lerp_rgb(sample_stops(main_stops, 6, lum),
                                   sample_stops(accent_stops, 6, lum), 0.22 + 0.45 * kf);
                plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)(lum * 0.78));
            }
        }
    }

    /* C. Delicate flowing whiskers (barbels) curving off the nose. */
    const int barb_idx = 4;
    for (int side = -1; side <= 1; side += 2) {
        double ax = sp_x[barb_idx] + sp_nx[barb_idx] * (side * body_scale * 0.045);
        double ay = sp_y[barb_idx] + sp_ny[barb_idx] * (side * body_scale * 0.045);
        for (int k = 1; k <= 14; k++) {
            double kf = (double)k / 14.0;
            double curl = sin(kf * 3.0 - t * 4.0) * 0.025 * body_scale;
            double px = ax + (sp_nx[barb_idx] * side * 0.75 + sp_tx[barb_idx] * 0.45) * (kf * body_scale * 0.14)
                        - sp_tx[barb_idx] * (kf * kf * body_scale * 0.08) + sp_nx[barb_idx] * curl;
            double py = ay + (sp_ny[barb_idx] * side * 0.75 + sp_ty[barb_idx] * 0.45) * (kf * body_scale * 0.14)
                        - sp_ty[barb_idx] * (kf * kf * body_scale * 0.08) + sp_ny[barb_idx] * curl;
            int sc = (int)llround(cx + px * aspect);
            int sr = (int)llround(cy + py);
            double lum = 0.65 * (1.0 - kf * 0.65);
            RGB col = sample_stops(main_stops, 6, lum + 0.15);
            plot_max(cells, lum_buf, cols, rows, sc, sr, (kf < 0.5) ? '~' : '.', col, (float)lum);
        }
    }

    /* D. Sculpted 3D Fusiform Koi Body + Forked Silk Caudal Tail Fin. */
    for (int i = 0; i < SPINE_N; i++) {
        double s = (double)i / (double)(SPINE_N - 1);
        double half_w;
        bool is_tail = (s > 0.76);

        if (s < 0.24) {
            /* Rounded graceful koi snout & broad shoulders */
            double u = s / 0.24;
            half_w = body_scale * 0.145 * pow(sin(u * M_PI * 0.5), 0.62);
        } else if (!is_tail) {
            /* Sleek tapering torso down to slender peduncle */
            double u = (s - 0.24) / (0.76 - 0.24);
            half_w = body_scale * (0.145 * (1.0 - u) * (1.0 - 0.35 * u) + 0.026 * u);
        } else {
            /* Flowing forked silk caudal tail fin! */
            double u = (s - 0.76) / (1.0 - 0.76);
            half_w = body_scale * (0.026 + 0.215 * pow(u, 0.78));
        }

        int span = (int)llround(half_w * aspect * 1.15);
        if (span < 1) span = 1;

        for (int wi = -span; wi <= span; wi++) {
            double u_w = (double)wi / (double)span; /* -1 .. +1 across width */
            double abs_u = fabs(u_w);

            if (is_tail) {
                double tu = (s - 0.76) / (1.0 - 0.76);
                /* V-shaped fork notch in the center of the tail fin */
                double notch = 0.52 * pow(tu, 1.35);
                if (abs_u < notch) continue;
                /* Soft silk rays along the tail */
                double ray = 0.75 + 0.25 * cos(abs_u * 18.0 + sin(tu * 5.0 - swim_phase));
                double edge = 0.70 + 0.30 * abs_u;
                double lum = (0.76 * (1.0 - tu * 0.58)) * ray * edge;
                if (lum < 0.10) continue;

                double off = u_w * half_w;
                int sc = (int)llround(cx + (sp_x[i] + sp_nx[i] * off) * aspect);
                int sr = (int)llround(cy + (sp_y[i] + sp_ny[i] * off));

                int r_idx = (int)(lum * JF_RAMP_MAX);
                if (r_idx < 1) r_idx = 1;
                if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
                char ch = (tu > 0.72) ? ((wi & 1) ? ':' : '.') : JF_RAMP[r_idx];
                RGB col = lerp_rgb(sample_stops(main_stops, 6, lum),
                                   sample_stops(accent_stops, 6, lum), 0.18 + 0.55 * tu);
                plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)(lum * 0.88));
                continue;
            }

            /* 3D rounded cylindrical body shading + glowing rim */
            double z = sqrt(clampd(1.0 - u_w * u_w, 0.0, 1.0));
            double rim = pow(1.0 - z, 1.8) * 0.45;
            double dorsal = pow(z, 0.75) * 0.82;

            /* Subtle Kohaku calico markings along the back */
            double spot_wave = sin(s * 14.5 + (is_gold ? 0.6 : 2.1)) * cos(u_w * 3.2 + s * 4.0);
            double spot_mix = clampd((spot_wave - 0.15) * 1.8, 0.0, 1.0);

            /* Fine iridescent scale shimmer */
            double scale = 0.90 + 0.10 * sin(s * 68.0 + u_w * 9.0);
            double lum = clampd((dorsal + rim) * scale, 0.12, 1.0);

            /* Glowing translucent dorsal ribbon fin waving gently down the spine */
            double dorsal_c = 0.14 * sin(s * 10.0 - swim_phase);
            if (s > 0.22 && s < 0.72 && fabs(u_w - dorsal_c) < 0.16) {
                lum = clampd(lum + 0.20, 0.0, 1.0);
            }

            double off = u_w * half_w;
            int sc = (int)llround(cx + (sp_x[i] + sp_nx[i] * off) * aspect);
            int sr = (int)llround(cy + (sp_y[i] + sp_ny[i] * off));

            /* Expressive jewel eyes near the front sides of the head */
            if (s > 0.065 && s < 0.115 && abs_u > 0.58 && abs_u < 0.86) {
                RGB eye_col = is_gold ? (RGB){255, 250, 235} : (RGB){235, 252, 255};
                plot_max(cells, lum_buf, cols, rows, sc, sr, '@', eye_col, 1.05f);
                continue;
            }

            int jitter = (sc * 13 + sr * 29) & 1;
            int r_idx = (int)(lum * JF_RAMP_MAX) - jitter;
            if (r_idx < 1) r_idx = 1;
            if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
            char ch = JF_RAMP[r_idx];

            RGB c_main = sample_stops(main_stops, 6, lum);
            RGB c_acc = sample_stops(accent_stops, 6, lum);
            RGB col = lerp_rgb(c_main, c_acc, spot_mix * 0.78);
            plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)lum);
        }
    }
}

static void generate_twin_koi(Cell *cells, float *lum_buf, int cols, int rows, double t) {
    clear_grid(cells, lum_buf, cols * rows);

    const double cx = cols * 0.50;
    const double cy = rows * 0.50;
    const double aspect = 1.65;
    double r1 = rows * 0.31;
    double r2 = (cols / aspect) * 0.20;
    const double orbit_r = r1 < r2 ? r1 : r2;

    /* 1. Gentle expanding concentric pond ripples (4 silky rings radiating outward). */
    for (int ri = 0; ri < 4; ri++) {
        double phase = fmod(t * 0.22 + ri * 0.25, 1.0);
        double rad = orbit_r * (0.45 + phase * 1.45);
        double alpha = sin(phase * M_PI);
        alpha = alpha * alpha * 0.42;
        if (alpha < 0.05) continue;

        int segs = (int)(rad * 9.0);
        if (segs < 90) segs = 90;
        for (int k = 0; k < segs; k++) {
            double a = ((double)k / (double)segs) * (2.0 * M_PI);
            /* Soft broken-water-reflection modulation so rings feel organic, not robotic */
            double mod = 0.5 + 0.5 * sin(a * 5.0 - t * 0.9 + ri * 1.7);
            if (mod < 0.30) continue;
            double lum = alpha * (0.45 + 0.55 * mod);
            int sc = (int)llround(cx + rad * cos(a) * aspect);
            int sr = (int)llround(cy + rad * sin(a));
            char ch = (lum > 0.28) ? '~' : ((k % 2 == 0) ? '-' : '.');
            RGB col = sample_stops(KOI_RIPPLE_STOPS, 6, lum * 1.5);
            plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)(lum * 0.65));
        }
    }

    /* 2. Sparse glowing bioluminescent water motes / drifting lotus sparks. */
    for (int i = 0; i < 85; i++) {
        int px = (int)((((i * 149 + 23) % 997) / 997.0) * cols);
        int py = (int)((((i * 89 + 41) % 991) / 991.0) * rows);
        if ((unsigned)px >= (unsigned)cols || (unsigned)py >= (unsigned)rows) continue;
        double tw = 0.5 + 0.5 * sin(t * 1.4 + i * 1.1);
        if (tw < 0.40) continue;
        double b = 0.22 + 0.55 * tw;
        RGB base = (i % 2 == 0) ? (RGB){255, 198, 92} : (RGB){92, 224, 255};
        RGB col = {(uint8_t)(base.r * b), (uint8_t)(base.g * b), (uint8_t)(base.b * b)};
        char ch = (tw > 0.90) ? '*' : ((tw > 0.68) ? '+' : '.');
        plot_max(cells, lum_buf, cols, rows, px, py, ch, col, (float)(0.38 * b));
    }

    /* 3. Two luminous koi orbiting gracefully in a Yin-Yang circle! */
    const double orbit_ang = t * 0.58;
    draw_single_koi(cells, lum_buf, cols, rows, cx, cy, aspect, orbit_r, orbit_ang, t, true);
    draw_single_koi(cells, lum_buf, cols, rows, cx, cy, aspect, orbit_r, orbit_ang + M_PI, t, false);
}

/* ============================================================================
 * Scene 4: 3D Spinning Luminous Rose (Z-Buffered Parametric Phyllotaxis Bloom)
 * ============================================================================ */

static inline void plot_zbuf(Cell *cells, float *zbuf, int cols, int rows,
                             int c, int r, float z, char ch, RGB col) {
    if ((unsigned)c < (unsigned)cols && (unsigned)r < (unsigned)rows) {
        int idx = r * cols + c;
        if (z > zbuf[idx]) {
            zbuf[idx] = z;
            cells[idx].ch = ch;
            cells[idx].r = col.r;
            cells[idx].g = col.g;
            cells[idx].b = col.b;
        }
    }
}

static inline void project_rose_pt(double x, double y, double z,
                                   double cos_ry, double sin_ry,
                                   double cos_rx, double sin_rx,
                                   double cos_rz, double sin_rz,
                                   double cx, double cy, double scale, double aspect,
                                   int *out_c, int *out_r, float *out_z,
                                   double nx, double ny, double nz,
                                   double *out_nx, double *out_ny, double *out_nz) {
    /* 1. Spin around stem (Y axis) */
    double x1 = x * cos_ry + z * sin_ry;
    double z1 = -x * sin_ry + z * cos_ry;
    double y1 = y;

    /* 2. Tilt toward viewer (X axis) so we see down into the spiral bloom */
    double y2 = y1 * cos_rx - z1 * sin_rx;
    double z2 = y1 * sin_rx + z1 * cos_rx;
    double x2 = x1;

    /* 3. Graceful romantic side lean (Z axis) */
    double x3 = x2 * cos_rz - y2 * sin_rz;
    double y3 = x2 * sin_rz + y2 * cos_rz;
    double z3 = z2;

    /* Subtle perspective projection */
    double persp = 4.6 / (4.6 - z3 * 0.55);
    *out_c = (int)llround(cx + x3 * scale * aspect * persp);
    *out_r = (int)llround(cy - y3 * scale * persp);
    *out_z = (float)z3;

    /* Rotate normal identically */
    double nx1 = nx * cos_ry + nz * sin_ry;
    double nz1 = -nx * sin_ry + nz * cos_ry;
    double ny2 = ny * cos_rx - nz1 * sin_rx;
    double nz2 = ny * sin_rx + nz1 * cos_rx;
    *out_nx = nx1 * cos_rz - ny2 * sin_rz;
    *out_ny = nx1 * sin_rz + ny2 * cos_rz;
    *out_nz = nz2;
}

static void draw_rose_leaflet(Cell *cells, float *zbuf, int cols, int rows,
                              double ox, double oy, double oz,
                              double yaw, double pitch, double len_max, double width_max,
                              double cos_ry, double sin_ry, double cos_rx, double sin_rx,
                              double cos_rz, double sin_rz,
                              double cx, double cy, double scale, double aspect,
                              double lx, double ly, double lz) {
    double cyaw = cos(yaw), syaw = sin(yaw);
    double cp = cos(pitch), sp = sin(pitch);

    for (int vi = 0; vi <= 18; vi++) {
        double v = (double)vi / 18.0;
        double len = len_max * v;
        double half_w = width_max * sin(v * M_PI) * (1.0 - 0.14 * v);
        double arch = 0.045 * sin(v * M_PI) - 0.07 * v * v;

        for (int ui = -7; ui <= 7; ui++) {
            double u = (double)ui / 7.0;
            double lx0 = len * cp - arch * sp;
            double ly0 = len * sp + arch * cp + (1.0 - u * u) * 0.018;
            double lz0 = u * half_w;

            double px = ox + lx0 * cyaw - lz0 * syaw;
            double pz = oz + lx0 * syaw + lz0 * cyaw;
            double py = oy + ly0;

            double nx = -0.20 * cyaw, ny = 0.94, nz = -0.20 * syaw;
            int sc, sr;
            float sz;
            double rnx, rny, rnz;
            project_rose_pt(px, py, pz, cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                            cx, cy, scale, aspect, &sc, &sr, &sz, nx, ny, nz, &rnx, &rny, &rnz);

            double ndl = fabs(rnx * lx + rny * ly + rnz * lz);
            double vein = (fabs(u) < 0.13) ? 0.16 : 0.0;
            double edge = (fabs(u) > 0.86) ? 0.18 : 0.0;
            double lum = clampd(0.18 + 0.56 * ndl + vein + edge, 0.10, 0.92);
            int r_idx = (int)(lum * JF_RAMP_MAX);
            if (r_idx < 1) r_idx = 1;
            if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
            plot_zbuf(cells, zbuf, cols, rows, sc, sr, sz, JF_RAMP[r_idx],
                      sample_stops(ROSE_STEM_STOPS, 6, lum));
        }
    }
}

static void generate_spinning_rose(Cell *cells, float *zbuf, int cols, int rows, double t) {
    int total = cols * rows;
    for (int i = 0; i < total; i++) {
        cells[i].ch = ' ';
        cells[i].r = 0;
        cells[i].g = 0;
        cells[i].b = 0;
        zbuf[i] = -1e9f;
    }

    const double cx = cols * 0.50;
    const double cy = rows * 0.36;
    const double aspect = 1.65;
    double s1 = rows * 0.31;
    double s2 = (cols / aspect) * 0.21;
    const double scale = s1 < s2 ? s1 : s2;

    /* Smooth continuous 3D spin; subtle viewing angle so full crimson rosette faces us cleanly. */
    const double rot_y = t * 0.48;
    const double rot_x = 0.22 + 0.05 * sin(t * 0.40);
    const double rot_z = 0.02 * cos(t * 0.32);

    const double cos_ry = cos(rot_y), sin_ry = sin(rot_y);
    const double cos_rx = cos(rot_x), sin_rx = sin(rot_x);
    const double cos_rz = cos(rot_z), sin_rz = sin(rot_z);

    /* Dramatic studio key light (upper-left-front) */
    const double lx = -0.38, ly = 0.65, lz = 0.66;

    /* 1. Slender Upright Botanical Stem + Tiny Crimson Thorns. */
    const int stem_steps = 110;
    const int stem_ring = 14;
    for (int i = 0; i < stem_steps; i++) {
        double sf = (double)i / (double)(stem_steps - 1);
        double sy = -0.18 - sf * 1.72;
        double sx_c = 0.035 * sin(sf * 2.8);
        double sz_c = 0.025 * cos(sf * 2.3);
        double rad = 0.044 * (1.0 - 0.14 * sf);

        for (int k = 0; k < stem_ring; k++) {
            double a = ((double)k / (double)stem_ring) * (2.0 * M_PI);
            double ca = cos(a), sa = sin(a);
            double px = sx_c + rad * ca;
            double py = sy;
            double pz = sz_c + rad * sa;

            int sc, sr;
            float sz;
            double rnx, rny, rnz;
            project_rose_pt(px, py, pz, cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                            cx, cy, scale, aspect, &sc, &sr, &sz, ca, 0.0, sa, &rnx, &rny, &rnz);

            double ndl = rnx * lx + rny * ly + rnz * lz;
            if (ndl < 0.0) ndl = 0.0;
            double rim = pow(clampd(1.0 - fabs(rnz), 0.0, 1.0), 1.8) * 0.35;
            double lum = clampd(0.18 + 0.58 * ndl + rim, 0.10, 0.88);
            int r_idx = (int)(lum * JF_RAMP_MAX);
            if (r_idx < 1) r_idx = 1;
            if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
            plot_zbuf(cells, zbuf, cols, rows, sc, sr, sz, JF_RAMP[r_idx],
                      sample_stops(ROSE_STEM_STOPS, 6, lum));
        }

        /* Tiny curved crimson thorns spaced along the lower half of the stem */
        if (i > 42 && i < 102 && (i % 13 == 0)) {
            double ta = (i * 2.1);
            double cta = cos(ta), sta = sin(ta);
            for (int tk = 1; tk <= 5; tk++) {
                double tf = (double)tk / 5.0;
                double px = sx_c + (rad + 0.055 * tf) * cta;
                double pz = sz_c + (rad + 0.055 * tf) * sta;
                double py = sy - 0.025 * tf * tf;
                int sc, sr;
                float sz;
                double rnx, rny, rnz;
                project_rose_pt(px, py, pz, cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                                cx, cy, scale, aspect, &sc, &sr, &sz, cta, 0.2, sta, &rnx, &rny, &rnz);
                plot_zbuf(cells, zbuf, cols, rows, sc, sr, sz, (tf > 0.6) ? ',' : '/',
                          (RGB){132, 26, 22});
            }
        }
    }

    /* 2. Four Compound Rose Leaf Branches (each with petiole twig + 3 leaflets!). */
    const double br_sf[4]    = {0.26, 0.38, 0.62, 0.72};
    const double br_yaw[4]   = {2.85, 0.25, 3.05, -0.35};
    const double br_pitch[4] = {-0.18, -0.25, -0.32, -0.28};
    const double br_len[4]   = {0.42, 0.38, 0.56, 0.48};

    for (int bi = 0; bi < 4; bi++) {
        double sf = br_sf[bi];
        double by = -0.18 - sf * 1.72;
        double bx = 0.035 * sin(sf * 2.8);
        double bz = 0.025 * cos(sf * 2.3);
        double yaw = br_yaw[bi];
        double pitch = br_pitch[bi];
        double cyaw = cos(yaw), syaw = sin(yaw);
        double cp = cos(pitch), sp = sin(pitch);
        double blen = br_len[bi];

        /* Draw thin side twig (petiole) */
        for (int ti = 1; ti <= 18; ti++) {
            double tf = (double)ti / 18.0;
            double d = tf * blen;
            double px = bx + d * cp * cyaw;
            double pz = bz + d * cp * syaw;
            double py = by + d * sp;
            int sc, sr;
            float sz;
            double rnx, rny, rnz;
            project_rose_pt(px, py, pz, cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                            cx, cy, scale, aspect, &sc, &sr, &sz, 0.0, 1.0, 0.0, &rnx, &rny, &rnz);
            plot_zbuf(cells, zbuf, cols, rows, sc, sr, sz, '-', sample_stops(ROSE_STEM_STOPS, 6, 0.55));
        }

        /* Terminal leaflet at tip of twig */
        double tip_x = bx + blen * cp * cyaw;
        double tip_z = bz + blen * cp * syaw;
        double tip_y = by + blen * sp;
        draw_rose_leaflet(cells, zbuf, cols, rows, tip_x, tip_y, tip_z,
                          yaw, pitch - 0.10, 0.44, 0.16,
                          cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                          cx, cy, scale, aspect, lx, ly, lz);

        /* Two lateral leaflets halfway along the twig */
        double mid_x = bx + blen * 0.52 * cp * cyaw;
        double mid_z = bz + blen * 0.52 * cp * syaw;
        double mid_y = by + blen * 0.52 * sp;
        draw_rose_leaflet(cells, zbuf, cols, rows, mid_x, mid_y, mid_z,
                          yaw + 0.92, pitch + 0.05, 0.34, 0.13,
                          cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                          cx, cy, scale, aspect, lx, ly, lz);
        draw_rose_leaflet(cells, zbuf, cols, rows, mid_x, mid_y, mid_z,
                          yaw - 0.92, pitch - 0.12, 0.34, 0.13,
                          cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                          cx, cy, scale, aspect, lx, ly, lz);
    }

    /* 3. Five Green Sepals cupping the underside of the bloom. */
    for (int sp_i = 0; sp_i < 5; sp_i++) {
        double a = sp_i * (2.0 * M_PI / 5.0) + 0.4;
        double ca = cos(a), sa = sin(a);
        for (int vi = 0; vi <= 14; vi++) {
            double v = (double)vi / 14.0;
            double rad = 0.05 + 0.38 * v;
            double py = -0.22 + 0.06 * sin(v * M_PI * 0.7) - 0.18 * v * v;
            double half_w = 0.08 * (1.0 - v * 0.85) * sin(v * M_PI * 0.85 + 0.2);
            for (int ui = -4; ui <= 4; ui++) {
                double u = (double)ui / 4.0;
                double px = rad * ca - (u * half_w) * sa;
                double pz = rad * sa + (u * half_w) * ca;
                int sc, sr;
                float sz;
                double rnx, rny, rnz;
                project_rose_pt(px, py, pz, cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                                cx, cy, scale, aspect, &sc, &sr, &sz, ca, -0.5, sa, &rnx, &rny, &rnz);
                double lum = clampd(0.24 + 0.45 * fabs(rnx * lx + rny * ly + rnz * lz), 0.14, 0.78);
                int r_idx = (int)(lum * JF_RAMP_MAX);
                if (r_idx < 1) r_idx = 1;
                if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
                plot_zbuf(cells, zbuf, cols, rows, sc, sr, sz, JF_RAMP[r_idx],
                          sample_stops(ROSE_STEM_STOPS, 6, lum));
            }
        }
    }

    /* 4. Lush Velvet Crimson Rose Bloom: 44 Tightly-Nested Cupped Spiral Petals!
     *    Tilted slightly forward (~48 deg) so the iconic spiral heart faces the viewer. */
    const double bloom_tilt = 0.82;
    const double c_bt = cos(bloom_tilt), s_bt = sin(bloom_tilt);
    const double bloom_cy = 0.28;

    const int num_petals = 44;
    const double golden_angle = 2.3999632297;
    const double breathe = 1.0 + 0.025 * sin(t * 0.9);

    for (int p = 0; p < num_petals; p++) {
        double f = (double)p / (double)(num_petals - 1); /* 0 = tight center vortex, 1 = broad outer cup */
        double phi = p * golden_angle;
        double c_phi = cos(phi), s_phi = sin(phi);

        /* Inner petals stand tightly upright in a spiral; outer petals open into a full rosette */
        double open_ang = (0.10 + 1.18 * pow(f, 0.90)) * breathe;
        double c_op = cos(open_ang), s_op = sin(open_ang);

        double petal_len = 0.30 + 0.62 * pow(f, 0.68);
        double petal_w = 0.22 + 0.48 * pow(f, 0.65);
        double base_r = 0.018 + 0.11 * f;
        double base_y = 0.05 - 0.14 * f;

        const int v_steps = 22;
        const int u_steps = 22;

        for (int vi = 0; vi <= v_steps; vi++) {
            double v = (double)vi / (double)v_steps;
            /* Broad, rounded heart-shaped rose petal width */
            double w_v = petal_w * pow(sin(v * M_PI * 0.88), 0.52) * (1.0 - 0.06 * v);
            /* Classic rolled-back outer lip */
            double curl_t = (v > 0.58) ? ((v - 0.58) / 0.42) : 0.0;
            double curl_out = curl_t * curl_t * (0.14 + 0.20 * f);

            for (int ui = 0; ui <= u_steps; ui++) {
                double u = ((double)ui / (double)u_steps) * 2.0 - 1.0;
                double abs_u = fabs(u);

                /* Subtle organic central dip at the very top of heart-shaped rose petals */
                double lip_dip = 1.0 - 0.05 * (1.0 - abs_u * abs_u) * curl_t;
                double s_len = v * petal_len * lip_dip;
                double u_off = u * w_v;

                /* Deep cupped inward curvature so petals nest tightly around the spiral heart */
                double cup_in = (1.0 - u * u) * (0.16 + 0.08 * f) * petal_len * sin(v * M_PI)
                              - curl_out * (1.0 - 0.22 * u * u);

                double rad_r = base_r + s_len * s_op - cup_in * c_op;
                double y_loc = base_y + s_len * c_op + cup_in * s_op;

                /* Local bloom coords before forward bloom tilt */
                double bx = rad_r * c_phi - u_off * s_phi;
                double bz = rad_r * s_phi + u_off * c_phi;
                double by = y_loc;

                /* Tilt bloom forward toward +Z so viewer looks right into the spiral center! */
                double px = bx;
                double py = bloom_cy + (by * c_bt - bz * s_bt);
                double pz = (by * s_bt + bz * c_bt);

                /* Normal in bloom coords, then tilted by bloom_tilt */
                double n_r = c_op + 0.50 * curl_t;
                double n_y = -s_op + 0.40 * (1.0 - v);
                double n_t = u * 0.60;
                double bnx = n_r * c_phi - n_t * s_phi;
                double bnz = n_r * s_phi + n_t * c_phi;
                double bny = n_y;
                double nx = bnx;
                double ny = bny * c_bt - bnz * s_bt;
                double nz = bny * s_bt + bnz * c_bt;
                double nlen = sqrt(nx * nx + ny * ny + nz * nz);
                if (nlen > 1e-6) { nx /= nlen; ny /= nlen; nz /= nlen; }

                int sc, sr;
                float sz;
                double rnx, rny, rnz;
                project_rose_pt(px, py, pz, cos_ry, sin_ry, cos_rx, sin_rx, cos_rz, sin_rz,
                                cx, cy, scale, aspect, &sc, &sr, &sz, nx, ny, nz, &rnx, &rny, &rnz);

                /* High-contrast velvet crimson lighting:
                 * Deep black-red shadow in inner crevices + vivid scarlet-red curled rims! */
                double ndl = rnx * lx + rny * ly + rnz * lz;
                double diff = (ndl > 0.0) ? ndl : (-ndl * 0.35);
                double fresnel = pow(clampd(1.0 - fabs(rnz), 0.0, 1.0), 1.9);
                /* Strong crease occlusion near petal base (v -> 0) makes every petal edge pop! */
                double crease_ao = 0.08 + 0.92 * pow(v, 1.35);
                double rim_lit = (v > 0.84) ? (0.34 * ((v - 0.84) / 0.16) * (0.45 + 0.55 * diff)) : 0.0;

                double lum = clampd((0.12 + 0.68 * diff + 0.28 * fresnel) * crease_ao + rim_lit, 0.06, 1.0);

                int jitter = (sc * 13 + sr * 29) & 1;
                int r_idx = (int)(lum * JF_RAMP_MAX) - jitter;
                if (r_idx < 1) r_idx = 1;
                if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
                char ch = JF_RAMP[r_idx];

                RGB col = sample_stops(ROSE_PETAL_STOPS, 6, lum);
                plot_zbuf(cells, zbuf, cols, rows, sc, sr, sz, ch, col);
            }
        }
    }
}

static void generate_scene(int scene_id, Cell *cells, float *lum_buf,
                           const BhCache *bh_cache, int cols, int rows, double elapsed) {
    if (scene_id == SCENE_BLACKHOLE) {
        generate_blackhole_fast(cells, bh_cache, cols, rows, (float)(elapsed * 1.44));
    } else if (scene_id == SCENE_KOI) {
        generate_twin_koi(cells, lum_buf, cols, rows, elapsed);
    } else if (scene_id == SCENE_ROSE) {
        generate_spinning_rose(cells, lum_buf, cols, rows, elapsed);
    } else {
        generate_jellyfish(cells, lum_buf, cols, rows, elapsed * (2.0 * M_PI * 18.0 / 60.0), -13.0);
    }
}

/* ============================================================================
 * Radial Stardust Cross-Dissolve Transition
 * ============================================================================ */

static void build_radial_map(float *rmap, int cols, int rows) {
    double cx = cols * 0.5;
    double cy = rows * 0.5;
    double max_d = hypot(cx * 0.55, cy);
    if (max_d < 1.0) max_d = 1.0;

    for (int r = 0; r < rows; r++) {
        int base = r * cols;
        double dy = (double)r - cy;
        for (int c = 0; c < cols; c++) {
            double d = hypot(((double)c - cx) * 0.55, dy) / max_d;
            double noise = (double)(((c * 73 + r * 137) ^ (c * 19)) & 255) / 255.0;
            double v = d * 0.72 + noise * 0.28;
            if (v < 0.01) v = 0.01;
            if (v > 0.99) v = 0.99;
            rmap[base + c] = (float)v;
        }
    }
}

static void blend_transition(Cell *out, const Cell *a, const Cell *b,
                             const float *rmap, int total, double progress) {
    double p = progress * progress * (3.0 - 2.0 * progress);
    const double band = 0.24;
    const double p_scaled = p * (1.0 + band);
    const double inv_band = 1.0 / band;

    for (int i = 0; i < total; i++) {
        double local = (p_scaled - (double)rmap[i]) * inv_band;
        if (local <= 0.0) {
            out[i] = a[i];
        } else if (local >= 1.0) {
            out[i] = b[i];
        } else if (local < 0.45) {
            double fade = 1.0 - local / 0.45;
            if (a[i].ch != ' ') {
                out[i].ch = (fade < 0.35) ? '.' : a[i].ch;
                out[i].r = (uint8_t)(a[i].r * fade);
                out[i].g = (uint8_t)(a[i].g * fade);
                out[i].b = (uint8_t)(a[i].b * fade);
            } else {
                out[i] = (Cell){' ', 0, 0, 0};
            }
        } else if (local > 0.55) {
            double fade = (local - 0.55) / 0.45;
            if (b[i].ch != ' ') {
                out[i].ch = (fade < 0.35) ? '.' : b[i].ch;
                out[i].r = (uint8_t)(b[i].r * fade);
                out[i].g = (uint8_t)(b[i].g * fade);
                out[i].b = (uint8_t)(b[i].b * fade);
            } else {
                out[i] = (Cell){' ', 0, 0, 0};
            }
        } else {
            if (a[i].ch != ' ' || b[i].ch != ' ') {
                out[i].ch = (i % 7 == 0) ? '*' : ((i % 3 == 0) ? ':' : '.');
                out[i].r = 140;
                out[i].g = 225;
                out[i].b = 255;
            } else {
                out[i] = (Cell){' ', 0, 0, 0};
            }
        }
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
    if (a.ch != b.ch) return false;
    if (a.ch == ' ') return true;
    return a.r == b.r && a.g == b.g && a.b == b.b;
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
    int cols;
    int rows;
} Buffers;

static bool alloc_buffers(Buffers *b, int cols, int rows) {
    memset(b, 0, sizeof(*b));
    size_t total = (size_t)cols * (size_t)rows;
    b->cur = calloc(total, sizeof(Cell));
    b->prev = calloc(total, sizeof(Cell));
    b->aux = calloc(total, sizeof(Cell));
    b->lum = calloc(total, sizeof(float));
    b->rmap = calloc(total, sizeof(float));
    b->out = malloc(total * 38 + 128);
    b->cols = cols;
    b->rows = rows;
    if (!b->cur || !b->prev || !b->aux || !b->lum || !b->rmap || !b->out) {
        return false;
    }
    build_radial_map(b->rmap, cols, rows);
    build_blackhole_cache(&b->bh, cols, rows, 17.0, 0.21);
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
    const char *names[SCENE_COUNT] = {"Jellyfish", "Blue Black Hole", "Twin Koi", "Spinning Rose"};

    printf("C Screensaver Benchmark (%dx%d = %d cells, %d frames @ 60 FPS)\n",
           cols, rows, total, frames);
    printf("  One-time init   : %.2f ms (BH active pixels: %d / %d = %.1f%%)\n",
           init_ms, b.bh.pixel_count, total, 100.0 * b.bh.pixel_count / total);

    for (int sc = 0; sc < SCENE_COUNT; sc++) {
        double t_gen = 0.0, t_enc = 0.0;
        size_t bytes = 0;
        long long dirty_sum = 0;
        for (int f = 0; f < frames; f++) {
            double t0 = now_monotonic();
            generate_scene(sc, b.cur, b.lum, &b.bh, cols, rows, f * dt);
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
        generate_scene(SCENE_JELLYFISH, b.cur, b.lum, &b.bh, cols, rows, f * dt);
        generate_scene(SCENE_BLACKHOLE, b.aux, b.lum, &b.bh, cols, rows, f * dt);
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
            else if (strcmp(s, "rose") == 0) forced_scene = SCENE_ROSE;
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
            generate_scene(cur_scene, b.cur, b.lum, &b.bh, b.cols, b.rows, elapsed);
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

            generate_scene(cur_scene, b.cur, b.lum, &b.bh, b.cols, b.rows, elapsed);
            generate_scene(next_scene, b.aux, b.lum, &b.bh, b.cols, b.rows, elapsed);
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
