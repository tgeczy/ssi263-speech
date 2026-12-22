/* test_btkb.c -- the BT Speak's and BT Braille's keyboard (btkb_linux.c) without a device: its keys and the menu
 * gesture by time, the keyboard server's protocol against a server of this test's own (each key answered within the
 * server's 10 ms while the program is busy elsewhere, the keys handed on in order, a server that says busy, none at
 * all, one that goes away), the panning keys read from BRLTTY's tables, and the display's layout (brl_linux.c).
 *
 *   test_btkb                     every check
 *   BTKB_BREAK=1 test_btkb        the control: dots 7 and 8 never wait for a chord's other keys, so the gesture typed
 *                                 7 first must fail (a bar goes to the unit, no menu), and only that check
 *   BTKB_BREAK=globals test_btkb  the control: the keys never given the global commands, as before them, so the
 *                                 time typed must fail (nothing for BRLTTY), and only that check
 *   BTKB_BREAK=late-inject test_btkb  the control (btkb_linux.c's reader): the chord for BRLTTY sent a moment after
 *                                 its last key's answer, as at first, so the same-write check must fail, and only it
 *   BTKB_BREAK=held test_btkb     the control (btkb_keys_held): only a gesture's keys counted as held, as btkb_busy,
 *                                 so the keys passed on to the unit and a waiting 7 or 8 must fail, and only that check
 *   test_btkb --globals TABLE     the chords the C reader finds in TABLE, one per line in hex (test_global_commands.py
 *                                 compares the frontend's reader with it)
 *
 * The global commands' tables are test_global_commands.py's, letter for letter: the C reader and the frontend's must
 * agree on them.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include "brl_linux.h"
#include "btkb_linux.h"
#include "evdev_linux.h"

static int failures;

static void check(const char *name, int ok, const char *detail)
{
    printf("%-4s %s%s%s\n", ok ? "ok" : "FAIL", name, detail[0] ? ": " : "", detail);
    failures += !ok;
}

static double mono(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

/* ---- the keys by time ---------------------------------------------------------------------------------------------- */
typedef struct { char text[512]; int menu, quit, reset, brltty; } run_out;

/* the server's chord bits: dots 1-8 bits 0-7, space bit 8 */
#define C_SPACE 0x100
#define C_T 0x1E                                /* dots 2 3 4 5 */
#define C_TIME (C_SPACE | C_T | 0x80)           /* Space, T and dot 8: the BT Speak says the time */
#define C_DATE (C_SPACE | 0x19 | 0x80)          /* Space, D and dot 8 */
static const int GLOBALS[] = {C_TIME, C_DATE, C_SPACE | 0x0D | 0x40 /* M-chord with dot 7: never BRLTTY's */};

static int break_is(const char *what)
{
    const char *v = getenv("BTKB_BREAK");
    return v && !strcmp(v, what);
}

