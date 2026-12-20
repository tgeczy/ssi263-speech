/* btkb_linux.c -- see btkb_linux.h. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include <time.h>
#include <sys/socket.h>
#include <sys/un.h>
#include "btkb_linux.h"
#include "evdev_linux.h"

/* ---- the keys ------------------------------------------------------------------------------------------------------ */
/* the chord keys as bits: the space bar, dots 1-8 */
#define G_SPACE 1
#define G_DOT(n) (1 << (n))
#define G_78 (G_DOT(7) | G_DOT(8))
#define G_MENU (G_SPACE | G_DOT(1) | G_DOT(3) | G_DOT(4) | G_DOT(7))                /* M-chord with dot 7 */
#define G_QUIT (G_SPACE | G_DOT(1) | G_DOT(3) | G_DOT(5) | G_DOT(6) | G_DOT(7))     /* Z-chord with dot 7 */

void btkb_keys_init(btkb_keys *k, double gesture_s)
{
    memset(k, 0, sizeof *k);
    k->gesture_s = gesture_s;
}

void btkb_keys_reset(btkb_keys *k)
{
    btkb_keys keep = *k;
    btkb_keys_init(k, keep.gesture_s);
    btkb_keys_globals(k, keep.global, keep.n_global);
}

void btkb_keys_globals(btkb_keys *k, const int *chords, int n)
{
    k->n_global = n < BTKB_MAX_GLOBAL ? n : BTKB_MAX_GLOBAL;
    memcpy(k->global, chords, sizeof *chords * (size_t)k->n_global);
}

/* G_* bits as the server's chord bits (dots 1-8 bits 0-7, space bit 8) */
static int chord_bits(int g)
{
    return ((g >> 1) & 0xFF) | (g & G_SPACE ? 0x100 : 0);
}

int btkb_keys_busy(const btkb_keys *k)
{
    return k->swallow != 0;
}

static int deferred_held(const btkb_keys *k);

int btkb_keys_held(const btkb_keys *k)
{
    if (getenv("BTKB_BREAK") && !strcmp(getenv("BTKB_BREAK"), "held"))
        return btkb_keys_busy(k);               /* the tests' control: a gesture's keys only, as before */
    return k->swallow || k->passed || deferred_held(k);
}

static int put(key_event *out, int n, int cap, int code, int down)
{
    if (n < cap) {
        out[n].key = evdev_key_of(code);
        out[n].mods = 0;
        out[n].type = down ? KE_DOWN : KE_UP;
        n++;
    }
    return n;
}

static int bit_of(int code)
{
    if (code == BTKB_SPACE)
        return G_SPACE;
    if (code >= BTKB_DOT1 && code <= BTKB_DOT8)
        return G_DOT(code - BTKB_DOT1 + 1);
    return 0;
}

/* the 7s and 8s waiting that are still down */
static int deferred_held(const btkb_keys *k)
{
    int held = 0, i;
    for (i = 0; i < k->n_deferred; i++) {
        if (k->deferred_down[i]) held |= bit_of(k->deferred_code[i]);
        else held &= ~bit_of(k->deferred_code[i]);
    }
    return held;
}

/* a gesture begins with these keys down: none of it reaches the unit; keys already gone on are dropped (*reset) */
static void gesture_begin(btkb_keys *k, int bits, int *reset)
{
    if (k->passed && reset)
        *reset = 1;
    k->seen = k->swallow = bits | k->passed;
    k->passed = 0;
    k->n_deferred = 0;
}

