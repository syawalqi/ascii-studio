/*
 * Native Wayland + OpenGL ES 2.0 + FreeType2 Pure-ASCII GPU Screensaver (C23)
 *
 * Eliminates the terminal middleman completely:
 *   - Zero ANSI escape codes, zero PTY pipe, zero foot/alacritty process
 *   - Bakes 95 printable ASCII glyphs from JetBrainsMono into a ~64 KB GPU atlas
 *   - Uploads raw 4-byte Cell {ch, r, g, b} structs directly via glTexSubImage2D
 *   - Draws crisp micro-ASCII + real-time soft neon bloom in a single GLES2 fragment shader
 *   - Sets Wayland app_id = org.omarchy.screensaver for seamless Hyprland/Omarchy integration
 */

#define _POSIX_C_SOURCE 200809L

#include <GLES2/gl2.h>
#include <SDL2/SDL.h>
#include <ft2build.h>
#include FT_FREETYPE_H

#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "scenes.h"

static volatile sig_atomic_t g_stop = 0;

static void on_signal(int sig) {
    (void)sig;
    g_stop = 1;
}

static double now_monotonic(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

/* ============================================================================
 * GLES2 Shaders (Full-screen quad + 95-glyph atlas + soft real-time neon bloom)
 * ============================================================================ */

static const char *VERT_SRC =
    "attribute vec2 a_pos;\n"
    "varying vec2 v_uv;\n"
    "void main() {\n"
    "    v_uv = vec2(a_pos.x * 0.5 + 0.5, 0.5 - a_pos.y * 0.5);\n"
    "    gl_Position = vec4(a_pos, 0.0, 1.0);\n"
    "}\n";

static const char *FRAG_SRC =
    "precision mediump float;\n"
    "varying vec2 v_uv;\n"
    "uniform sampler2D u_cells;\n"
    "uniform sampler2D u_atlas;\n"
    "uniform vec2 u_grid;\n"
    "uniform vec2 u_aspect_scale;\n"
    "uniform float u_bloom;\n"
    "\n"
    "vec3 cell_color(vec2 c) {\n"
    "    vec4 d = texture2D(u_cells, (c + 0.5) / u_grid);\n"
    "    float ch = floor(d.r * 255.0 + 0.5);\n"
    "    return (ch > 32.5) ? d.gba : vec3(0.0);\n"
    "}\n"
    "\n"
    "void main() {\n"
    "    vec2 grid_pos = v_uv * u_grid;\n"
    "    vec2 cell = floor(grid_pos);\n"
    "    vec2 local = fract(grid_pos);\n"
    "\n"
    "    vec4 data = texture2D(u_cells, (cell + 0.5) / u_grid);\n"
    "    float ch = floor(data.r * 255.0 + 0.5);\n"
    "    vec3 col = data.gba;\n"
    "\n"
    "    vec3 crisp = vec3(0.0);\n"
    "    if (ch > 32.5 && ch < 127.5) {\n"
    "        float g_idx = ch - 32.0;\n"
    "        vec2 auv = vec2((g_idx + local.x) / 95.0, local.y);\n"
    "        float cov = texture2D(u_atlas, auv).r;\n"
    "        crisp = col * cov;\n"
    "    }\n"
    "\n"
    "    vec3 final_col = crisp;\n"
    "    if (u_bloom > 0.01) {\n"
    "        /* Smooth circular Gaussian bloom in pixel-aspect space (zero boxy edges!) */\n"
    "        vec3 b = vec3(0.0);\n"
    "        float wsum = 0.0;\n"
    "        for (int dy = -1; dy <= 1; dy++) {\n"
    "            for (int dx = -2; dx <= 2; dx++) {\n"
    "                vec2 nb = cell + vec2(float(dx), float(dy));\n"
    "                vec2 diff = ((nb + 0.5) - grid_pos) * u_aspect_scale;\n"
    "                float w = exp(-dot(diff, diff) * 1.15);\n"
    "                b += cell_color(nb) * w;\n"
    "                wsum += w;\n"
    "            }\n"
    "        }\n"
    "        final_col += (b / max(wsum, 0.001)) * (u_bloom * 1.35);\n"
    "    }\n"
    "\n"
    "    gl_FragColor = vec4(min(final_col, vec3(1.0)), 1.0);\n"
    "}\n";

static GLuint compile_shader(GLenum type, const char *src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, NULL);
    glCompileShader(s);
    GLint ok = 0;
    glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[512];
        glGetShaderInfoLog(s, sizeof(log), NULL, log);
        fprintf(stderr, "Shader compile error: %s\n", log);
        glDeleteShader(s);
        return 0;
    }
    return s;
}