/* each step "t code down" (code: s, 1-8; down 1/0), ticked every 10 ms; the key_events as "BRL1+ BRL8- ' '+" */
static void run(const char *steps, run_out *o)
{
    btkb_keys k;
    double t;
    char copy[512], *tok;
    double at[64];
    int code[64], down[64], n = 0, i = 0;
    snprintf(copy, sizeof copy, "%s", steps);
    for (tok = strtok(copy, ","); tok && n < 64; tok = strtok(NULL, ",")) {
        char c;
        int d;
        if (sscanf(tok, "%lf %c %d", &at[n], &c, &d) != 3)
            continue;
        code[n] = c == 's' ? BTKB_SPACE : BTKB_DOT1 + (c - '1');
        down[n++] = d;
    }
    memset(o, 0, sizeof *o);
    btkb_keys_init(&k, 0.08);
    if (!break_is("globals"))                   /* the control: none given, as before them */
        btkb_keys_globals(&k, GLOBALS, 3);
    if (break_is("1"))
        k.gesture_s = 0;                        /* the control: a 7 or 8 never waits */
    for (t = 0; t < 2.0; t += 0.01) {
        key_event ev[16];
        int m, j;
        while (i < n && at[i] <= t + 1e-9) {
            int action = BTKB_NONE, reset = 0;
            m = btkb_keys_feed(&k, code[i], down[i], at[i], ev, 16, &action, &reset);
            if (k.gesture_s == 0) {             /* the control: flushed at once */
                key_event more[16];
                int extra = btkb_keys_tick(&k, at[i], more, 16), x;
                for (x = 0; x < extra && m < 16; x++)
                    ev[m++] = more[x];
            }
            o->menu += action == BTKB_MENU;
            o->quit += action == BTKB_QUIT;
            if (action == BTKB_BRLTTY)
                o->brltty = k.brltty;
            o->reset += reset;
            for (j = 0; j < m; j++) {
                char nm[16];
                snprintf(o->text + strlen(o->text), sizeof o->text - strlen(o->text), "%s%s%s",
                         o->text[0] ? " " : "", ev[j].key == ' ' ? "space" : key_name(ev[j].key, nm),
                         ev[j].type == KE_DOWN ? "+" : "-");
            }
            i++;
        }
        m = btkb_keys_tick(&k, t, ev, 16);
        for (j = 0; j < m; j++) {
            char nm[16];
            snprintf(o->text + strlen(o->text), sizeof o->text - strlen(o->text), "%s%s%s", o->text[0] ? " " : "",
                     ev[j].key == ' ' ? "space" : key_name(ev[j].key, nm), ev[j].type == KE_DOWN ? "+" : "-");
        }
    }
}