int btkb_keys_feed(btkb_keys *k, int code, int down, double now, key_event *out, int cap, int *action, int *reset)
{
    int bit = bit_of(code);
    if (!bit)                                   /* the panel's keys: the unit's, as they are */
        return put(out, 0, cap, code, down);
    if (down) {
        if (k->swallow) {                       /* more keys of a gesture */
            k->seen |= bit;
            k->swallow |= bit;
            return 0;
        }
        if ((bit & G_78) && (k->passed & ~G_78)) {  /* 7 or 8 joining a chord's keys: the chord is the program's */
            gesture_begin(k, bit | deferred_held(k), reset);
            return 0;
        }
        if (!(bit & G_78) && deferred_held(k)) {    /* a chord's key joining a waiting 7 or 8: likewise */
            gesture_begin(k, bit | deferred_held(k), reset);
            return 0;
        }
        if ((bit & G_78) && !(k->passed & bit)) {   /* 7 or 8 alone so far: waits to see */
            if (!k->n_deferred)
                k->defer_until = now + k->gesture_s;
            if (k->n_deferred < BTKB_MAX_DEFER) {
                k->deferred_code[k->n_deferred] = code;
                k->deferred_down[k->n_deferred++] = 1;
            }
            return 0;
        }
        k->passed |= bit;
        return put(out, 0, cap, code, 1);
    }
    if (k->swallow & bit) {                     /* a gesture's key up; the last one decides */
        k->swallow &= ~bit;
        if (!k->swallow) {
            int i, act = k->seen == G_MENU ? BTKB_MENU : k->seen == G_QUIT ? BTKB_QUIT : BTKB_NONE;
            k->brltty = 0;
            for (i = 0; act == BTKB_NONE && i < k->n_global; i++)
                if (k->global[i] == chord_bits(k->seen)) {
                    act = BTKB_BRLTTY;
                    k->brltty = k->global[i];
                }
            if (action)
                *action = act;
            k->seen = 0;
        }
        return 0;
    }
    if ((bit & G_78) && k->n_deferred) {        /* a 7 or 8 tapped while it waited: a tap of the bar */
        if (k->n_deferred < BTKB_MAX_DEFER) {
            k->deferred_code[k->n_deferred] = code;
            k->deferred_down[k->n_deferred++] = 0;
        }
        return 0;
    }
    if (!(k->passed & bit))
        return 0;                               /* an up whose down this never saw (the keyboard taken mid-press) */
    k->passed &= ~bit;
    return put(out, 0, cap, code, 0);
}

int btkb_keys_tick(btkb_keys *k, double now, key_event *out, int cap)
{
    int n = 0, i;
    if (!k->n_deferred || now < k->defer_until)
        return 0;
    for (i = 0; i < k->n_deferred; i++) {
        n = put(out, n, cap, k->deferred_code[i], k->deferred_down[i]);
        if (k->deferred_down[i]) k->passed |= bit_of(k->deferred_code[i]);
        else k->passed &= ~bit_of(k->deferred_code[i]);
    }
    k->n_deferred = 0;
    return n;
}

double btkb_keys_deadline(const btkb_keys *k)
{
    return k->n_deferred ? k->defer_until : -1.0;
}

/* ---- the server ---------------------------------------------------------------------------------------------------- */
/* the wire (BT Speak Libraries/kb_proto.h, protocol version 1) */
#define KB_VERSION 1
#define KB_STATUS_OK 0
#define KB_STATUS_BUSY 1
#define KB_MSG_KEY_EVENT 0x01
#define KB_MSG_CHORD_EVENT 0x02
#define KB_MSG_INJECT_CHORD 0x11
#define KB_MSG_ACK 0x20
#define KB_ACK_CONSUME 0
#define KB_FLAG_EXCLUSIVE 1
#define KB_FLAG_WANT_RAW 2
#define HELLO_WAIT_MS 500                   /* the server answers from its main loop (its own client waits 10 ms) */

static int read_exact(int fd, unsigned char *buf, int n, int wait_ms)
{
    int got = 0;
    while (got < n) {
        struct pollfd p;
        ssize_t r;
        p.fd = fd;
        p.events = POLLIN;
        if (wait_ms >= 0 && poll(&p, 1, wait_ms) <= 0)
            return 0;
        r = read(fd, buf + got, (size_t)(n - got));
        if (r < 0 && errno == EINTR)
            continue;
        if (r <= 0)
            return 0;
        got += (int)r;
    }
    return 1;
}

/* the reader thread is the socket's only writer: its answers, and a chord for BRLTTY with one */
static int send_all(int fd, const unsigned char *m, int n)
{
    return write(fd, m, (size_t)n) == n;
}

/* the keys' state: the reader thread feeds it, the program asks btkb_busy */
static pthread_mutex_t keys_lock = PTHREAD_MUTEX_INITIALIZER;

