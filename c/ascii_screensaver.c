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
    SCENE_EARTH = 3,
    SCENE_BONSAI = 4,
    SCENE_FERN = 5,
    SCENE_COUNT = 6
};

/* Jellyfish organic ramp & palettes */
static constexpr char JF_RAMP[] = " .,:;!iltrfvxcnuoae8B$#@";
static constexpr int JF_RAMP_MAX = (int)(sizeof(JF_RAMP) - 2); /* 23 */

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
static constexpr char BH_RAMP[] = ".:;!litrfvxcznuoae8B$#@Q";
static constexpr int BH_RAMP_MAX = (int)(sizeof(BH_RAMP) - 2); /* 23 */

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

/* Flora palettes: Night Sakura Bonsai (plum-sakura, dark bark, indigo pot) & Bioluminescent Fern */
static const RGB SAKURA_STOPS[6] = {
    {52, 16, 38},
    {112, 34, 76},
    {178, 62, 118},
    {232, 112, 164},
    {255, 174, 212},
    {255, 232, 244},
};

static const RGB BARK_STOPS[6] = {
    {24, 14, 10},
    {48, 30, 20},
    {78, 50, 34},
    {112, 76, 52},
    {148, 106, 76},
    {184, 142, 108},
};

static const RGB POT_STOPS[6] = {
    {12, 26, 48},
    {20, 48, 82},
    {32, 76, 122},
    {52, 114, 168},
    {92, 162, 212},
    {168, 218, 248},
};

static const RGB FERN_STOPS[6] = {
    {10, 42, 24},
    {18, 84, 46},
    {28, 138, 76},
    {44, 198, 122},
    {106, 242, 178},
    {212, 255, 234},
};

static RGB CYAN_LUT[256];
static RGB VIOLET_LUT[256];
static RGB KOI_GOLD_LUT[256];
static RGB KOI_RUBY_LUT[256];
static RGB KOI_RIPPLE_LUT[256];
static RGB SAKURA_LUT[256];
static RGB BARK_LUT[256];
static RGB POT_LUT[256];
static RGB FERN_LUT[256];
static bool g_luts_ready = false;

static volatile sig_atomic_t g_stop = 0;
static volatile sig_atomic_t g_resized = 0;
static double g_aspect = 2.25; /* Auto-detected from TIOCGWINSZ pixel size */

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

static void init_palettes(void) {
    if (g_luts_ready) return;
    for (int i = 0; i < 256; i++) {
        double u = (double)i / 255.0;
        CYAN_LUT[i]       = sample_stops(CYAN_STOPS, 6, u);
        VIOLET_LUT[i]     = sample_stops(VIOLET_STOPS, 6, u);
        KOI_GOLD_LUT[i]   = sample_stops(KOI_GOLD_STOPS, 6, u);
        KOI_RUBY_LUT[i]   = sample_stops(KOI_RUBY_STOPS, 6, u);
        KOI_RIPPLE_LUT[i] = sample_stops(KOI_RIPPLE_STOPS, 6, u);
        SAKURA_LUT[i]     = sample_stops(SAKURA_STOPS, 6, u);
        BARK_LUT[i]       = sample_stops(BARK_STOPS, 6, u);
        POT_LUT[i]        = sample_stops(POT_STOPS, 6, u);
        FERN_LUT[i]       = sample_stops(FERN_STOPS, 6, u);
    }
    g_luts_ready = true;
}

static inline RGB lut_lookup(const RGB lut[256], float u) {
    int idx = (int)(u * 255.0f);
    if (idx < 0) idx = 0;
    if (idx > 255) idx = 255;
    return lut[idx];
}

static inline RGB lerp_rgb_f(RGB a, RGB b, float t) {
    if (t <= 0.0f) return a;
    if (t >= 1.0f) return b;
    RGB out;
    out.r = (uint8_t)(a.r + (b.r - a.r) * t);
    out.g = (uint8_t)(a.g + (b.g - a.g) * t);
    out.b = (uint8_t)(a.b + (b.b - a.b) * t);
    return out;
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
    const Cell empty = {' ', 0, 0, 0};
    for (int i = 0; i < total; i++) {
        cells[i] = empty;
    }
    memset(lum_buf, 0, (size_t)total * sizeof(float));
}

/* ============================================================================
 * Scene 1: Bioluminescent Deep-Sea Jellyfish
 * ============================================================================ */

static void generate_jellyfish(Cell *cells, float *lum_buf, int cols, int rows,
                               double t, double tilt_deg) {
    clear_grid(cells, lum_buf, cols * rows);

    const double cx = cols * 0.50;
    const double cy = rows * 0.38;
    const double aspect = g_aspect;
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

                RGB c_vio = lut_lookup(VIOLET_LUT, (float)lum);
                RGB c_cya = lut_lookup(CYAN_LUT, (float)lum);
                float mix = (float)(frac * 0.85 + fabs(u_w) * 0.25);
                RGB col = lerp_rgb_f(c_vio, c_cya, mix);
                plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)lum);
            }
        }
    }

    /* 4. Translucent 3D bioluminescent umbrella bell (tight bounding box!). */
    const float f_cx = (float)cx, f_cy = (float)cy;
    const float inv_aspect = (float)(1.0 / aspect);
    const float f_inv_r = (float)inv_r;
    const float f_cos_t = (float)cos_t, f_sin_t = (float)sin_t;
    const float inv_bell_rx = (float)(1.0 / bell_rx);
    const float inv_bell_ry = (float)(1.0 / bell_ry);
    const float min_ly = (float)(-bell_ry * 1.06);
    const float max_lx = (float)(bell_rx * 1.08);

    int r_pad = (int)(bell_r * 1.30) + 2;
    int c_pad = (int)(bell_r * aspect * 1.30) + 2;
    int row_min = (int)cy - r_pad; if (row_min < 0) row_min = 0;
    int row_max = (int)cy + r_pad; if (row_max > rows) row_max = rows;
    int col_min = (int)cx - c_pad; if (col_min < 0) col_min = 0;
    int col_max = (int)cx + c_pad; if (col_max > cols) col_max = cols;

    for (int row = row_min; row < row_max; row++) {
        float dy = ((float)row + 0.5f) - f_cy;
        int row_off = row * cols;
        for (int col = col_min; col < col_max; col++) {
            float dx = (((float)col + 0.5f) - f_cx) * inv_aspect;
            float lx = (dx * f_cos_t + dy * f_sin_t) * f_inv_r;
            float ly = (-dx * f_sin_t + dy * f_cos_t) * f_inv_r;

            if (ly < min_ly || ly > 0.28f || fabsf(lx) > max_lx) continue;

            float nx = lx * inv_bell_rx;
            float edge_taper = 1.0f - nx * nx;
            if (edge_taper < 0.0f) edge_taper = 0.0f;
            float rim_y = 0.08f + 0.065f * cosf(lx * 9.5f) * edge_taper;
            if (ly > rim_y) continue;

            float ny = ly * inv_bell_ry;
            float dome_d = sqrtf(nx * nx + (ny < 0.0f ? ny * ny : 0.0f));
            if (dome_d > 1.0f) continue;

            float z_sq = 1.0f - dome_d * dome_d;
            float z_surf = z_sq > 0.0f ? sqrtf(z_sq) : 0.0f;
            float fresnel = powf(1.0f - z_surf, 1.45f);

            float rim_dist = fabsf(ly - rim_y);
            float rim_glow = expf(-(rim_dist * 14.0f) * (rim_dist * 14.0f)) * 0.92f;

            float rib_den = -ny + 0.35f;
            if (rib_den < 0.08f) rib_den = 0.08f;
            float rib_ang = atan2f(nx, rib_den);
            float rib_c = 0.5f + 0.5f * cosf(rib_ang * 14.0f);
            float ribs = (rib_c * rib_c * rib_c) * (0.28f + 0.45f * (1.0f - dome_d));

            float cx_core = nx * 1.45f;
            float cy_core = (ny + 0.22f) * 1.8f;
            float core_d2 = cx_core * cx_core + cy_core * cy_core;
            float core_glow = expf(-core_d2 * 2.8f) * 0.82f;

            float lum = fresnel * 0.95f;
            if (rim_glow > lum) lum = rim_glow;
            if (ribs + 0.18f > lum) lum = ribs + 0.18f;
            if (core_glow > lum) lum = core_glow;
            if (lum > 1.0f) lum = 1.0f;
            if (lum < 0.12f) continue;

            char ch;
            if (dome_d > 0.90f && ny < 0.05f) {
                float tang = atan2f(dx, -dy);
                float a_norm = fmodf(fmodf(tang, (float)M_PI) + (float)M_PI, (float)M_PI);
                if (a_norm < 0.39f || a_norm >= 2.75f) ch = '-';
                else if (a_norm < 1.18f) ch = '\\';
                else if (a_norm < 1.96f) ch = '|';
                else ch = '/';
            } else if (rim_glow > 0.65f) {
                ch = (col % 2 == 0) ? '~' : '=';
            } else {
                int jitter = (col * 13 + row * 29) & 1;
                int r_idx = (int)(lum * (float)JF_RAMP_MAX) - jitter;
                if (r_idx < 1) r_idx = 1;
                if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
                ch = JF_RAMP[r_idx];
            }

            RGB c_cyan = lut_lookup(CYAN_LUT, lum);
            RGB c_vio = lut_lookup(VIOLET_LUT, lum + 0.1f);
            float vio_mix = core_glow * 1.15f - fresnel * 0.45f;
            RGB col_rgb = lerp_rgb_f(c_cyan, c_vio, vio_mix);

            int idx = row_off + col;
            cells[idx].ch = ch;
            cells[idx].r = col_rgb.r;
            cells[idx].g = col_rgb.g;
            cells[idx].b = col_rgb.b;
            lum_buf[idx] = lum;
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
    const double aspect = g_aspect;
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
    const RGB *main_lut = is_gold ? KOI_GOLD_LUT : CYAN_LUT;
    const RGB *accent_lut = is_gold ? KOI_RUBY_LUT : VIOLET_LUT;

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
        RGB col = lerp_rgb_f(lut_lookup(KOI_RIPPLE_LUT, (float)lum),
                             lut_lookup(main_lut, (float)lum), (float)(0.45 * (1.0 - wf)));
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
                RGB col = lerp_rgb_f(lut_lookup(main_lut, (float)lum),
                                     lut_lookup(accent_lut, (float)lum), (float)(0.22 + 0.45 * kf));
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
            RGB col = lut_lookup(main_lut, (float)(lum + 0.15));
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
                RGB col = lerp_rgb_f(lut_lookup(main_lut, (float)lum),
                                     lut_lookup(accent_lut, (float)lum), (float)(0.18 + 0.55 * tu));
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

            RGB c_main = lut_lookup(main_lut, (float)lum);
            RGB c_acc = lut_lookup(accent_lut, (float)lum);
            RGB col = lerp_rgb_f(c_main, c_acc, (float)(spot_mix * 0.78));
            plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, (float)lum);
        }
    }
}