static void keys_checks(void)
{
    run_out o;
    char d[600];
    run("0.10 1 1, 0.15 4 1, 0.30 1 0, 0.31 4 0", &o);
    snprintf(d, sizeof d, "[%s]", o.text);
    check("keys: dots 1 and 4 down and up, as they move", !strcmp(o.text, "brl_dot1+ brl_dot4+ brl_dot1- brl_dot4-")
          && !o.menu, d);
    run("0.10 8 1, 0.13 8 0", &o);
    snprintf(d, sizeof d, "[%s]", o.text);
    check("keys: dot 8 tapped goes on after the gesture's wait, down and up", !strcmp(o.text, "brl_dot8+ brl_dot8-")
          && !o.menu, d);
    run("0.10 7 1, 0.60 7 0", &o);
    snprintf(d, sizeof d, "[%s]", o.text);
    check("keys: dot 7 held goes down after the wait, up when let go", !strcmp(o.text, "brl_dot7+ brl_dot7-"), d);
    run("0.10 7 1, 0.11 8 1, 0.40 7 0, 0.41 8 0", &o);
    snprintf(d, sizeof d, "[%s] menu %d", o.text, o.menu);
    check("keys: dots 7 and 8 together are both bars", !o.menu
          && !strcmp(o.text, "brl_dot7+ brl_dot8+ brl_dot7- brl_dot8-"), d);
    run("0.10 8 1, 0.30 1 1, 0.35 1 0, 0.50 8 0", &o);
    snprintf(d, sizeof d, "[%s]", o.text);
    check("keys: a chord typed with the bar held is the unit's bar and chord",
          !strcmp(o.text, "brl_dot8+ brl_dot1+ brl_dot1- brl_dot8-"), d);
    run("0.10 7 1, 0.12 s 1, 0.12 1 1, 0.13 3 1, 0.13 4 1, 0.30 7 0, 0.31 s 0, 0.31 1 0, 0.32 3 0, 0.32 4 0", &o);
    snprintf(d, sizeof d, "[%s] menu %d", o.text, o.menu);
    check("gesture: dot 7 first, then M-chord's keys: the menu when all are up, nothing reaches the unit",
          o.menu == 1 && !o.quit && !o.text[0], d);
    run("0.10 s 1, 0.10 1 1, 0.11 3 1, 0.11 4 1, 0.20 7 1, 0.40 s 0, 0.40 1 0, 0.41 3 0, 0.41 4 0, 0.42 7 0, "
        "0.90 7 1, 0.95 7 0", &o);
    snprintf(d, sizeof d, "[%s] menu %d reset %d", o.text, o.menu, o.reset);
    check("gesture: M-chord's keys first (gone on to the unit), then dot 7: the menu, those keys dropped, ups "
          "swallowed; a 7 afterwards is a bar again", o.menu == 1 && o.reset == 1
          && !strcmp(o.text, "space+ brl_dot1+ brl_dot3+ brl_dot4+ brl_dot7+ brl_dot7-"), d);
    run("0.10 s 1, 0.10 1 1, 0.11 3 1, 0.11 5 1, 0.12 6 1, 0.15 7 1, 0.40 s 0, 0.40 1 0, 0.41 3 0, 0.41 5 0, "
        "0.42 6 0, 0.42 7 0", &o);
    snprintf(d, sizeof d, "menu %d quit %d", o.menu, o.quit);
    check("gesture: Z-chord with dot 7 saves and leaves", o.quit == 1 && !o.menu, d);
    run("0.10 s 1, 0.12 7 1, 0.30 7 0, 0.31 s 0", &o);
    snprintf(d, sizeof d, "[%s] menu %d quit %d reset %d", o.text, o.menu, o.quit, o.reset);
    check("gesture: another chord with dot 7 is nothing: no bar, the keys gone on dropped", !o.menu && !o.quit
          && o.reset == 1 && !strcmp(o.text, "space+"), d);

    /* the BT Speak's global commands with dot 7 or 8 (global_commands.py) */
    run("0.10 s 1, 0.10 2 1, 0.11 3 1, 0.11 4 1, 0.11 5 1, 0.12 8 1, 0.30 s 0, 0.30 2 0, 0.31 3 0, 0.31 4 0, "
        "0.31 5 0, 0.32 8 0", &o);
    snprintf(d, sizeof d, "[%s] brltty %03X menu %d reset %d", o.text, o.brltty, o.menu, o.reset);
    check("globals: Space, T-chord and dot 8: BRLTTY's (the time) when all are up, the keys gone on dropped",
          o.brltty == C_TIME && !o.menu && !o.quit && o.reset == 1
          && !strcmp(o.text, "space+ brl_dot2+ brl_dot3+ brl_dot4+ brl_dot5+"), d);
    run("0.10 s 1, 0.10 1 1, 0.11 4 1, 0.12 8 1, 0.30 s 0, 0.30 1 0, 0.31 4 0, 0.32 8 0", &o);
    snprintf(d, sizeof d, "brltty %03X", o.brltty);
    check("globals: Space, C-chord and dot 8 (Ctrl+C in Blazie mode) is not one: nothing", !o.brltty && !o.menu, d);
    run("0.10 8 1, 0.30 s 1, 0.30 2 1, 0.31 3 1, 0.31 4 1, 0.31 5 1, 0.40 s 0, 0.40 2 0, 0.41 3 0, 0.41 4 0, "
        "0.41 5 0, 0.50 8 0", &o);
    snprintf(d, sizeof d, "[%s] brltty %03X", o.text, o.brltty);
    check("globals: the bar held, then Space and T-chord: the unit's bar and chord, not BRLTTY's", !o.brltty
          && !strcmp(o.text, "brl_dot8+ space+ brl_dot2+ brl_dot3+ brl_dot4+ brl_dot5+ space- brl_dot2- brl_dot3- "
                     "brl_dot4- brl_dot5- brl_dot8-"), d);
    run("0.10 s 1, 0.10 1 1, 0.11 3 1, 0.11 4 1, 0.12 7 1, 0.30 s 0, 0.30 1 0, 0.31 3 0, 0.31 4 0, 0.32 7 0", &o);
    snprintf(d, sizeof d, "brltty %03X menu %d", o.brltty, o.menu);
    check("globals: M-chord with dot 7 is the menu though the list names it", o.menu == 1 && !o.brltty, d);
}