static double mono(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

#define GONE_MSG 0x7FFF

/* one btkb_msg to the program, 12 bytes: atomic on a pipe; a full pipe drops it */
static void post(btkb *b, int kind, const key_event *ev, int action)
{
    int m[3];
    m[0] = kind;
    m[1] = ev ? ev->key : action;
    m[2] = ev ? ev->type : 0;
    if (write(b->pipe_w, m, sizeof m) != (ssize_t)sizeof m) {}
}

/* every key: answered at once (consumed: the unit's, never BRLTTY's), run through the keys, what came of it handed to
   the program; a global command's chord in the same write as the answer (btkb_linux.h) */
static void *reader(void *arg)
{
    btkb *b = (btkb *)arg;
    /* the tests' control: the chord a moment after the answer, as the program first sent it */
    int late = getenv("BTKB_BREAK") && !strcmp(getenv("BTKB_BREAK"), "late-inject");
    for (;;) {
        struct pollfd p[2];
        unsigned char id, rest[3], reply[5] = {KB_MSG_ACK, KB_ACK_CONSUME, KB_MSG_INJECT_CHORD, 0, 0};
        key_event ev[2 * BTKB_MAX_DEFER + 2];
        int n, i, action = BTKB_NONE, reset = 0, chord = 0, wait = -1;
        double d, now = mono();
        pthread_mutex_lock(&keys_lock);
        d = btkb_keys_deadline(b->keys);
        pthread_mutex_unlock(&keys_lock);
        if (d >= 0)
            wait = d > now ? (int)((d - now) * 1000) + 1 : 0;
        p[0].fd = b->sock; p[0].events = POLLIN;
        p[1].fd = b->stop_r; p[1].events = POLLIN;
        n = poll(p, 2, wait);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            break;
        }
        if (p[1].revents)
            return NULL;                        /* btkb_close: it says nothing */
        now = mono();
        /* a 7 or 8 that waited long enough is a bar, before anything that came after its wait */
        pthread_mutex_lock(&keys_lock);
        n = btkb_keys_tick(b->keys, now, ev, BTKB_MAX_DEFER);
        pthread_mutex_unlock(&keys_lock);
        for (i = 0; i < n; i++)
            post(b, BTKB_EVENT, &ev[i], 0);
        if (!(p[0].revents & (POLLIN | POLLHUP | POLLERR)))
            continue;
        if (!read_exact(b->sock, &id, 1, -1))
            break;
        if (id == KB_MSG_KEY_EVENT) {
            if (!read_exact(b->sock, rest, 3, 100))
                break;
        } else if (id == KB_MSG_CHORD_EVENT) {  /* not asked for; answered all the same */
            if (!read_exact(b->sock, rest, 2, 100))
                break;
        } else
            break;                              /* the protocol is not one we know */
        n = 0;
        if (id == KB_MSG_KEY_EVENT) {
            pthread_mutex_lock(&keys_lock);
            n = btkb_keys_feed(b->keys, rest[0] | rest[1] << 8, rest[2] != 0, now, ev, 2 * BTKB_MAX_DEFER + 2,
                               &action, &reset);
            chord = action == BTKB_BRLTTY ? b->keys->brltty : 0;
            pthread_mutex_unlock(&keys_lock);
        }
        reply[3] = (unsigned char)(chord & 0xFF);
        reply[4] = (unsigned char)(chord >> 8);
        if (!send_all(b->sock, reply, chord && !late ? 5 : 2))
            break;
        if (chord && late) {
            usleep(5000);
            if (!send_all(b->sock, reply + 2, 3))
                break;
        }
        if (reset)
            post(b, BTKB_RESET, NULL, 0);
        for (i = 0; i < n; i++)
            post(b, BTKB_EVENT, &ev[i], 0);
        if (action != BTKB_NONE)
            post(b, BTKB_ACTION, NULL, action);
    }
    post(b, GONE_MSG, NULL, 0);
    return NULL;
}