static GLuint build_program(void) {
    GLuint vs = compile_shader(GL_VERTEX_SHADER, VERT_SRC);
    GLuint fs = compile_shader(GL_FRAGMENT_SHADER, FRAG_SRC);
    if (!vs || !fs) return 0;
    GLuint prog = glCreateProgram();
    glAttachShader(prog, vs);
    glAttachShader(prog, fs);
    glBindAttribLocation(prog, 0, "a_pos");
    glLinkProgram(prog);
    glDeleteShader(vs);
    glDeleteShader(fs);
    GLint ok = 0;
    glGetProgramiv(prog, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[512];
        glGetProgramInfoLog(prog, sizeof(log), NULL, log);
        fprintf(stderr, "Program link error: %s\n", log);
        glDeleteProgram(prog);
        return 0;
    }
    return prog;
}

/* ============================================================================
 * FreeType2 95-Glyph ASCII Texture Atlas
 * ============================================================================ */

static const char *find_mono_font(void) {
    static const char *candidates[] = {
        "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf",
        "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Regular.ttf",
        "/usr/share/fonts/TTF/JetBrainsMono-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        NULL
    };
    for (int i = 0; candidates[i]; i++) {
        if (access(candidates[i], R_OK) == 0) return candidates[i];
    }
    return NULL;
}

static GLuint build_glyph_atlas(const char *font_path, int font_px,
                                int *out_cell_w, int *out_cell_h) {
    FT_Library ft;
    if (FT_Init_FreeType(&ft) != 0) {
        fprintf(stderr, "FT_Init_FreeType failed\n");
        return 0;
    }
    FT_Face face;
    if (FT_New_Face(ft, font_path, 0, &face) != 0) {
        fprintf(stderr, "FT_New_Face failed for %s\n", font_path);
        FT_Done_FreeType(ft);
        return 0;
    }
    FT_Set_Pixel_Sizes(face, 0, (FT_UInt)font_px);

    /* Measure monospace cell size from 'M' and face metrics. */
    int cell_w = (int)((face->size->metrics.max_advance + 32) >> 6);
    if (FT_Load_Char(face, 'M', FT_LOAD_DEFAULT) == 0 && face->glyph->advance.x > 0) {
        int adv = (int)((face->glyph->advance.x + 32) >> 6);
        if (adv >= 3) cell_w = adv;
    }
    int ascender = (int)((face->size->metrics.ascender + 32) >> 6);
    int cell_h = (int)((face->size->metrics.height + 32) >> 6);
    if (cell_w < 4) cell_w = 4;
    if (cell_h < 8) cell_h = 8;

    const int atlas_w = 95 * cell_w;
    const int atlas_h = cell_h;
    uint8_t *pixels = calloc((size_t)atlas_w * (size_t)atlas_h, 1);
    if (!pixels) {
        FT_Done_Face(face);
        FT_Done_FreeType(ft);
        return 0;
    }

    for (int ch = 32; ch <= 126; ch++) {
        if (FT_Load_Char(face, (FT_ULong)ch, FT_LOAD_RENDER) != 0) continue;
        FT_GlyphSlot g = face->glyph;
        FT_Bitmap *bm = &g->bitmap;

        int dst_x0 = (ch - 32) * cell_w + g->bitmap_left;
        int dst_y0 = ascender - g->bitmap_top;

        for (unsigned int by = 0; by < bm->rows; by++) {
            int dy = dst_y0 + (int)by;
            if (dy < 0 || dy >= atlas_h) continue;
            for (unsigned int bx = 0; bx < bm->width; bx++) {
                int dx = dst_x0 + (int)bx;
                int slot_min = (ch - 32) * cell_w;
                int slot_max = slot_min + cell_w - 1;
                if (dx < slot_min || dx > slot_max) continue;
                uint8_t v = bm->buffer[by * (unsigned int)bm->pitch + bx];
                if (v > pixels[dy * atlas_w + dx]) {
                    pixels[dy * atlas_w + dx] = v;
                }
            }
        }
    }

    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, atlas_w, atlas_h, 0,
                 GL_LUMINANCE, GL_UNSIGNED_BYTE, pixels);

    free(pixels);
    FT_Done_Face(face);
    FT_Done_FreeType(ft);

    *out_cell_w = cell_w;
    *out_cell_h = cell_h;
    return tex;
}