/* ---- the server ---------------------------------------------------------------------------------------------------- */
#define MAX_KEYS 16
typedef struct {
    char path[108];
    int status;                         /* answered to the hello */
    int code[MAX_KEYS], down[MAX_KEYS], n_keys; /* sent one by one, each answer waited for; then closed */
    unsigned char hello[8];
    double ack_ms[MAX_KEYS];            /* each key's answer, after it was sent */
    unsigned char ack[MAX_KEYS][2];
    int n_acks;
    unsigned char with[MAX_KEYS][8];    /* what was there already with each answer (a chord for BRLTTY in its write) */
    int n_with[MAX_KEYS];
    unsigned char after[8];             /* read after the keys, for half a second */
    int n_after;
    int listen_fd;
} server;

static void *serve(void *arg)
{
    server *s = (server *)arg;
    unsigned char resp[8] = {'B', 'T', 'K', 'B', 1, 0, 0, 0};
    int c = accept(s->listen_fd, NULL, NULL), i;
    if (c < 0)
        return NULL;
    if (read(c, s->hello, 8) != 8) {
        close(c);
        return NULL;
    }
    resp[5] = (unsigned char)s->status;
    if (write(c, resp, 8) != 8 || s->status) {
        close(c);
        return NULL;
    }
    for (i = 0; i < s->n_keys; i++) {
        unsigned char m[4] = {0x01, (unsigned char)(s->code[i] & 0xFF), (unsigned char)(s->code[i] >> 8),
                              (unsigned char)s->down[i]};
        struct pollfd p;
        double t0 = mono();
        ssize_t r;
        if (write(c, m, 4) != 4)
            break;
        p.fd = c;
        p.events = POLLIN;
        if (poll(&p, 1, 1000) <= 0 || read(c, s->ack[s->n_acks], 2) != 2)
            break;
        s->ack_ms[s->n_acks] = (mono() - t0) * 1000.0;
        /* as the device's server does: the answer read, the next key at once -- what came in the same write is there
           already, anything later is not */
        if (poll(&p, 1, 0) > 0 && (r = read(c, s->with[s->n_acks], sizeof s->with[0])) > 0)
            s->n_with[s->n_acks] = (int)r;
        s->n_acks++;
        usleep(2000);
    }
    while (s->n_after < (int)sizeof s->after) {
        struct pollfd p;
        ssize_t r;
        p.fd = c;
        p.events = POLLIN;
        if (poll(&p, 1, 500) <= 0 || (r = read(c, s->after + s->n_after, sizeof s->after - s->n_after)) <= 0)
            break;
        s->n_after += (int)r;
    }
    close(c);
    return NULL;
}

/* keys: "s+ 1- 8+": space, dots 1-8, each down (+) or up (-) */
static void start(server *s, pthread_t *th, int status, const char *keys)
{
    struct sockaddr_un a;
    const char *k;
    memset(s, 0, sizeof *s);
    snprintf(s->path, sizeof s->path, "/tmp/test_btkb_%d.sock", (int)getpid());
    unlink(s->path);
    s->status = status;
    for (k = keys; k[0] && k[1] && s->n_keys < MAX_KEYS; k += 2) {
        if (*k == ' ')
            k++;
        s->code[s->n_keys] = k[0] == 's' ? BTKB_SPACE : BTKB_DOT1 + (k[0] - '1');
        s->down[s->n_keys++] = k[1] == '+';
    }
    s->listen_fd = socket(AF_UNIX, SOCK_STREAM, 0);
    memset(&a, 0, sizeof a);
    a.sun_family = AF_UNIX;
    snprintf(a.sun_path, sizeof a.sun_path, "%s", s->path);
    if (bind(s->listen_fd, (struct sockaddr *)&a, sizeof a) < 0 || listen(s->listen_fd, 1) < 0)
        perror("server");
    pthread_create(th, NULL, serve, s);
}

static void stop(server *s, pthread_t th)
{
    pthread_join(th, NULL);
    close(s->listen_fd);
    unlink(s->path);
}