int btkb_open(btkb *b, const char *path, btkb_keys *keys, char *msg, int msglen, int *absent)
{
    struct sockaddr_un addr;
    unsigned char hello[8] = {'B', 'T', 'K', 'B', KB_VERSION, KB_FLAG_EXCLUSIVE | KB_FLAG_WANT_RAW, 0, 0}, resp[8];
    int fds[2], attempt;
    pthread_t th;
    memset(b, 0, sizeof *b);
    b->keys = keys;
    b->sock = b->pipe_r = b->pipe_w = b->stop_r = b->stop_w = -1;
    b->opened = 1;
    if (absent)
        *absent = 0;
    if (!path || !*path)
        path = BTKB_SOCKET;
    memset(&addr, 0, sizeof addr);
    addr.sun_family = AF_UNIX;
    snprintf(addr.sun_path, sizeof addr.sun_path, "%s", path);
    for (attempt = 0; attempt < 3; attempt++) { /* a busy device can miss the hello's answer: try again */
        b->sock = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (b->sock < 0) {
            snprintf(msg, (size_t)msglen, "no socket: %s", strerror(errno));
            return 0;
        }
        if (connect(b->sock, (struct sockaddr *)&addr, sizeof addr) < 0) {
            int e = errno;
            close(b->sock);
            b->sock = -1;
            if (absent)
                *absent = e == ENOENT || e == ECONNREFUSED;
            snprintf(msg, (size_t)msglen, "no keyboard server at %s (%s)", path, strerror(e));
            return 0;
        }
        if (write(b->sock, hello, sizeof hello) == (ssize_t)sizeof hello
                && read_exact(b->sock, resp, sizeof resp, HELLO_WAIT_MS))
            break;
        close(b->sock);
        b->sock = -1;
    }
    if (b->sock < 0) {
        snprintf(msg, (size_t)msglen, "the keyboard server at %s did not answer", path);
        return 0;
    }
    if (memcmp(resp, "BTKB", 4) || resp[5] != KB_STATUS_OK) {
        snprintf(msg, (size_t)msglen, resp[5] == KB_STATUS_BUSY && !memcmp(resp, "BTKB", 4)
                 ? "another program holds the keyboard" : "the keyboard server refused (status %d)", resp[5]);
        close(b->sock);
        b->sock = -1;
        return 0;
    }
    if (pipe2(fds, O_CLOEXEC | O_NONBLOCK) < 0) {
        snprintf(msg, (size_t)msglen, "no pipe: %s", strerror(errno));
        btkb_close(b);
        return 0;
    }
    b->pipe_r = fds[0];
    b->pipe_w = fds[1];
    if (pipe2(fds, O_CLOEXEC) < 0) {
        snprintf(msg, (size_t)msglen, "no pipe: %s", strerror(errno));
        btkb_close(b);
        return 0;
    }
    b->stop_r = fds[0];
    b->stop_w = fds[1];
    if (pthread_create(&th, NULL, reader, b) != 0) {
        snprintf(msg, (size_t)msglen, "no thread");
        btkb_close(b);
        return 0;
    }
    b->thread = (unsigned long)th;
    b->running = 1;
    snprintf(msg, (size_t)msglen, "the keyboard server at %s", path);
    return 1;
}

void btkb_close(btkb *b)
{
    if (!b->opened)                     /* never opened: its fds are 0s, which must never be closed (stdin) */
        return;
    if (b->running) {
        if (write(b->stop_w, "x", 1) != 1) {}
        pthread_join((pthread_t)b->thread, NULL);
        b->running = 0;
    }
    if (b->sock >= 0) close(b->sock);            /* the server gives the keyboard back to BRLTTY */
    if (b->pipe_r >= 0) close(b->pipe_r);
    if (b->pipe_w >= 0) close(b->pipe_w);
    if (b->stop_r >= 0) close(b->stop_r);
    if (b->stop_w >= 0) close(b->stop_w);
    b->sock = b->pipe_r = b->pipe_w = b->stop_r = b->stop_w = -1;
}

int btkb_fd(const btkb *b)
{
    return b->running ? b->pipe_r : -1;
}

int btkb_read(btkb *b, btkb_msg *out, int cap)
{
    int m[3 * 64];
    ssize_t got;
    int n = 0, i;
    if (cap > 64)
        cap = 64;
    got = read(b->pipe_r, m, sizeof m[0] * 3 * (size_t)cap);
    if (got <= 0)
        return got < 0 && errno == EAGAIN ? 0 : -1;
    for (i = 0; (ssize_t)((i + 3) * sizeof m[0]) <= got; i += 3) {
        if (m[i] == GONE_MSG) {         /* what came before it first, and the end put back for the next call (the
                                           reader has stopped: nothing comes after it) */
            if (n)
                post(b, GONE_MSG, NULL, 0);
            return n ? n : -1;
        }
        memset(&out[n], 0, sizeof out[n]);
        out[n].kind = m[i];
        if (m[i] == BTKB_EVENT) {
            out[n].ev.key = m[i + 1];
            out[n].ev.type = m[i + 2];
        } else
            out[n].action = m[i + 1];
        n++;
    }
    return n;
}