static void generate_twin_koi(Cell *cells, float *lum_buf, int cols, int rows, double t) {
    clear_grid(cells, lum_buf, cols * rows);

    const double cx = cols * 0.50;
    const double cy = rows * 0.50;
    const double aspect = g_aspect;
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
            RGB col = lut_lookup(KOI_RIPPLE_LUT, (float)(lum * 1.5));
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
 * Scene 4: Rotating 3D Earth (Pre-Baked Equirectangular World + Sphere Cache)
 * ============================================================================ */

enum {
    EARTH_TEX_W = 512,
    EARTH_TEX_H = 256,
    EARTH_CLD_W = 256,
    EARTH_CLD_H = 128
};

enum EarthBiome {
    BIOME_SEA  = 0,
    BIOME_LAND = 1,
    BIOME_SAND = 2,
    BIOME_ICE  = 3
};

typedef struct {
    int32_t idx;
    uint16_t u0;       /* Precomputed longitude texel [0..511] */
    uint16_t v0;       /* Precomputed latitude texel [0..255] */
    uint16_t cu0;      /* Cloud longitude texel [0..255] */
    uint16_t cv0;      /* Cloud latitude texel [0..127] */
    float lum;         /* Sun dot product [-1..1] */
    float spec;        /* Ocean specular glint [0..1] */
    float atmo;        /* Fresnel atmospheric rim glow [0..1] */
} EarthPixel;

typedef struct {
    int32_t idx;
    char ch;
    uint8_t r;
    uint8_t g;
    uint8_t b;
} EarthHalo;

typedef struct {
    EarthPixel *pixels;
    int pixel_count;
    EarthHalo *halo;
    int halo_count;
    BhStar stars[200];
    int star_count;
    /* Packed world texel: bits 0..1 = biome, bits 2..6 = height/shade (0..31), bit 7 = city */
    uint8_t *world_tex;
    uint8_t *cloud_tex;
    RGB sea_lut[64];
    RGB land_lut[64];
    RGB sand_lut[64];
    RGB atmo_lut[64];
} EarthCache;

static inline float earth_hash3(int x, int y, int z, int seed) {
    uint32_t h = (uint32_t)(x * 374761393 + y * 668265263 + z * 2147483647 + seed * 1274126177);
    h = (h ^ (h >> 13)) * 1274126177u;
    h ^= (h >> 16);
    return (float)(h & 0xFFFFu) / 65535.0f;
}

static float earth_noise3(float x, float y, float z, int seed) {
    int ix = (int)floorf(x), iy = (int)floorf(y), iz = (int)floorf(z);
    float fx = x - (float)ix, fy = y - (float)iy, fz = z - (float)iz;
    fx = fx * fx * (3.0f - 2.0f * fx);
    fy = fy * fy * (3.0f - 2.0f * fy);
    fz = fz * fz * (3.0f - 2.0f * fz);

    float c000 = earth_hash3(ix,     iy,     iz,     seed);
    float c100 = earth_hash3(ix + 1, iy,     iz,     seed);
    float c010 = earth_hash3(ix,     iy + 1, iz,     seed);
    float c110 = earth_hash3(ix + 1, iy + 1, iz,     seed);
    float c001 = earth_hash3(ix,     iy,     iz + 1, seed);
    float c101 = earth_hash3(ix + 1, iy,     iz + 1, seed);
    float c011 = earth_hash3(ix,     iy + 1, iz + 1, seed);
    float c111 = earth_hash3(ix + 1, iy + 1, iz + 1, seed);

    float x00 = c000 + (c100 - c000) * fx;
    float x10 = c010 + (c110 - c010) * fx;
    float x01 = c001 + (c101 - c001) * fx;
    float x11 = c011 + (c111 - c011) * fx;
    float y0 = x00 + (x10 - x00) * fy;
    float y1 = x01 + (x11 - x01) * fy;
    return y0 + (y1 - y0) * fz;
}

static float earth_fbm3(float x, float y, float z, int octaves, int seed) {
    float sum = 0.0f, amp = 0.5f, norm = 0.0f;
    for (int o = 0; o < octaves; o++) {
        sum += amp * earth_noise3(x, y, z, seed + o * 17);
        norm += amp;
        x *= 2.03f; y *= 2.03f; z *= 2.03f;
        amp *= 0.5f;
    }
    return sum / norm;
}

static void build_earth_cache(EarthCache *ec, int cols, int rows) {
    memset(ec, 0, sizeof(*ec));

    static const RGB SEA_STOPS[5]  = {{4, 16, 48}, {10, 42, 106}, {20, 80, 168}, {42, 122, 208}, {98, 168, 236}};
    static const RGB LAND_STOPS[5] = {{12, 42, 16}, {30, 90, 34}, {58, 138, 52}, {106, 172, 72}, {168, 200, 112}};
    static const RGB SAND_STOPS[4] = {{74, 52, 24}, {154, 120, 64}, {216, 184, 120}, {240, 220, 168}};
    static const RGB ATMO_STOPS[4] = {{10, 42, 106}, {28, 96, 202}, {68, 152, 244}, {152, 212, 255}};

    for (int i = 0; i < 64; i++) {
        double u = (double)i / 63.0;
        ec->sea_lut[i]  = sample_stops(SEA_STOPS, 5, u);
        ec->land_lut[i] = sample_stops(LAND_STOPS, 5, u);
        ec->sand_lut[i] = sample_stops(SAND_STOPS, 4, u);
        ec->atmo_lut[i] = sample_stops(ATMO_STOPS, 4, u);
    }

    /* 1. Bake 512x256 seamless spherical 3D FBM world texture (continents, deserts, ice, cities). */
    ec->world_tex = malloc((size_t)(EARTH_TEX_W * EARTH_TEX_H));
    ec->cloud_tex = malloc((size_t)(EARTH_CLD_W * EARTH_CLD_H));
    if (!ec->world_tex || !ec->cloud_tex) return;

    for (int v = 0; v < EARTH_TEX_H; v++) {
        float lat_a = (((float)v + 0.5f) / (float)EARTH_TEX_H - 0.5f) * (float)M_PI;
        float by = sinf(lat_a);
        float r_lat = cosf(lat_a);
        float abs_lat = fabsf(by);
        int row_off = v * EARTH_TEX_W;

        for (int u = 0; u < EARTH_TEX_W; u++) {
            float lon_a = ((float)u / (float)EARTH_TEX_W) * (float)(2.0 * M_PI);
            float bx = r_lat * cosf(lon_a);
            float bz = r_lat * sinf(lon_a);

            float h = earth_fbm3(bx * 1.65f + 3.1f, by * 1.65f + 1.7f, bz * 1.65f + 2.3f, 4, 11);
            bool is_land = h > 0.515f;
            bool is_ice = (abs_lat > 0.86f) || (abs_lat > 0.74f && is_land);
            bool is_sand = false;
            if (is_land && !is_ice && abs_lat < 0.48f) {
                float dry = earth_fbm3(bx * 2.4f + 7.0f, by * 2.4f, bz * 2.4f + 4.0f, 2, 37);
                is_sand = dry > 0.56f;
            }

            uint8_t biome = is_ice ? BIOME_ICE : (is_sand ? BIOME_SAND : (is_land ? BIOME_LAND : BIOME_SEA));
            int h_q = (int)(clampd(h, 0.0, 1.0) * 31.0);
            uint8_t city_bit = 0;
            if (is_land && !is_ice && abs_lat < 0.68f) {
                float c_n = earth_fbm3(bx * 11.5f, by * 11.5f, bz * 11.5f, 2, 71);
                float coast = (h < 0.62f) ? 0.04f : 0.0f;
                if (c_n + coast > 0.65f) city_bit = 0x80u;
            }
            ec->world_tex[row_off + u] = (uint8_t)((biome & 3u) | ((h_q & 31) << 2) | city_bit);
        }
    }

    /* 2. Bake 256x128 drifting swirling cloud layer. */
    for (int v = 0; v < EARTH_CLD_H; v++) {
        float lat_a = (((float)v + 0.5f) / (float)EARTH_CLD_H - 0.5f) * (float)M_PI;
        float by = sinf(lat_a);
        float r_lat = cosf(lat_a);
        int row_off = v * EARTH_CLD_W;

        for (int u = 0; u < EARTH_CLD_W; u++) {
            float lon_a = ((float)u / (float)EARTH_CLD_W) * (float)(2.0 * M_PI);
            float bx = r_lat * cosf(lon_a);
            float bz = r_lat * sinf(lon_a);
            float cl = earth_fbm3(bx * 2.6f + 1.2f, by * 3.8f - 0.8f, bz * 2.6f + 4.5f, 3, 97);
            float val = (cl - 0.54f) * 3.8f;
            if (val < 0.0f) val = 0.0f;
            if (val > 1.0f) val = 1.0f;
            ec->cloud_tex[row_off + u] = (uint8_t)(val * 255.0f);
        }
    }

    /* 3. Precompute sphere & atmosphere halo pixels for current terminal size. */
    const double cx = cols * 0.50;
    const double cy = rows * 0.50;
    const double aspect = g_aspect;
    double r1 = rows * 0.40;
    double r2 = (cols / aspect) * 0.25;
    const double R = r1 < r2 ? r1 : r2;
    const double inv_R = 1.0 / (R > 1.0 ? R : 1.0);

    /* Sun direction (upper-left-front) */
    const double l_len = sqrt(0.78 * 0.78 + 0.24 * 0.24 + 0.58 * 0.58);
    const double lx = -0.78 / l_len, ly = -0.24 / l_len, lz = 0.58 / l_len;
    /* Earth's 23.4-deg axial tilt */
    const double tilt = 0.4084;
    const double ct = cos(tilt), st = sin(tilt);

    /* Deep-space twinkling stars outside the globe + atmosphere halo. */
    for (int i = 0; i < 200; i++) {
        int px = (int)((((i * 131 + 17) % 997) / 997.0) * cols);
        int py = (int)((((i * 73 + 29) % 991) / 991.0) * rows);
        if ((unsigned)px >= (unsigned)cols || (unsigned)py >= (unsigned)rows) continue;
        double dx = ((px + 0.5) - cx) / aspect;
        double dy = (py + 0.5) - cy;
        if (hypot(dx, dy) * inv_R < 1.13) continue;
        BhStar *st_p = &ec->stars[ec->star_count++];
        st_p->idx = py * cols + px;
        st_p->phase = (float)(((i * 19) % 100) / 14.0);
        RGB tint = (i % 5 == 0) ? (RGB){242, 248, 255}
                 : ((i % 2 == 0) ? (RGB){165, 212, 255} : (RGB){208, 196, 255});
        st_p->r = tint.r; st_p->g = tint.g; st_p->b = tint.b;
    }

    int pix_cap = (cols * rows) / 2 + 256;
    int halo_cap = (cols + rows) * 16 + 256;
    ec->pixels = malloc((size_t)pix_cap * sizeof(EarthPixel));
    ec->halo = malloc((size_t)halo_cap * sizeof(EarthHalo));
    if (!ec->pixels || !ec->halo) return;

    int r_pad = (int)(R * 1.14) + 2;
    int c_pad = (int)(R * aspect * 1.14) + 2;
    int r0 = (int)cy - r_pad; if (r0 < 0) r0 = 0;
    int r1_i = (int)cy + r_pad; if (r1_i > rows) r1_i = rows;
    int c0 = (int)cx - c_pad; if (c0 < 0) c0 = 0;
    int c1_i = (int)cx + c_pad; if (c1_i > cols) c1_i = cols;

    for (int row = r0; row < r1_i; row++) {
        double dy = (row + 0.5) - cy;
        double ny = dy * inv_R;
        int row_off = row * cols;

        for (int col = c0; col < c1_i; col++) {
            double dx = ((col + 0.5) - cx) / aspect;
            double nx = dx * inv_R;
            double d2 = nx * nx + ny * ny;
            if (d2 >= 1.11 * 1.11) continue;

            if (d2 >= 1.0) {
                /* Thin glowing blue Rayleigh atmosphere halo around the lit limb! */
                double d = sqrt(d2);
                double glow = (1.11 - d) / 0.11;
                double lit = clampd(0.32 + (nx * lx + ny * ly) / d * 0.85, 0.0, 1.0);
                double a_val = glow * glow * lit;
                if (a_val < 0.07) continue;
                if (ec->halo_count >= halo_cap) {
                    halo_cap *= 2;
                    EarthHalo *g = realloc(ec->halo, (size_t)halo_cap * sizeof(EarthHalo));
                    if (!g) break;
                    ec->halo = g;
                }
                RGB acol = ec->atmo_lut[(int)(clampd(a_val * 1.35, 0.0, 1.0) * 63.0)];
                EarthHalo *hp = &ec->halo[ec->halo_count++];
                hp->idx = row_off + col;
                hp->ch = (a_val > 0.45) ? ':' : '.';
                hp->r = (uint8_t)(acol.r * clampd(a_val * 1.4, 0.25, 1.0));
                hp->g = (uint8_t)(acol.g * clampd(a_val * 1.4, 0.25, 1.0));
                hp->b = (uint8_t)(acol.b * clampd(a_val * 1.4, 0.25, 1.0));
                continue;
            }

            double nz = sqrt(1.0 - d2);
            double lum = nx * lx + ny * ly + nz * lz;

            /* Undo axial tilt so pole is aligned with Y, then precompute (lon0, lat)! */
            double ax = nx * ct + ny * st;
            double ay = -nx * st + ny * ct;
            double lon0 = atan2(nz, ax); /* [-pi..pi] */
            if (lon0 < 0.0) lon0 += 2.0 * M_PI;
            double lat_a = asin(clampd(ay, -1.0, 1.0)); /* [-pi/2..pi/2] */

            int u0 = (int)((lon0 / (2.0 * M_PI)) * EARTH_TEX_W) & (EARTH_TEX_W - 1);
            int v0 = (int)(((lat_a / M_PI) + 0.5) * EARTH_TEX_H);
            if (v0 < 0) v0 = 0;
            if (v0 >= EARTH_TEX_H) v0 = EARTH_TEX_H - 1;

            int cu0 = (int)((lon0 / (2.0 * M_PI)) * EARTH_CLD_W) & (EARTH_CLD_W - 1);
            int cv0 = (int)(((lat_a / M_PI) + 0.5) * EARTH_CLD_H);
            if (cv0 < 0) cv0 = 0;
            if (cv0 >= EARTH_CLD_H) cv0 = EARTH_CLD_H - 1;

            if (ec->pixel_count >= pix_cap) {
                pix_cap *= 2;
                EarthPixel *g = realloc(ec->pixels, (size_t)pix_cap * sizeof(EarthPixel));
                if (!g) break;
                ec->pixels = g;
            }
            EarthPixel *ep = &ec->pixels[ec->pixel_count++];
            ep->idx = row_off + col;
            ep->u0 = (uint16_t)u0;
            ep->v0 = (uint16_t)v0;
            ep->cu0 = (uint16_t)cu0;
            ep->cv0 = (uint16_t)cv0;
            ep->lum = (float)lum;
            ep->spec = (lum > 0.0) ? (float)pow(lum, 10.0) : 0.0f;
            ep->atmo = (float)(pow(1.0 - nz, 2.5) * clampd(lum + 0.35, 0.0, 1.0));
        }
    }

    if (ec->pixel_count > 0) {
        EarthPixel *s = realloc(ec->pixels, (size_t)ec->pixel_count * sizeof(EarthPixel));
        if (s) ec->pixels = s;
    }
    if (ec->halo_count > 0) {
        EarthHalo *s = realloc(ec->halo, (size_t)ec->halo_count * sizeof(EarthHalo));
        if (s) ec->halo = s;
    }
}

static void free_earth_cache(EarthCache *ec) {
    free(ec->pixels);
    free(ec->halo);
    free(ec->world_tex);
    free(ec->cloud_tex);
    memset(ec, 0, sizeof(*ec));
}

static void generate_earth_fast(Cell *cells, const EarthCache *ec, int cols, int rows, float t) {
    const Cell empty = {' ', 0, 0, 0};
    int total = cols * rows;
    for (int i = 0; i < total; i++) {
        cells[i] = empty;
    }

    /* 1. Twinkling deep-space stars. */
    const float t_star = t * 1.4f;
    for (int i = 0; i < ec->star_count; i++) {
        const BhStar *st = &ec->stars[i];
        float tw = 0.5f + 0.5f * sinf(t_star + st->phase);
        if (tw < 0.28f) continue;
        float b = 0.42f + 0.58f * tw;
        Cell *dst = &cells[st->idx];
        dst->ch = (tw > 0.88f) ? '*' : ((tw > 0.62f) ? '+' : '.');
        dst->r = (uint8_t)(st->r * b);
        dst->g = (uint8_t)(st->g * b);
        dst->b = (uint8_t)(st->b * b);
    }

    /* 2. Static glowing blue atmosphere halo. */
    const int hn = ec->halo_count;
    const EarthHalo *halo = ec->halo;
    for (int i = 0; i < hn; i++) {
        Cell *dst = &cells[halo[i].idx];
        dst->ch = halo[i].ch;
        dst->r = halo[i].r;
        dst->g = halo[i].g;
        dst->b = halo[i].b;
    }

    /* 3. Spinning 3D Globe: pure integer longitude shift (ZERO trig per pixel!). */
    const int u_shift = (int)(t * 18.0f) & (EARTH_TEX_W - 1);
    const int cu_shift = (int)(t * 11.5f) & (EARTH_CLD_W - 1); /* Clouds drift slightly slower */
    const int n = ec->pixel_count;
    const EarthPixel *pixels = ec->pixels;
    const uint8_t *wtex = ec->world_tex;
    const uint8_t *ctex = ec->cloud_tex;

    for (int i = 0; i < n; i++) {
        const EarthPixel *ep = &pixels[i];
        int u = (ep->u0 + u_shift) & (EARTH_TEX_W - 1);
        uint8_t packed = wtex[((int)ep->v0 * EARTH_TEX_W) + u];
        uint8_t biome = packed & 3u;
        float h_val = (float)((packed >> 2) & 31u) * (1.0f / 31.0f);
        bool has_city = (packed & 0x80u) != 0;

        float lum = ep->lum;
        Cell *dst = &cells[ep->idx];

        /* Night side: dark midnight blue/green globe + sparkling golden city lights! */
        if (lum < -0.06f) {
            if (has_city) {
                float glow = (lum < -0.22f) ? 1.0f : ((-lum - 0.06f) / 0.16f);
                dst->ch = (h_val > 0.58f && glow > 0.7f) ? '*' : ((glow > 0.45f) ? '+' : '.');
                dst->r = (uint8_t)(195.0f + 60.0f * glow);
                dst->g = (uint8_t)(138.0f + 78.0f * glow);
                dst->b = (uint8_t)(42.0f + 68.0f * glow);
            } else if (biome != BIOME_SEA) {
                dst->ch = ':';
                dst->r = 16; dst->g = 32; dst->b = 28;
            } else {
                dst->ch = '.';
                dst->r = 10; dst->g = 20; dst->b = 46;
            }
            continue;
        }

        /* Twilight sunset terminator band (warm amber-crimson rim between day and night) */
        if (lum < 0.06f) {
            float tf = (lum + 0.06f) * (1.0f / 0.12f);
            dst->ch = (tf > 0.5f) ? 'r' : ':';
            dst->r = (uint8_t)(72.0f + 135.0f * tf);
            dst->g = (uint8_t)(32.0f + 72.0f * tf);
            dst->b = (uint8_t)(22.0f + 30.0f * tf);
            continue;
        }

        float s = lum * 1.12f + 0.14f;
        if (s > 1.0f) s = 1.0f;

        /* Drifting bright white clouds */
        int cu = (ep->cu0 + cu_shift) & (EARTH_CLD_W - 1);
        uint8_t cl_b = ctex[((int)ep->cv0 * EARTH_CLD_W) + cu];
        if (cl_b > 96) {
            float cf = (float)cl_b * (1.0f / 255.0f);
            float clum = s * (0.55f + 0.45f * cf);
            int r_idx = (int)(clum * (float)JF_RAMP_MAX);
            if (r_idx < 2) r_idx = 2;
            if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
            dst->ch = JF_RAMP[r_idx];
            uint8_t v = (uint8_t)(120.0f + 135.0f * clum);
            dst->r = (uint8_t)(v * 0.94f);
            dst->g = (uint8_t)(v * 0.97f);
            dst->b = v;
            continue;
        }

        /* Surface biome shading + blue atmospheric Fresnel limb scattering */
        RGB col;
        float shade = s;
        if (biome == BIOME_ICE) {
            uint8_t v = (uint8_t)(155.0f + 100.0f * s);
            col = (RGB){(uint8_t)(v * 0.92f), (uint8_t)(v * 0.97f), v};
            shade = 0.72f + 0.28f * s;
        } else if (biome == BIOME_SAND) {
            int li = (int)(s * 63.0f);
            col = ec->sand_lut[li];
        } else if (biome == BIOME_LAND) {
            float l_s = s * (0.68f + 0.55f * h_val);
            if (l_s > 1.0f) l_s = 1.0f;
            col = ec->land_lut[(int)(l_s * 63.0f)];
            shade = l_s;
        } else {
            float sea_s = s * 0.78f + ep->spec * 0.45f;
            if (sea_s > 1.0f) sea_s = 1.0f;
            col = ec->sea_lut[(int)(sea_s * 63.0f)];
            shade = sea_s;
        }

        /* Blend subtle electric-blue atmosphere glow along the curved horizon */
        if (ep->atmo > 0.08f) {
            float af = ep->atmo * 0.75f;
            if (af > 0.75f) af = 0.75f;
            col = lerp_rgb_f(col, (RGB){110, 188, 255}, af);
            if (shade < af) shade = af;
        }

        int r_idx = (int)(shade * (float)JF_RAMP_MAX);
        if (r_idx < 1) r_idx = 1;
        if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
        dst->ch = JF_RAMP[r_idx];
        dst->r = col.r;
        dst->g = col.g;
        dst->b = col.b;
    }
}

/* ============================================================================
 * Scene 5: Moonlit Seascape & Flowing Pink Banner (3D Cloth Waves + Ocean)
 * ============================================================================ */

static inline RGB silver_col(float lum) {
    if (lum < 0.0f) lum = 0.0f;
    if (lum > 1.0f) lum = 1.0f;
    uint8_t r = (uint8_t)(28.0f + 216.0f * lum);
    uint8_t g = (uint8_t)(30.0f + 218.0f * lum);
    uint8_t b = (uint8_t)(36.0f + 219.0f * lum);
    return (RGB){r, g, b};
}

static void banner_draw_rope(Cell *cells, float *lum_buf, int cols, int rows,
                             double x0, double y0, double x1, double y1,
                             double sag, float lum) {
    int steps = (int)(hypot(x1 - x0, (y1 - y0) * 1.65) * 1.4) + 2;
    for (int i = 0; i <= steps; i++) {
        double u = (double)i / (double)steps;
        double x = x0 + (x1 - x0) * u;
        double y = y0 + (y1 - y0) * u + sag * 4.0 * u * (1.0 - u);
        double dx = (x1 - x0);
        double dy = (y1 - y0) + sag * 4.0 * (1.0 - 2.0 * u);
        char ch = (fabs(dx) > fabs(dy) * 2.2) ? '-' : ((dx * dy > 0.0) ? '\\' : '/');
        if (i % 3 == 0) ch = '.';
        plot_max(cells, lum_buf, cols, rows, (int)llround(x), (int)llround(y),
                 ch, silver_col(lum), 0.72f);
    }
}

static void generate_bonsai(Cell *cells, float *lum_buf, int cols, int rows, double t) {
    clear_grid(cells, lum_buf, cols * rows);

    const double aspect = g_aspect;
    const int horizon = (int)(rows * 0.70);
    const double sea_h = (double)(rows - horizon);

    /* 1. Crisp Pinpoint Starfield + 5 Hero '+' Stars in pitch-black sky. */
    for (int i = 0; i < 120; i++) {
        int px = (int)((((i * 131 + 17) % 997) / 997.0) * cols);
        int py = (int)((((i * 73 + 29) % 991) / 991.0) * (horizon - 3));
        if ((unsigned)px >= (unsigned)cols || (unsigned)py >= (unsigned)horizon) continue;
        double tw = 0.5 + 0.5 * sin(t * 1.1 + i * 1.3);
        if (tw < 0.28) continue;
        float b = (float)(0.25 + 0.55 * tw);
        plot_max(cells, lum_buf, cols, rows, px, py, '.', silver_col(b), 0.25f * b);
    }
    const double hero_sx[5] = {0.06, 0.09, 0.47, 0.57, 0.91};
    const double hero_sy[5] = {0.05, 0.32, 0.09, 0.25, 0.14};
    for (int i = 0; i < 5; i++) {
        int px = (int)(cols * hero_sx[i]);
        int py = (int)(rows * hero_sy[i]);
        float tw = (float)(0.68 + 0.32 * sin(t * 1.6 + i * 2.1));
        plot_max(cells, lum_buf, cols, rows, px, py, '+', silver_col(tw), 0.60f);
    }

    /* 2. Large Luminous Full Moon (upper-right) with subtle lunar maria & soft halo. */
    const double moon_x = cols * 0.77;
    const double moon_y = rows * 0.22;
    const double moon_r = rows * 0.125;
    const int mr_pad = (int)(moon_r * 1.75) + 2;
    const int mc_pad = (int)(moon_r * aspect * 1.75) + 2;
    for (int r = (int)moon_y - mr_pad; r <= (int)moon_y + mr_pad; r++) {
        if ((unsigned)r >= (unsigned)horizon) continue;
        double dy = (r + 0.5) - moon_y;
        for (int c = (int)moon_x - mc_pad; c <= (int)moon_x + mc_pad; c++) {
            if ((unsigned)c >= (unsigned)cols) continue;
            double dx = ((c + 0.5) - moon_x) / aspect;
            double nx = dx / moon_r;
            double ny = dy / moon_r;
            double d = hypot(nx, ny);
            if (d > 1.70) continue;

            if (d <= 1.0) {
                double z = sqrt(clampd(1.0 - d * d, 0.0, 1.0));
                /* Delicate lunar maria (darker basalt plains) + spherical limb lighting */
                double maria = 0.5 + 0.30 * sin(nx * 4.2 + 0.7) * cos(ny * 3.8 - 0.5)
                             + 0.20 * sin((nx - ny) * 6.5 + 1.2);
                double crater = (maria > 0.62) ? (maria - 0.62) * 0.65 : 0.0;
                double rim = pow(1.0 - z, 1.6) * 0.22;
                float lum = (float)clampd(0.42 + 0.52 * pow(z, 0.55) - crater + rim, 0.30, 1.0);
                int jitter = (c * 13 + r * 29) & 1;
                int r_idx = (int)(lum * (float)JF_RAMP_MAX) - jitter;
                if (r_idx < 3) r_idx = 3;
                if (r_idx > JF_RAMP_MAX) r_idx = JF_RAMP_MAX;
                plot_max(cells, lum_buf, cols, rows, c, r, JF_RAMP[r_idx], silver_col(lum), 0.96f);
            } else {
                double glow = exp(-((d - 1.0) * 3.2) * ((d - 1.0) * 3.2)) * 0.30;
                if (glow > 0.045 && ((c + r) & 1) == 0) {
                    char ch = (glow > 0.16) ? ':' : '.';
                    plot_max(cells, lum_buf, cols, rows, c, r, ch, silver_col((float)(glow * 1.8)), (float)glow);
                }
            }
        }
    }

    /* 3. Faint Distant Horizon Cloud Banks & Silhouettes resting on the horizon. */
    for (int c = 0; c < cols; c++) {
        double u = (double)c / (double)cols;
        double h_cloud = 0.0;
        /* Left low coastal ridge + mid-right distant clouds */
        if (u < 0.34) {
            h_cloud = (rows * 0.09) * exp(-((u - 0.22) * (u - 0.22)) / 0.0045)
                    + (rows * 0.06) * exp(-((u - 0.03) * (u - 0.03)) / 0.0030);
        } else if (u > 0.54) {
            h_cloud = (rows * 0.07) * exp(-((u - 0.67) * (u - 0.67)) / 0.0025)
                    + (rows * 0.14) * exp(-((u - 0.96) * (u - 0.96)) / 0.0065);
        }
        h_cloud *= (0.72 + 0.28 * sin(u * 42.0 + cos(u * 17.0)));
        int ch_i = (int)h_cloud;
        for (int dy = 1; dy <= ch_i; dy++) {
            int r = horizon - dy;
            if (r < 0) break;
            if (((c + r * 2) % 2) != 0) continue;
            float lum = (float)(0.14 + 0.14 * (1.0 - (double)dy / (double)(ch_i + 1)));
            char ch = (dy == ch_i) ? '.' : ((c % 3 == 0) ? ':' : '-');
            plot_max(cells, lum_buf, cols, rows, c, r, ch, silver_col(lum), 0.28f);
        }
    }

    /* 4. Crisp Silver Horizon Line + Moonbeam Pyramid & Rolling Dark Ocean Waves! */
    for (int c = 0; c < cols; c++) {
        if (c < (int)(cols * 0.22)) continue;
        float h_lum = (fabs((double)c - moon_x) < cols * 0.14) ? 0.68f : 0.34f;
        plot_max(cells, lum_buf, cols, rows, c, horizon,
                 (c % 2 == 0) ? '-' : '.', silver_col(h_lum), 0.42f);
    }

    /* Subtle glowing moonlit haze pyramid rising just above the horizon beneath the moon */
    int pyr_h = (int)(rows * 0.12);
    for (int dy = 1; dy <= pyr_h; dy++) {
        int r = horizon - dy;
        double f = (double)dy / (double)pyr_h;
        double half_w = (cols * 0.055) * (1.0 - f * 0.88);
        int c0 = (int)(moon_x - half_w);
        int c1 = (int)(moon_x + half_w);
        for (int c = c0; c <= c1; c++) {
            if ((unsigned)c >= (unsigned)cols) continue;
            double edge = 1.0 - fabs((double)c - moon_x) / (half_w > 1.0 ? half_w : 1.0);
            float lum = (float)(0.26 + 0.56 * edge * (1.0 - 0.35 * f));
            char ch = (lum > 0.62f) ? '=' : ((lum > 0.42f) ? '-' : '.');
            plot_max(cells, lum_buf, cols, rows, c, r, ch, silver_col(lum), 0.52f);
        }
    }

    /* Rolling dark ocean wave crests + silver moonbeam + shimmering pink banner reflection! */
    const float f_cols = (float)cols, f_inv_cols = 1.0f / f_cols;
    const float f_moon_x = (float)moon_x, f_t = (float)t;
    for (int r = horizon + 1; r < rows; r++) {
        float depth = (float)(r - horizon) / (float)(sea_h > 1.0 ? sea_h : 1.0);
        float wave_y = depth * 18.0f;
        float crest_band = sinf(wave_y * 2.4f - f_t * 1.6f);
        float swell_f = 28.0f - 16.0f * depth;
        float swell_ph = sinf(wave_y * 0.8f) * 2.2f - f_t * (0.9f + depth * 0.7f);
        float chop_ph = -f_t * 1.8f + (float)r * 1.1f;
        float inv_mw = 1.0f / (f_cols * (0.040f + depth * 0.032f));
        float pink_cx = f_cols * (0.37f + 0.015f * sinf(f_t * 1.4f - depth * 3.0f));
        float inv_pw = 1.0f / (f_cols * (0.065f + depth * 0.045f));
        float pink_fade = 1.0f - 0.25f * depth;

        for (int c = 0; c < cols; c++) {
            float u = (float)c * f_inv_cols;
            float swell = sinf(u * swell_f + swell_ph);
            float chop  = cosf(u * 64.0f + chop_ph);
            float w = 0.55f * swell + 0.30f * crest_band + 0.15f * chop;

            float dx_m = fabsf((float)c - f_moon_x) * inv_mw;
            float moon_ref = (dx_m < 1.8f) ? expf(-(dx_m * dx_m) * 2.2f) : 0.0f;

            float dx_p = fabsf((float)c - pink_cx) * inv_pw;
            float pink_ref = (dx_p < 1.8f) ? expf(-(dx_p * dx_p) * 1.8f) * pink_fade : 0.0f;

            if (moon_ref > 0.22f && (w > 0.08f || ((r & 1) == 0 && w > -0.20f))) {
                float ww = w + 0.35f;
                if (ww < 0.0f) ww = 0.0f;
                if (ww > 1.0f) ww = 1.0f;
                float lum = moon_ref * (0.55f + 0.45f * ww);
                if (lum < 0.22f) lum = 0.22f;
                if (lum > 0.98f) lum = 0.98f;
                char ch = (lum > 0.78f) ? '=' : ((lum > 0.50f) ? '-' : '.');
                plot_max(cells, lum_buf, cols, rows, c, r, ch, silver_col(lum), 0.62f * lum);
            } else if (pink_ref > 0.24f && w > 0.16f) {
                float lum = pink_ref * (0.50f + 0.50f * w);
                if (lum < 0.18f) lum = 0.18f;
                if (lum > 0.88f) lum = 0.88f;
                char ch = (lum > 0.58f) ? '=' : ((lum > 0.36f) ? '-' : '.');
                plot_max(cells, lum_buf, cols, rows, c, r, ch,
                         lut_lookup(SAKURA_LUT, lum), 0.56f * lum);
            } else if (w > 0.52f) {
                float lum = (w - 0.50f) * 1.55f * (0.35f + 0.65f * depth);
                if (lum < 0.12f) lum = 0.12f;
                if (lum > 0.62f) lum = 0.62f;
                char ch = (lum > 0.42f) ? '~' : ((lum > 0.25f) ? '-' : '.');
                plot_max(cells, lum_buf, cols, rows, c, r, ch, silver_col(lum), 0.36f * lum);
            }
        }
    }

    /* 5. Rocky Left Shore & Foreground Silhouetted Sea Rocks. */
    int shore_w = (int)(cols * 0.28);
    for (int c = 0; c < shore_w; c++) {
        double u = (double)c / (double)shore_w;
        int top_r = horizon - (int)((1.0 - u) * (1.0 - u) * (rows * 0.085))
                  + (int)(sin(u * 18.0) * 1.2);
        int bot_r = horizon + (int)((1.0 - u) * (rows * 0.075));
        for (int r = top_r; r <= bot_r; r++) {
            if ((unsigned)r >= (unsigned)rows) continue;
            if (r == top_r) {
                float lit = (float)(0.42 + 0.35 * (1.0 - u));
                RGB rim = lerp_rgb_f(silver_col(lit), lut_lookup(SAKURA_LUT, 0.62f), 0.28f);
                plot_max(cells, lum_buf, cols, rows, c, r, (c % 2 == 0) ? '_' : '~', rim, 0.82f);
            } else if (((c + r * 3) % 3) == 0) {
                float lit = (float)(0.14 + 0.16 * (1.0 - (double)(r - top_r) / (double)(bot_r - top_r + 1)));
                plot_max(cells, lum_buf, cols, rows, c, r, ':', silver_col(lit), 0.68f);
            }
        }
    }

    /* 6. Tilted Wooden Mast + Rope Lashings + Catenary Guy-Wires! */
    const double mast_bx = cols * 0.142;
    const double mast_by = (double)horizon + rows * 0.015;
    const double mast_tx = cols * 0.196;
    const double mast_ty = rows * 0.095;

    /* Two taut guy-wires anchoring the mast to the left shore + right brace */
    banner_draw_rope(cells, lum_buf, cols, rows,
                     mast_bx + (mast_tx - mast_bx) * 0.56, mast_by + (mast_ty - mast_by) * 0.56,
                     cols * 0.062, (double)horizon - rows * 0.045, rows * 0.025, 0.52f);
    banner_draw_rope(cells, lum_buf, cols, rows,
                     mast_bx + (mast_tx - mast_bx) * 0.36, mast_by + (mast_ty - mast_by) * 0.36,
                     cols * 0.095, (double)horizon - rows * 0.020, rows * 0.018, 0.44f);
    banner_draw_rope(cells, lum_buf, cols, rows,
                     mast_bx + (mast_tx - mast_bx) * 0.24, mast_by + (mast_ty - mast_by) * 0.24,
                     cols * 0.180, (double)horizon + rows * 0.010, rows * 0.010, 0.40f);

    /* Tapered tilted wooden mast with 3 rope-lashing bands & top finial */
    int mast_steps = (int)(mast_by - mast_ty) * 2 + 4;
    for (int i = 0; i <= mast_steps; i++) {
        double f = (double)i / (double)mast_steps; /* 0 = base, 1 = top */
        double mx = mast_bx + (mast_tx - mast_bx) * f;
        double my = mast_by + (mast_ty - mast_by) * f;
        int sr = (int)llround(my);
        int sc = (int)llround(mx);
        int hw = (int)llround((1.0 - 0.48 * f) * (cols * 0.0055));
        if (hw < 1) hw = 1;

        bool is_lash = (fabs(f - 0.24) < 0.020) || (fabs(f - 0.56) < 0.020) || (fabs(f - 0.95) < 0.022);
        for (int dx = -hw - (is_lash ? 1 : 0); dx <= hw + (is_lash ? 1 : 0); dx++) {
            double a = (double)dx / (double)(hw + 1);
            float lit = (float)clampd(0.32 + 0.42 * (1.0 - fabs(a)) + 0.25 * a, 0.18, 0.94);
            char ch = is_lash ? '=' : ((abs(dx) == hw) ? '|' : ((i % 4 == 0) ? ':' : 'i'));
            RGB col = lerp_rgb_f(silver_col(lit), (RGB){215, 168, 165}, 0.22f);
            plot_max(cells, lum_buf, cols, rows, sc + dx, sr, ch, col, 0.92f);
        }
    }
    /* Finial orb at top of mast */
    plot_max(cells, lum_buf, cols, rows, (int)llround(mast_tx), (int)llround(mast_ty) - 1, 'o', silver_col(0.88f), 0.96f);

    /* 7. HERO: 3D Fluttering Tattered Pink Silk Banner (Traveling Diagonal Cloth Waves!). */
    const float flag_len_x = (float)cols * 0.34f;
    const float flag_top_f = 0.95f;
    const float flag_bot_f = 0.54f;
    const int u_steps = (int)(flag_len_x * 1.15f);
    const int v_steps = (int)((float)(mast_by - mast_ty) * (flag_top_f - flag_bot_f) * 1.45f);
    const float inv_us = 1.0f / (float)(u_steps > 1 ? u_steps : 1);
    const float inv_vs = 1.0f / (float)(v_steps > 1 ? v_steps : 1);
    const float f_rows = (float)rows;
    const float f_mbx = (float)mast_bx, f_mby = (float)mast_by;
    const float f_mdx = (float)(mast_tx - mast_bx), f_mdy = (float)(mast_ty - mast_by);

    /* Precompute tattered max_u per v-row (avoids recomputing inside u loop!) */
    float max_u_row[256];
    int vs_clamped = v_steps < 255 ? v_steps : 255;
    for (int vi = 0; vi <= vs_clamped; vi++) {
        float v = (float)vi * inv_vs;
        float mu;
        if (v < 0.30f) {
            float s = v / 0.30f;
            mu = 0.58f + 0.14f * sinf(s * (float)M_PI);
        } else if (v < 0.37f) {
            float s = (v - 0.30f) / 0.07f;
            mu = 0.56f - 0.14f * sinf(s * (float)M_PI);
        } else if (v < 0.66f) {
            float s = (v - 0.37f) / 0.29f;
            mu = 0.72f + 0.30f * powf(sinf(s * (float)M_PI), 0.75f);
        } else if (v < 0.73f) {
            float s = (v - 0.66f) / 0.07f;
            mu = 0.68f - 0.16f * sinf(s * (float)M_PI);
        } else {
            float s = (v - 0.73f) / 0.27f;
            mu = 0.70f + 0.28f * sinf(s * (float)M_PI * 0.92f);
        }
        mu += 0.03f * sinf(v * 34.0f) * sinf(v * 13.0f + 0.8f);
        max_u_row[vi] = mu;
    }

    for (int ui = 0; ui <= u_steps; ui++) {
        float u = (float)ui * inv_us;
        float env_u = 0.08f + 0.92f * powf(u, 0.85f);
        float droop_u = (f_rows * 0.18f) * powf(u, 1.38f);
        float gather = 0.78f + 0.22f * (u * 4.0f > 1.0f ? 1.0f : u * 4.0f);
        float ph1_u = u * 6.4f - f_t * 2.9f;
        float ph2_u = u * 11.2f - f_t * 4.6f;

        for (int vi = 0; vi <= vs_clamped; vi++) {
            float max_u = max_u_row[vi];
            if (u > max_u) continue;
            float v = (float)vi * inv_vs;

            float mf = flag_top_f - v * (flag_top_f - flag_bot_f);
            float ax = f_mbx + f_mdx * mf;
            float ay = f_mby + f_mdy * mf;

            float ph1 = ph1_u - v * 3.8f;
            float ph2 = ph2_u + v * 2.6f;
            float cph1 = cosf(ph1);
            float y_wave = sinf(ph1) * (f_rows * 0.052f) * env_u
                         + sinf(ph2) * (f_rows * 0.016f) * env_u;
            float droop = droop_u * (0.65f + 0.55f * v);
            float x_foreshort = flag_len_x * u * (1.0f - 0.055f * (1.0f - cph1) * env_u);

            int sc = (int)(ax + x_foreshort + 0.5f);
            int sr = (int)(ay + droop + y_wave + 0.5f);

            float fold_lit = 0.50f + 0.44f * cph1 + 0.18f * cosf(ph2);
            float hem_boost = (v < 0.04f || v > 0.96f || (max_u - u) < 0.035f) ? 0.22f : 0.0f;
            float lum = (fold_lit * gather) + hem_boost;
            if (lum < 0.06f) lum = 0.06f;
            if (lum > 1.0f) lum = 1.0f;

            char ch;
            if (lum > 0.84f) ch = 'o';
            else if (lum > 0.68f) ch = '=';
            else if (lum > 0.52f) ch = '-';
            else if (lum > 0.36f) ch = ':';
            else ch = '.';

            RGB col = lut_lookup(SAKURA_LUT, lum);
            if (lum > 0.86f) {
                col = lerp_rgb_f(col, (RGB){255, 236, 245}, (lum - 0.86f) * 5.0f);
            }
            plot_max(cells, lum_buf, cols, rows, sc, sr, ch, col, 0.90f + 0.15f * lum);
        }
    }
}

/* ============================================================================
 * Scene 6: Bioluminescent Fern Fronds (Recursive Fractal Fiddleheads)
 * ============================================================================ */

static inline char fern_dir_ch(double c, double s) {
    double ac = fabs(c), as = fabs(s);
    if (ac < 0.36) return '|';
    if (as < 0.32) return '-';
    return (c * s > 0.0) ? '/' : '\\';
}

static void fern_walk(Cell *cells, float *lum_buf, int cols, int rows,
                      double base_y, double aspect,
                      double x, double y, double ang, double len, double curl,
                      double side, int depth, double growth, double tip_boost) {
    int steps = (int)(len * (depth ? 1.85 : 2.15));
    if (steps < 4) steps = 4;
    double ds = len / (double)steps;
    double alt = 1.0;

    for (int i = 0; i < steps; i++) {
        double u = (double)i / (double)steps;
        ang += side * curl * (u * u * u) * 3.8 * ds / (len > 0.1 ? len : 0.1);
        double c = cos(ang), s = sin(ang);
        x += c * ds;
        y += s * ds;

        int sc = (int)llround(x * aspect);
        int sr = (int)llround(base_y - y);
        bool tip = (u > 0.78 && curl > 0.9);

        if (depth == 0) {
            float stem_lum = (float)(0.42 + 0.42 * u + (tip ? 0.16 : 0.0));
            if (stem_lum > 1.0f) stem_lum = 1.0f;
            plot_max(cells, lum_buf, cols, rows, sc, sr, fern_dir_ch(c, s),
                     lut_lookup(FERN_LUT, stem_lum), stem_lum + 0.15f);
            /* Slight stem thickness near the base */
            if (u < 0.45) {
                plot_max(cells, lum_buf, cols, rows, sc + 1, sr, fern_dir_ch(c, s),
                         lut_lookup(FERN_LUT, stem_lum * 0.85f), stem_lum);
            }
            if (u > 0.07 && u < 0.97 && (i % 2 == 0)) {
                alt = -alt;
                double env = (0.45 + u * 2.2);
                if (env > 1.0) env = 1.0;
                double pl = len * 0.44 * env * pow(1.0 - u, 0.88);
                if (pl > 1.0) {
                    fern_walk(cells, lum_buf, cols, rows, base_y, aspect,
                              x, y, ang + alt * 1.24, pl, curl * 0.85,
                              (alt > 0.0 ? -1.0 : 1.0) * side, 1, growth, u);
                }
            }
        } else {
            double w = (1.0 - u) * (len * 0.21 < 2.2 ? len * 0.21 : 2.2);
            float lum = (float)(0.34 + tip_boost * 0.32 + (1.0 - u) * 0.16 + (tip ? 0.24 : 0.0) + (1.0 - growth) * 0.22);
            if (lum > 1.0f) lum = 1.0f;
            RGB col = lut_lookup(FERN_LUT, lum);
            plot_max(cells, lum_buf, cols, rows, sc, sr, fern_dir_ch(c, s), col, lum);

            if (w > 0.30) {
                double nx = -s, ny = c;
                int qmax = (int)ceil(w * 1.9);
                for (int q = 1; q <= qmax; q++) {
                    double d = (double)q * 0.5;
                    if (d > w + 0.15) break;
                    float flum = lum * (float)(1.0 - 0.30 * (d / (w + 0.2)));
                    RGB fcol = lut_lookup(FERN_LUT, flum);
                    char ch = (d < w * 0.55) ? (JF_RAMP[14 + (q & 3)]) : ':';
                    int sc1 = (int)llround((x + nx * d * 0.62 + c * d * 0.24) * aspect);
                    int sr1 = (int)llround(base_y - (y + ny * d * 0.62 + s * d * 0.24));
                    int sc2 = (int)llround((x - nx * d * 0.62 + c * d * 0.24) * aspect);
                    int sr2 = (int)llround(base_y - (y - ny * d * 0.62 + s * d * 0.24));
                    plot_max(cells, lum_buf, cols, rows, sc1, sr1, ch, fcol, flum);
                    plot_max(cells, lum_buf, cols, rows, sc2, sr2, ch, fcol, flum);
                }
            }
        }
    }
}

static void generate_fern(Cell *cells, float *lum_buf, int cols, int rows, double t) {
    clear_grid(cells, lum_buf, cols * rows);

    const double aspect = g_aspect;
    const double base_y = rows - 4.0;
    const double world_w = (double)cols / aspect;
    const double h_scale = (double)rows * 0.78;

    /* 1. Drifting bioluminescent forest firefly spores in pitch-black space. */
    for (int i = 0; i < 90; i++) {
        double bx = (((i * 149 + 23) % 997) / 997.0);
        double by = fmod((((i * 83 + 41) % 991) / 991.0) - t * (0.012 + (i % 5) * 0.003) + 10.0, 1.0);
        int px = (int)((bx + 0.014 * sin(t * 0.9 + i)) * cols);
        int py = (int)(by * rows);
        if ((unsigned)px >= (unsigned)cols || (unsigned)py >= (unsigned)rows) continue;
        double tw = 0.5 + 0.5 * sin(t * 1.6 + i * 1.2);
        if (tw < 0.38) continue;
        float b = (float)(0.25 + 0.60 * tw);
        RGB col = (i % 3 != 0) ? lut_lookup(FERN_LUT, 0.55f + 0.45f * b)
                               : (RGB){(uint8_t)(210 * b), (uint8_t)(248 * b), (uint8_t)(135 * b)};
        char ch = (tw > 0.90) ? '*' : ((tw > 0.68) ? '+' : '.');
        plot_max(cells, lum_buf, cols, rows, px, py, ch, col, 0.35f * b);
    }

    /* 2. Five graceful bioluminescent fractal fern fronds unfurling & swaying! */
    const double fx_norm[5] = {0.50, 0.35, 0.65, 0.22, 0.78};
    const double f_ang[5]   = {1.57, 1.82, 1.32, 2.02, 1.12};
    const double f_len[5]   = {1.00, 0.78, 0.80, 0.58, 0.60};
    const double f_side[5]  = {1.0,  1.0, -1.0,  1.0, -1.0};
    const double f_lag[5]   = {0.0,  3.2,  6.4,  9.6, 12.2};

    for (int fi = 0; fi < 5; fi++) {
        /* Hero center frond breathes smoothly between 0.78..1.0; outer fronds unfurl from fiddleheads! */
        double G;
        if (fi == 0) {
            G = 0.86 + 0.14 * sin(t * 0.45);
        } else {
            double p = fmod(t + 6.0 + f_lag[fi], 16.0);
            if (p < 9.5) {
                double u = 1.0 - p / 9.5;
                G = 1.0 - u * u;
            } else if (p < 13.5) {
                G = 1.0;
            } else {
                G = 1.0 - (p - 13.5) / 2.5;
            }
            G = 0.15 + 0.85 * G;
        }

        double len = h_scale * f_len[fi] * (0.28 + 0.72 * G);
        double curl = 7.2 * pow(1.0 - G, 1.35) + 0.42;
        double sway = sin(t * 0.95 + f_lag[fi] * 0.7) * 0.065;
        fern_walk(cells, lum_buf, cols, rows, base_y, aspect,
                  world_w * fx_norm[fi], 0.0, f_ang[fi] + sway, len, curl, f_side[fi], 0, G, 0.0);
    }

    /* 3. Subtle glowing mossy forest floor line anchoring the fronds. */
    int floor_hw = (int)(cols * 0.36);
    int cx_i = cols / 2;
    for (int c = cx_i - floor_hw; c <= cx_i + floor_hw; c++) {
        double a = (double)(c - cx_i) / (double)floor_hw;
        double fade = 1.0 - a * a;
        if (fade <= 0.05) continue;
        double n = 0.5 + 0.5 * sin(c * 0.27 + cos(c * 0.11));
        float lum = (float)(0.20 + 0.42 * fade * n);
        char ch = (n > 0.65) ? ',' : ((n > 0.35) ? '_' : '.');
        plot_max(cells, lum_buf, cols, rows, c, (int)base_y + 1, ch,
                 lut_lookup(FERN_LUT, lum), 0.50f * lum);
    }
}

static void generate_scene(int scene_id, Cell *cells, float *lum_buf,
                           const BhCache *bh_cache, const EarthCache *earth_cache,
                           int cols, int rows, double elapsed) {
    if (scene_id == SCENE_BLACKHOLE) {
        generate_blackhole_fast(cells, bh_cache, cols, rows, (float)(elapsed * 1.44));
    } else if (scene_id == SCENE_KOI) {
        generate_twin_koi(cells, lum_buf, cols, rows, elapsed);
    } else if (scene_id == SCENE_EARTH) {
        generate_earth_fast(cells, earth_cache, cols, rows, (float)elapsed);
    } else if (scene_id == SCENE_BONSAI) {
        generate_bonsai(cells, lum_buf, cols, rows, elapsed);
    } else if (scene_id == SCENE_FERN) {
        generate_fern(cells, lum_buf, cols, rows, elapsed);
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
        "Rotating Earth", "Moonlit Banner", "Biolum Fern"
    };

    printf("C Screensaver Benchmark (%dx%d = %d cells, %d frames @ 60 FPS)\n",
           cols, rows, total, frames);
    printf("  One-time init   : %.2f ms (BH: %d px, Earth: %d px)\n",
           init_ms, b.bh.pixel_count, b.earth.pixel_count);

    for (int sc = 0; sc < SCENE_COUNT; sc++) {
        double t_gen = 0.0, t_enc = 0.0;
        size_t bytes = 0;
        long long dirty_sum = 0;
        for (int f = 0; f < frames; f++) {
            double t0 = now_monotonic();
            generate_scene(sc, b.cur, b.lum, &b.bh, &b.earth, cols, rows, f * dt);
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
        generate_scene(SCENE_JELLYFISH, b.cur, b.lum, &b.bh, &b.earth, cols, rows, f * dt);
        generate_scene(SCENE_BLACKHOLE, b.aux, b.lum, &b.bh, &b.earth, cols, rows, f * dt);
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
            generate_scene(cur_scene, b.cur, b.lum, &b.bh, &b.earth, b.cols, b.rows, elapsed);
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

            generate_scene(cur_scene, b.cur, b.lum, &b.bh, &b.earth, b.cols, b.rows, elapsed);
            generate_scene(next_scene, b.aux, b.lum, &b.bh, &b.earth, b.cols, b.rows, elapsed);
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