/* the server's keys through btkb, the program busy meanwhile: what came of them, until the server is gone */
static int session(server *s, pthread_t th, btkb_keys *k, btkb_msg *got, int cap, int *gone)
{
    btkb b;
    char msg[256];
    int absent = 0, n = 0, i;
    *gone = 0;
    if (!btkb_open(&b, s->path, k, msg, sizeof msg, &absent)) {
        check("server: connected", 0, msg);
        stop(s, th);
        return -1;
    }
    usleep(200000);                     /* the program busy: the reader thread answers the keys meanwhile */
    for (i = 0; i < 80 && !*gone; i++) {
        struct pollfd p;
        int m;
        p.fd = btkb_fd(&b);
        p.events = POLLIN;
        if (poll(&p, 1, 100) <= 0)
            continue;
        m = btkb_read(&b, got + n, cap - n);
        if (m < 0)
            *gone = 1;
        else
            n += m;
    }
    btkb_close(&b);
    stop(s, th);
    return n;
}

/* a key held (btkb_keys_held): the keyboard is not given up for another console until none is (main_linux.c's
   bt_console), else the server, given it back, would press the held key again there.  Each step "t code down"; the
   answer after each, as a string of 0s and 1s */
static void held_after_each(const char *steps, char *out)
{
    btkb_keys k;
    char copy[256], *tok;
    btkb_keys_init(&k, 0.08);
    btkb_keys_globals(&k, GLOBALS, 3);
    snprintf(copy, sizeof copy, "%s", steps);
    *out = 0;
    for (tok = strtok(copy, ","); tok; tok = strtok(NULL, ",")) {
        key_event ev[16];
        double at;
        char c;
        int d;
        if (sscanf(tok, "%lf %c %d", &at, &c, &d) != 3)
            continue;
        btkb_keys_tick(&k, at, ev, 16);
        btkb_keys_feed(&k, c == 's' ? BTKB_SPACE : BTKB_DOT1 + (c - '1'), d, at, ev, 16, NULL, NULL);
        strcat(out, btkb_keys_held(&k) ? "1" : "0");
    }
}

static void held_checks(void)
{
    char got[64], d[160];
    int ok;
    /* dot 1 passed on, then let go; dot 7 waiting, then gone on as a bar (after its 80 ms), then let go; M-chord
       with dot 7 (the gesture's keys), all let go */
    held_after_each("0.10 1 1, 0.20 1 0", got);
    ok = !strcmp(got, "10");
    held_after_each("0.10 7 1, 0.30 7 0", d);
    ok = ok && !strcmp(d, "10");
    snprintf(got + strlen(got), sizeof got - strlen(got), " %s", d);
    held_after_each("0.10 7 1, 0.11 1 1, 0.12 3 1, 0.13 4 1, 0.14 s 1, 0.30 1 0, 0.31 3 0, 0.32 4 0, 0.33 s 0, "
                    "0.34 7 0", d);
    ok = ok && !strcmp(d, "1111111110");
    snprintf(got + strlen(got), sizeof got - strlen(got), " %s", d);
    held_after_each("0.10 8 1", d);                     /* dot 8 down, still waiting: held */
    ok = ok && !strcmp(d, "1");
    snprintf(got + strlen(got), sizeof got - strlen(got), " %s", d);
    snprintf(d, sizeof d, "[%s], want [10 10 1111111110 1]", got);
    check("held: keys passed on, a waiting 7 or 8 and a gesture's, until let go", ok, d);
}