int btkb_busy(btkb *b)
{
    int busy;
    if (!b->running || !b->keys)
        return 0;
    pthread_mutex_lock(&keys_lock);
    busy = btkb_keys_busy(b->keys);
    pthread_mutex_unlock(&keys_lock);
    return busy;
}

int btkb_held(btkb *b)
{
    int held;
    if (!b->running || !b->keys)
        return 0;
    pthread_mutex_lock(&keys_lock);
    held = btkb_keys_held(b->keys);
    pthread_mutex_unlock(&keys_lock);
    return held;
}

int btkb_console(void)
{
    const char *path = getenv("BLAZIE_BT_CONSOLE") ? getenv("BLAZIE_BT_CONSOLE") : "/sys/class/tty/tty0/active";
    FILE *f = fopen(path, "r");
    int n = 0;
    if (f) {
        if (fscanf(f, "tty%d", &n) != 1)
            n = 0;
        fclose(f);
    }
    return n;
}

int btkb_own_console(void)
{
    const char *name = ttyname(0);
    char *end;
    long n;
    if (!name || strncmp(name, "/dev/tty", 8) || !name[8])
        return 0;
    n = strtol(name + 8, &end, 10);
    return *end || n < 1 || n > 63 ? 0 : (int)n;
}

/* ---- the panning keys ---------------------------------------------------------------------------------------------- */
static const char *const DEVICE_TABLES[] = {
    "/var/lib/BTSpeak/btbraille-nav-keys.kti",  /* the user's (BT Speak's nav_keys.py: Braille Settings) */
    "/etc/xdg/brltty/btbraille-nav-keys.kti",   /* the shipped default */
    NULL,
};

static int nav_code(const char *name)
{
    static const char *const NAMES[] = {"L1", "L2", "L3", "R1", "R2", "R3"};
    int i;
    for (i = 0; i < 6; i++)
        if (!strcasecmp(name, NAMES[i]))
            return BTKB_NAV0 + i;
    return -1;
}

void btkb_panning_keys(const char *const *tables, int *back_code, int *advance_code)
{
    int i;
    if (!tables)
        tables = DEVICE_TABLES;
    for (i = 0; tables[i]; i++) {
        FILE *f = fopen(tables[i], "r");
        char line[256];
        int back = -1, adv = -1;
        if (!f)
            continue;
        while (fgets(line, sizeof line, f)) {   /* "bind R2 FWINLT": one key alone, as navigation-key-setup writes */
            char key[32], cmd[32];
            if (sscanf(line, " bind %31s %31s", key, cmd) != 2 || strchr(key, '+'))
                continue;
            if (!strcasecmp(cmd, "FWINLT"))
                back = nav_code(key);
            else if (!strcasecmp(cmd, "FWINRT"))
                adv = nav_code(key);
        }
        fclose(f);
        *back_code = back;                      /* the first table there is the one BRLTTY reads */
        *advance_code = adv;
        return;
    }
    *back_code = nav_code("R2");
    *advance_code = nav_code("R3");
}

/* ---- the global commands ------------------------------------------------------------------------------------------- */
#define KTI_DEPTH 8                     /* includes within includes; BRLTTY's own tables go two deep */

typedef struct { char name[32], value[96]; } kti_var;
typedef struct {
    kti_var everywhere[512];            /* assignGlobal (the device's own tables: 66) */
    kti_var local[512];                 /* assign: each file's own above its includer's */
    int n_everywhere, n_local;
    int *chords, cap, n;
} kti_read;

static const char *kti_value(const kti_read *r, const char *name)
{
    int i;
    for (i = r->n_local - 1; i >= 0; i--)
        if (!strcmp(r->local[i].name, name))
            return r->local[i].value;
    for (i = 0; i < r->n_everywhere; i++)
        if (!strcmp(r->everywhere[i].name, name))
            return r->everywhere[i].value;
    return NULL;
}