/* ============================================================================
 * Scene Buffers
 * ============================================================================ */

typedef struct {
    Cell *cur;
    Cell *aux;
    float *lum;
    float *rmap;
    BhCache bh;
    EarthCache earth;
    GmsCache gms;
    int cols;
    int rows;
} SceneState;

static bool alloc_scene_state(SceneState *st, int cols, int rows) {
    memset(st, 0, sizeof(*st));
    init_palettes();
    size_t total = (size_t)cols * (size_t)rows;
    st->cur = calloc(total, sizeof(Cell));
    st->aux = calloc(total, sizeof(Cell));
    st->lum = calloc(total, sizeof(float));
    st->rmap = calloc(total, sizeof(float));
    st->cols = cols;
    st->rows = rows;
    if (!st->cur || !st->aux || !st->lum || !st->rmap) return false;
    build_radial_map(st->rmap, cols, rows);
    build_blackhole_cache(&st->bh, cols, rows, 17.0, 0.21);
    build_earth_cache(&st->earth, cols, rows);
    build_gms_cache(&st->gms, cols, rows);
    return true;
}

static void free_scene_state(SceneState *st) {
    free(st->cur);
    free(st->aux);
    free(st->lum);
    free(st->rmap);
    free_blackhole_cache(&st->bh);
    free_earth_cache(&st->earth);
    free_gms_cache(&st->gms);
    memset(st, 0, sizeof(*st));
}

/* ============================================================================
 * Main Loop
 * ============================================================================ */