static void server_checks(void)
{
    server s;
    pthread_t th;
    btkb b;
    btkb_keys k;
    btkb_msg got[32];
    char msg[256], d[400];
    int absent = 0, n, gone = 0, i, brltty = 0, events = 0;
    double worst = 0;

    btkb_keys_init(&k, 0.08);
    start(&s, &th, 0, "1+1-s+");
    if ((n = session(&s, th, &k, got, 32, &gone)) < 0)
        return;
    check("server: the hello asks for the raw keys, exclusively (BTKB, version 1, flags 3)",
          !memcmp(s.hello, "BTKB", 4) && s.hello[4] == 1 && s.hello[5] == 3, "");
    for (i = 0; i < s.n_acks; i++)
        if (s.ack_ms[i] > worst)
            worst = s.ack_ms[i];
    snprintf(d, sizeof d, "%d answers, the slowest %.1f ms, each 20 00: %s", s.n_acks, worst,
             s.n_acks == 3 && !memcmp(s.ack[0], "\x20\x00", 2) && !memcmp(s.ack[1], "\x20\x00", 2)
             && !memcmp(s.ack[2], "\x20\x00", 2) ? "yes" : "no");
    check("server: every key consumed within the server's 10 ms while the program was busy", s.n_acks == 3
          && worst < 10.0 && !memcmp(s.ack[0], "\x20\x00", 2) && !memcmp(s.ack[2], "\x20\x00", 2), d);
    snprintf(d, sizeof d, "%d: %d/%d/%d %d/%d/%d %d/%d/%d, then gone %d", n, n > 0 ? got[0].kind : -1,
             n > 0 ? got[0].ev.key : 0, n > 0 ? got[0].ev.type : 0, n > 1 ? got[1].kind : -1, n > 1 ? got[1].ev.key : 0,
             n > 1 ? got[1].ev.type : 0, n > 2 ? got[2].kind : -1, n > 2 ? got[2].ev.key : 0, n > 2 ? got[2].ev.type : 0,
             gone);
    check("server: the keys run through and handed on in order, and the server's end told", n == 3 && gone
          && got[0].kind == BTKB_EVENT && got[0].ev.key == evdev_key_of(BTKB_DOT1) && got[0].ev.type == KE_DOWN
          && got[1].kind == BTKB_EVENT && got[1].ev.key == evdev_key_of(BTKB_DOT1) && got[1].ev.type == KE_UP
          && got[2].kind == BTKB_EVENT && got[2].ev.key == ' ' && got[2].ev.type == KE_DOWN, d);

    /* Space, T-chord and dot 8 (the time): the chord for BRLTTY in the same write as the last key's answer */
    btkb_keys_init(&k, 0.08);
    btkb_keys_globals(&k, GLOBALS, 3);
    start(&s, &th, 0, "s+2+3+4+5+8+s-2-3-4-5-8-");
    if ((n = session(&s, th, &k, got, 32, &gone)) < 0)
        return;
    for (i = 0; i < n; i++) {
        brltty += got[i].kind == BTKB_ACTION && got[i].action == BTKB_BRLTTY;
        events += got[i].kind == BTKB_EVENT;
    }
    i = s.n_acks - 1;
    snprintf(d, sizeof d, "%d answers; with the last: %d bytes %02X %02X %02X; after: %d; told %d", s.n_acks,
             i >= 0 ? s.n_with[i] : 0, i >= 0 ? s.with[i][0] : 0, i >= 0 ? s.with[i][1] : 0, i >= 0 ? s.with[i][2] : 0,
             s.n_after, brltty);
    check("server: a global command's chord handed to BRLTTY in the same write as its last key's answer (11 9E 01)",
          s.n_acks == 12 && s.n_with[11] == 3 && !memcmp(s.with[11], "\x11\x9E\x01", 3) && !s.n_after && brltty == 1,
          d);
    for (i = 0; i + 1 < s.n_acks; i++)
        if (s.n_with[i])
            break;
    check("server: nothing but answers before it", i == s.n_acks - 1, "");

    start(&s, &th, 1, "");
    btkb_keys_init(&k, 0.08);
    i = btkb_open(&b, s.path, &k, msg, sizeof msg, &absent);
    stop(&s, th);
    snprintf(d, sizeof d, "[%s]", msg);
    check("server: another program holding the keyboard is said so", !i && strstr(msg, "another program") && !absent,
          d);

    i = btkb_open(&b, "/tmp/test_btkb_no_such.sock", &k, msg, sizeof msg, &absent);
    snprintf(d, sizeof d, "absent %d [%s]", absent, msg);
    check("server: none at all (not a BT Speak) is told apart", !i && absent, d);
    btkb_close(&b);                     /* closing what never opened is safe */
    {   /* an all-zero btkb (a static one never opened: bt = off, --no-bt) closed: its 0s are not fds -- stdin stays */
        static btkb never;
        int before = fcntl(0, F_GETFD) != -1;
        btkb_close(&never);
        check("server: a keyboard never opened, closed, leaves stdin open", !before || fcntl(0, F_GETFD) != -1, "");
    }
    {   /* the console in front, from BLAZIE_BT_CONSOLE's file as from /sys/class/tty/tty0/active */
        char path[64];
        FILE *f;
        int c3, none;
        snprintf(path, sizeof path, "/tmp/test_btkb_%d_console", (int)getpid());
        f = fopen(path, "w");
        fputs("tty3\n", f);
        fclose(f);
        setenv("BLAZIE_BT_CONSOLE", path, 1);
        c3 = btkb_console();
        unlink(path);
        none = btkb_console();
        unsetenv("BLAZIE_BT_CONSOLE");
        snprintf(d, sizeof d, "tty3: %d; no file: %d", c3, none);
        check("console: the one in front read (tty3 is 3), 0 when it cannot be", c3 == 3 && none == 0, d);
    }
}