/* a variable set among vars[from..*n) */
static void kti_set(kti_var *vars, int *n, int cap, int from, const char *name, const char *value)
{
    int i;
    for (i = from; i < *n && strcmp(vars[i].name, name); i++) {}
    if (i == *n) {
        if (*n == cap)
            return;
        (*n)++;
    }
    snprintf(vars[i].name, sizeof vars[i].name, "%s", name);
    snprintf(vars[i].value, sizeof vars[i].value, "%s", value);
}

/* \{chord}\{t}+Dot8 as the server's chord bits; 0 when a name is unknown or a key is not Space or a dot */
static int kti_chord(const kti_read *r, const char *keys)
{
    char text[256], *key, *save;
    size_t len = 0;
    int bits = 0;
    while (*keys) {
        const char *add = keys, *end;
        size_t n = 1;
        if (keys[0] == '\\' && keys[1] == '{') {
            char name[32];
            if (!(end = strchr(keys + 2, '}')) || (size_t)(end - keys - 2) >= sizeof name)
                return 0;
            memcpy(name, keys + 2, (size_t)(end - keys - 2));
            name[end - keys - 2] = 0;
            if (!(add = kti_value(r, name)))
                return 0;
            n = strlen(add);
            keys = end + 1;
        } else
            keys++;
        if (len + n >= sizeof text)
            return 0;
        memcpy(text + len, add, n);
        len += n;
    }
    text[len] = 0;
    for (key = strtok_r(text, "+", &save); key; key = strtok_r(NULL, "+", &save)) {
        if (!strcasecmp(key, "space"))
            bits |= 0x100;
        else if (!strncasecmp(key, "dot", 3) && key[3] >= '1' && key[3] <= '8' && !key[4])
            bits |= 1 << (key[3] - '1');
        else
            return 0;
    }
    return bits;
}

static void kti_file(kti_read *r, const char *path, int depth)
{
    FILE *f = fopen(path, "r");
    char line[512], context[32] = "default";
    int mine = r->n_local;              /* this file's own variables from here */
    if (!f)
        return;
    while (fgets(line, sizeof line, f)) {
        char *w[3], *word, *save;
        int n = 0;
        for (word = strtok_r(line, " \t\r\n", &save); word && *word != '#' && n < 3;
             word = strtok_r(NULL, " \t\r\n", &save))
            w[n++] = word;
        if (n < 2)
            continue;
        if (!strcasecmp(w[0], "include") && depth < KTI_DEPTH) {
            char inc[512];
            const char *slash = strrchr(path, '/');
            if (w[1][0] == '/' || !slash)
                snprintf(inc, sizeof inc, "%s", w[1]);
            else
                snprintf(inc, sizeof inc, "%.*s/%s", (int)(slash - path), path, w[1]);
            kti_file(r, inc, depth + 1);
        } else if (!strcasecmp(w[0], "context"))
            snprintf(context, sizeof context, "%s", w[1]);
        else if (!strcasecmp(w[0], "assignGlobal"))
            kti_set(r->everywhere, &r->n_everywhere, 512, 0, w[1], n > 2 ? w[2] : "");
        else if (!strcasecmp(w[0], "assign") || (!strcasecmp(w[0], "assignDefault") && !kti_value(r, w[1])))
            kti_set(r->local, &r->n_local, 512, mine, w[1], n > 2 ? w[2] : "");
        else if (!strcasecmp(w[0], "run") && !strcasecmp(context, "default") && n > 2) {
            int c = kti_chord(r, w[1]), i;
            if (!(c & 0x100) || !(c & 0xC0) || c == chord_bits(G_MENU) || c == chord_bits(G_QUIT))
                continue;
            for (i = 0; i < r->n && r->chords[i] != c; i++) {}
            if (i == r->n && r->n < r->cap)
                r->chords[r->n++] = c;
        }
    }
    fclose(f);
    r->n_local = mine;                  /* its own variables go with it */
}

int btkb_global_chords(const char *table, int *chords, int cap)
{
    kti_read *r = calloc(1, sizeof *r);
    int n;
    if (!r)
        return 0;
    r->chords = chords;
    r->cap = cap;
    if (!table)
        table = getenv("BLAZIE_BT_GLOBALS") ? getenv("BLAZIE_BT_GLOBALS") : BTKB_GLOBALS_TABLE;
    kti_file(r, table, 0);
    n = r->n;
    free(r);
    return n;
}