int main(int argc, char **argv) {
    double target_fps = 60.0;
    double hold_seconds = 14.0;
    double transition_seconds = 1.25;
    double duration = 0.0;
    int forced_scene = -1;
    int font_px = 7;
    float bloom_strength = 0.34f;
    bool windowed = false;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--fps") == 0 && i + 1 < argc) {
            target_fps = clampd(atof(argv[++i]), 10.0, 144.0);
        } else if (strcmp(argv[i], "--hold") == 0 && i + 1 < argc) {
            hold_seconds = clampd(atof(argv[++i]), 2.0, 3600.0);
        } else if (strcmp(argv[i], "--transition") == 0 && i + 1 < argc) {
            transition_seconds = clampd(atof(argv[++i]), 0.2, 10.0);
        } else if (strcmp(argv[i], "--duration") == 0 && i + 1 < argc) {
            duration = atof(argv[++i]);
        } else if (strcmp(argv[i], "--font-px") == 0 && i + 1 < argc) {
            font_px = atoi(argv[++i]);
            if (font_px < 6) font_px = 6;
            if (font_px > 24) font_px = 24;
        } else if (strcmp(argv[i], "--no-bloom") == 0) {
            bloom_strength = 0.0f;
        } else if (strcmp(argv[i], "--bloom") == 0 && i + 1 < argc) {
            bloom_strength = (float)clampd(atof(argv[++i]), 0.0, 1.0);
        } else if (strcmp(argv[i], "--windowed") == 0) {
            windowed = true;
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
        }
    }

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_signal;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);

    setenv("SDL_VIDEODRIVER", "wayland", 0);
    setenv("SDL_VIDEO_WAYLAND_WMCLASS", "org.omarchy.screensaver", 1);
    SDL_SetHint(SDL_HINT_APP_NAME, "org.omarchy.screensaver");
    SDL_SetHint(SDL_HINT_VIDEO_WAYLAND_ALLOW_LIBDECOR, "0");

    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        fprintf(stderr, "SDL_Init failed: %s\n", SDL_GetError());
        return 1;
    }

    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);

    Uint32 win_flags = SDL_WINDOW_OPENGL | SDL_WINDOW_ALLOW_HIGHDPI;
    if (!windowed) win_flags |= SDL_WINDOW_FULLSCREEN_DESKTOP;

    SDL_Window *win = SDL_CreateWindow("org.omarchy.screensaver",
                                       SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED,
                                       1280, 720, win_flags);
    if (!win) {
        fprintf(stderr, "SDL_CreateWindow failed: %s\n", SDL_GetError());
        SDL_Quit();
        return 1;
    }

    SDL_ShowCursor(SDL_DISABLE);
    SDL_GLContext ctx = SDL_GL_CreateContext(win);
    if (!ctx) {
        fprintf(stderr, "SDL_GL_CreateContext failed: %s\n", SDL_GetError());
        SDL_DestroyWindow(win);
        SDL_Quit();
        return 1;
    }

    /* Enable VSync so we never spin faster than monitor refresh. */
    SDL_GL_SetSwapInterval(1);

    const char *font_path = find_mono_font();
    if (!font_path) {
        fprintf(stderr, "No monospace TTF font found\n");
        SDL_GL_DeleteContext(ctx);
        SDL_DestroyWindow(win);
        SDL_Quit();
        return 1;
    }

    int cell_w = 5, cell_h = 11;
    GLuint atlas_tex = build_glyph_atlas(font_path, font_px, &cell_w, &cell_h);
    GLuint prog = build_program();
    if (!atlas_tex || !prog) {
        SDL_GL_DeleteContext(ctx);
        SDL_DestroyWindow(win);
        SDL_Quit();
        return 1;
    }

    /* Exact pixel aspect ratio -> 100% mathematically true circles! */
    g_aspect = (double)cell_h / (double)cell_w;

    int fb_w = 1280, fb_h = 720;
    SDL_GL_GetDrawableSize(win, &fb_w, &fb_h);
    int cols = fb_w / cell_w; if (cols < 48) cols = 48;
    int rows = fb_h / cell_h; if (rows < 18) rows = 18;

    SceneState st;
    if (!alloc_scene_state(&st, cols, rows)) {
        fprintf(stderr, "Out of memory\n");
        return 1;
    }

    GLuint cell_tex = 0;
    glGenTextures(1, &cell_tex);
    glBindTexture(GL_TEXTURE_2D, cell_tex);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, cols, rows, 0, GL_RGBA, GL_UNSIGNED_BYTE, st.cur);

    static const float QUAD[8] = {-1.0f, -1.0f, 1.0f, -1.0f, -1.0f, 1.0f, 1.0f, 1.0f};
    GLuint vbo = 0;
    glGenBuffers(1, &vbo);
    glBindBuffer(GL_ARRAY_BUFFER, vbo);
    glBufferData(GL_ARRAY_BUFFER, sizeof(QUAD), QUAD, GL_STATIC_DRAW);

    glUseProgram(prog);
    GLint loc_cells = glGetUniformLocation(prog, "u_cells");
    GLint loc_atlas = glGetUniformLocation(prog, "u_atlas");
    GLint loc_grid  = glGetUniformLocation(prog, "u_grid");
    GLint loc_ascale = glGetUniformLocation(prog, "u_aspect_scale");
    GLint loc_bloom = glGetUniformLocation(prog, "u_bloom");
    glUniform1i(loc_cells, 0);
    glUniform1i(loc_atlas, 1);
    glUniform2f(loc_grid, (float)cols, (float)rows);
    glUniform2f(loc_ascale, 1.0f / (float)g_aspect, 1.0f);
    glUniform1f(loc_bloom, bloom_strength);

    srand((unsigned int)(time(NULL) ^ getpid()));
    int cur_scene = (forced_scene >= 0) ? forced_scene : (rand() % SCENE_COUNT);
    int next_scene = (cur_scene + 1) % SCENE_COUNT;
    bool in_transition = false;
    double hold_elapsed = 0.0;
    double trans_elapsed = 0.0;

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

        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) {
                g_stop = 1;
            } else if ((ev.type == SDL_KEYDOWN || ev.type == SDL_MOUSEBUTTONDOWN) && elapsed > 0.25) {
                g_stop = 1;
            } else if (ev.type == SDL_WINDOWEVENT &&
                       (ev.window.event == SDL_WINDOWEVENT_SIZE_CHANGED ||
                        ev.window.event == SDL_WINDOWEVENT_RESIZED)) {
                int nw = 0, nh = 0;
                SDL_GL_GetDrawableSize(win, &nw, &nh);
                if (nw > 0 && nh > 0 && (nw != fb_w || nh != fb_h)) {
                    fb_w = nw; fb_h = nh;
                    int nc = fb_w / cell_w; if (nc < 48) nc = 48;
                    int nr = fb_h / cell_h; if (nr < 18) nr = 18;
                    if (nc != st.cols || nr != st.rows) {
                        free_scene_state(&st);
                        if (!alloc_scene_state(&st, nc, nr)) { g_stop = 1; break; }
                        cols = nc; rows = nr;
                        glBindTexture(GL_TEXTURE_2D, cell_tex);
                        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, cols, rows, 0,
                                     GL_RGBA, GL_UNSIGNED_BYTE, st.cur);
                        glUniform2f(loc_grid, (float)cols, (float)rows);
                    }
                }
            }
        }
        if (g_stop) break;

        if (!in_transition) {
            generate_scene(cur_scene, st.cur, st.lum, &st.bh, &st.earth, &st.gms, st.cols, st.rows, elapsed);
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

            generate_scene(cur_scene, st.cur, st.lum, &st.bh, &st.earth, &st.gms, st.cols, st.rows, elapsed);
            generate_scene(next_scene, st.aux, st.lum, &st.bh, &st.earth, &st.gms, st.cols, st.rows, elapsed);
            blend_transition(st.cur, st.cur, st.aux, st.rmap, st.cols * st.rows, progress);

            if (progress >= 1.0) {
                cur_scene = next_scene;
                in_transition = false;
                hold_elapsed = 0.0;
            }
        }

        /* Upload raw Cell buffer directly to GPU (zero ANSI strings, zero PTY!) */
        glViewport(0, 0, fb_w, fb_h);
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, cell_tex);
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, st.cols, st.rows,
                        GL_RGBA, GL_UNSIGNED_BYTE, st.cur);

        glActiveTexture(GL_TEXTURE1);
        glBindTexture(GL_TEXTURE_2D, atlas_tex);

        glBindBuffer(GL_ARRAY_BUFFER, vbo);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, (const void *)0);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);

        SDL_GL_SwapWindow(win);

        double frame_end = now_monotonic();
        double sleep_s = target_dt - (frame_end - frame_start);
        if (sleep_s > 0.001) {
            struct timespec req;
            req.tv_sec = (time_t)sleep_s;
            req.tv_nsec = (long)((sleep_s - (double)req.tv_sec) * 1e9);
            nanosleep(&req, NULL);
        }
    }

    glDeleteBuffers(1, &vbo);
    glDeleteTextures(1, &cell_tex);
    glDeleteTextures(1, &atlas_tex);
    glDeleteProgram(prog);
    free_scene_state(&st);
    SDL_GL_DeleteContext(ctx);
    SDL_DestroyWindow(win);
    SDL_Quit();
    return 0;
}