/* ---- the global commands' table ----------------------------------------------------------------------------------- */
static void write_file(const char *path, const char *text)
{
    FILE *f = fopen(path, "w");
    if (f) {
        fputs(text, f);
        fclose(f);
    }
}

static void globals_checks(void)
{
    char dir[64], path[128], d[200];
    int chords[32], n, i, want[4] = {C_TIME, C_DATE, C_SPACE | 0x26 | 0x40, C_SPACE | C_T | 0xC0}, ok;
    snprintf(dir, sizeof dir, "/tmp/test_btkb_%d_kti", (int)getpid());
    mkdir(dir, 0700);
    snprintf(path, sizeof path, "%s/letters.kti", dir);
    write_file(path, "assignGlobal d Dot1+Dot4+Dot5\nassignGlobal h Dot1+Dot2+Dot5\nassignGlobal m Dot1+Dot3+Dot4\n"
               "assignGlobal t Dot2+Dot3+Dot4+Dot5\nassignGlobal z Dot1+Dot3+Dot5+Dot6\n");
    snprintf(path, sizeof path, "%s/menu.kti", dir);
    write_file(path, "context menu\nrun \\{chord}\\{d}+Dot7 /bin/in-the-menu-context\n");
    snprintf(path, sizeof path, "%s/prologue.kti", dir);
    write_file(path,
        "include letters.kti\n"
        "\n"
        "assignGlobal chord Space+\n"
        "assign toggleOn Dot8\n"
        "\n"
        "bind Dot7+Dot8 MUTE\n"
        "run \\{chord}\\{h} /bin/help\n"
        "run \\{chord}\\{t}+Dot8 /bin/say-time # the time\n"
        "run \\{chord}\\{d}+\\{toggleOn} /bin/say-date\n"
        "run \\{chord}Dot2+Dot3+Dot6+dot7 /bin/slower\n"
        "#run \\{chord}\\{t}+Dot7 /bin/commented\n"
        "run \\{chord}\\{m}+Dot7 /bin/menu-gesture\n"
        "run \\{chord}\\{z}+Dot7 /bin/deep-escape\n"
        "run \\{t}+Dot8 /bin/no-space\n"
        "run \\{chord}\\{nope}+Dot8 /bin/unknown-name\n"
        "run R3+\\{chord}Dot7 /bin/panel-key\n"
        "include menu.kti\n"
        "run \\{chord}\\{t}+Dot7+\\{toggleOn} /bin/after-the-include\n");
    n = btkb_global_chords(path, chords, 32);
    ok = n == 4;
    for (i = 0; ok && i < 4; i++)
        ok = chords[i] == want[i];
    snprintf(d, sizeof d, "%d: %03X %03X %03X %03X", n, n > 0 ? chords[0] : 0, n > 1 ? chords[1] : 0,
             n > 2 ? chords[2] : 0, n > 3 ? chords[3] : 0);
    check("globals: the table's run chords with Space and dot 7 or 8 in the default context, in order", ok, d);
    check("globals: no table passes nothing", btkb_global_chords("/tmp/test_btkb_no_such.kti", chords, 32) == 0, "");
    unlink(path);
    snprintf(path, sizeof path, "%s/menu.kti", dir);
    unlink(path);
    snprintf(path, sizeof path, "%s/letters.kti", dir);
    unlink(path);
    rmdir(dir);
    if (access(BTKB_GLOBALS_TABLE, R_OK) == 0) {    /* on a BT Speak or BT Braille: its own */
        static const int named[5] = {C_TIME, C_DATE, C_SPACE | 0x0C | 0x80 /* battery */,
                                     C_SPACE | 0x3F | 0x40 /* Blazie mode */, C_SPACE | 0x3F | 0x80 /* desktop */};
        int j, found = 0;
        n = btkb_global_chords(NULL, chords, 32);
        for (j = 0; j < 5; j++)
            for (i = 0; i < n; i++)
                found += chords[i] == named[j];
        snprintf(d, sizeof d, "%d of 5 among %d", found, n);
        check("globals: the device's own table has the time, the date, the battery, Blazie and desktop mode",
              found == 5, d);
    } else
        printf("skip globals: the device's own table: not a BT Speak or BT Braille (no %s)\n", BTKB_GLOBALS_TABLE);
}

/* ---- the panning keys, the display --------------------------------------------------------------------------------- */
static void table_checks(void)
{
    char p1[64], p2[64], d[128];
    const char *tables[3];
    int back = 0, adv = 0;
    FILE *f;
    snprintf(p1, sizeof p1, "/tmp/test_btkb_%d_user.kti", (int)getpid());
    snprintf(p2, sizeof p2, "/tmp/test_btkb_%d_shipped.kti", (int)getpid());
    f = fopen(p1, "w");
    fputs("# Generated by navigation-key-setup\nbind L1 CHRLT\nbind R2+R3 FWINRT\nbind L3 FWINLT\nbind R1 FWINRT\n", f);
    fclose(f);
    f = fopen(p2, "w");
    fputs("bind R2 FWINLT\nbind R3 FWINRT\n", f);
    fclose(f);
    tables[0] = p1; tables[1] = p2; tables[2] = NULL;
    btkb_panning_keys(tables, &back, &adv);
    snprintf(d, sizeof d, "back %03X advance %03X", back, adv);
    check("panning keys: the user's table first, a combination left out (L3 back, R1 advance)",
          back == BTKB_NAV0 + 2 && adv == BTKB_NAV0 + 3, d);
    tables[0] = "/tmp/test_btkb_none.kti"; tables[1] = p2;
    btkb_panning_keys(tables, &back, &adv);
    snprintf(d, sizeof d, "back %03X advance %03X", back, adv);
    check("panning keys: the shipped table when the user has none (R2, R3)", back == BTKB_NAV0 + 4
          && adv == BTKB_NAV0 + 5, d);
    tables[0] = NULL;
    btkb_panning_keys(tables, &back, &adv);
    check("panning keys: no table at all: R2 and R3", back == BTKB_NAV0 + 4 && adv == BTKB_NAV0 + 5, "");
    unlink(p1);
    unlink(p2);
    globals_checks();
    {
        unsigned char cells[18], out[40];
        int i, ok = 1;
        for (i = 0; i < 18; i++)
            cells[i] = (unsigned char)(i + 1);
        memset(out, 0xAA, sizeof out);
        brl_layout(cells, 18, out, 40);
        for (i = 0; i < 40; i++)
            ok &= out[i] == (i < 18 ? i + 1 : 0);
        brl_layout(cells, 18, out, 12);
        for (i = 0; i < 12; i++)
            ok &= out[i] == i + 1;
        check("display: the 18 cells at the left of 40, blank beyond; cut to a 12-cell display", ok, "");
    }
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "--globals")) {
        int chords[BTKB_MAX_GLOBAL], n = btkb_global_chords(argv[2], chords, BTKB_MAX_GLOBAL), i;
        for (i = 0; i < n; i++)
            printf("%03X\n", chords[i]);
        return 0;
    }
    keys_checks();
    held_checks();
    server_checks();
    table_checks();
    printf("%s: %d failure%s\n", failures ? "FAIL" : "ok", failures, failures == 1 ? "" : "s");
    return failures != 0;
}
