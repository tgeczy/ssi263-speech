/* btkb_linux.h -- the BT Speak's and the BT Braille's own keyboard (Blazie Technologies' notetakers), read from the
 * device's keyboard server, where each key goes down and comes up: the Braille Lite's chords as the Windows app has
 * them, keys held included.
 *
 * The server: /run/BTSpeak/keyboard-socket, a Unix socket served by kb_driver on a BT Speak and by braille_spi on a
 * BT Braille (the BT Speak's own Libraries/kb_proto.h and kb_client.c say the protocol; it is written out here, so
 * nothing of the BT Speak's is needed to build).  A client says hello asking for exclusive access to the raw keys:
 * then every key goes to it first, and each must be answered within 10 ms (consumed, or passed on to BRLTTY) or the
 * server drops the client -- so a thread of its own reads and answers them, consuming all, runs them through
 * btkb_keys, and hands what comes of them on through a pipe the program polls.  Closing the socket gives the keyboard
 * back to BRLTTY (the server presses again, for BRLTTY, any key still held).
 *
 * A chord for BRLTTY goes in the same write as its last key's answer: the server reads a key's answer the moment it
 * has sent the key, so a chord there in its place would cost the keyboard (the server takes it for a broken answer),
 * and the thread that answers is the only one that knows no key is waiting.
 *
 * The keyboard is the unit's only while the console the program took it on is in front: a global command that opens a
 * program on another console, another session chosen, a dialog anywhere -- the keyboard is BRLTTY's there until the
 * program's console is in front again (btkb_console).
 *
 * The keys: space and dots 1-8 (the BT Speak's whole keypad), and on a BT Braille its six navigation keys (L1-L3,
 * R1-R3) and 40 routing keys, as Linux input codes (KEY_SPACE, KEY_BRL_DOT1.., BTN_0..).
 *
 * btkb_keys -- portable, no platform calls -- makes key_events of them, with the BT frontend's two gestures (Leo,
 * #4: src/platforms/btspeak/keymap.py), each acted on when all its keys are up: M-chord with dot 7 (space, dots 1 3 4
 * 7) opens the program's menu, Z-chord with dot 7 (space, dots 1 3 5 6 7) saves the unit and ends the program.  The
 * Braille Lite has no dots 7 and 8, so any chord with one is the program's, and none of it reaches the unit.  Dot 7
 * or 8 alone is a bar ([keys] back, advance): it waits gesture_s for a chord's other keys before it goes on as one,
 * and a chord typed while it is held is the unit's bar and chord.  The BT Speak's own global commands with dot 7 or 8
 * (the time, the date, the battery, Blazie and desktop mode: those BRLTTY's prologue.kti runs a program for) are
 * handed back to BRLTTY as chords when all their keys are up; the rest are typed into the terminal by BRLTTY in Blazie
 * mode, the emulator's own terminal, so they stay nothing (the frontend's global_commands.py: the same table, read
 * the same way).
 */
#ifndef BLAZIE_BTKB_LINUX_H
#define BLAZIE_BTKB_LINUX_H

#include "keys.h"

#define BTKB_SOCKET "/run/BTSpeak/keyboard-socket"

/* Linux's input codes for the BT keyboards' keys (linux/input-event-codes.h) */
#define BTKB_SPACE 57
#define BTKB_DOT1 0x1f1                 /* KEY_BRL_DOT1; dot n is BTKB_DOT1 + n - 1 */
#define BTKB_DOT7 0x1f7
#define BTKB_DOT8 0x1f8
#define BTKB_NAV0 0x100                 /* BTN_0: the BT Braille's L1; L2, L3, R1, R2, R3 follow */
/* BRLTTY's table of the global commands, which every mode's keyboard table includes first */
#define BTKB_GLOBALS_TABLE "/etc/xdg/brltty/prologue.kti"

/* ---- the keys (portable) ------------------------------------------------------------------------------------------ */
#define BTKB_MAX_DEFER 8
#define BTKB_MAX_GLOBAL 64

typedef struct {
    double gesture_s;                   /* how long a 7 or 8 waits for a gesture's other keys */
    int passed;                         /* the chord keys gone on to the unit and down now (G_* bits) */
    int deferred_code[BTKB_MAX_DEFER], deferred_down[BTKB_MAX_DEFER], n_deferred;
    double defer_until;
    int seen;                           /* a gesture's keys so far (G_* bits; 0: no gesture) */
    int swallow;                        /* its keys still down: their ups are the gesture's */
    int global[BTKB_MAX_GLOBAL], n_global;  /* the global commands' chords (the server's bits: dots 0-7, space 8) */
    int brltty;                         /* BTKB_BRLTTY's chord: the reader thread hands it to BRLTTY with the key's
                                           answer (KB_MSG_INJECT_CHORD) */
} btkb_keys;

/* what a gesture asks for (btkb_keys_feed's *action); BTKB_BRLTTY: a global command, its chord in k->brltty */
enum { BTKB_NONE, BTKB_MENU, BTKB_QUIT, BTKB_BRLTTY };

void btkb_keys_init(btkb_keys *k, double gesture_s);
/* one key from the server (its input code, 1 down / 0 up) at `now` (seconds): the key_events for the unit into out
   (KE_DOWN / KE_UP, at most cap); how many.  *action: BTKB_MENU or BTKB_QUIT when a gesture's last key came up;
   *reset: 1 when the keys the shell holds must be dropped (keys that went on to the unit became a gesture's).  Either
   may be NULL. */
int btkb_keys_feed(btkb_keys *k, int code, int down, double now, key_event *out, int cap, int *action, int *reset);
/* the time passing: a 7 or 8 that waited long enough goes on as a bar; how many key_events */
int btkb_keys_tick(btkb_keys *k, double now, key_event *out, int cap);
/* when btkb_keys_tick has something to do; -1: nothing waits */
double btkb_keys_deadline(const btkb_keys *k);
/* everything let go (the menu opened, the keyboard given back); the global commands kept */
void btkb_keys_reset(btkb_keys *k);
/* the chords that are BRLTTY's global commands (btkb_global_chords'), at most BTKB_MAX_GLOBAL */
void btkb_keys_globals(btkb_keys *k, const int *chords, int n);
/* 1 while a gesture's keys are still down (the menu waits for them before it gives the keyboard back) */
int btkb_keys_busy(const btkb_keys *k);
/* 1 while any of the chord keys is down: passed on to the unit, a 7 or 8 waiting, or a gesture's (the keyboard is not
   given up for another console until none is).  The panel's keys go on as they are and are not counted */
int btkb_keys_held(const btkb_keys *k);

/* ---- the server (Linux) ------------------------------------------------------------------------------------------ */
typedef struct {
    int sock;                           /* the server's socket, -1 when not connected */
    int pipe_r, pipe_w;                 /* the reader thread to the program: btkb_msg's, 12 bytes each */
    int stop_r, stop_w;                 /* the program to the reader thread: stop */
    unsigned long thread;               /* pthread_t */
    int running;
    int opened;                         /* btkb_open has set the fds (an all-zero btkb is one never opened) */
    btkb_keys *keys;                    /* the reader thread's while it runs: btkb_busy asks it safely */
} btkb;

/* what came of the keys, in order (btkb_read) */
enum { BTKB_EVENT, BTKB_RESET, BTKB_ACTION };
typedef struct {
    int kind;                           /* BTKB_EVENT: ev, for the unit; BTKB_RESET: drop the keys the shell holds;
                                           BTKB_ACTION: a gesture's action (BTKB_MENU, BTKB_QUIT, BTKB_BRLTTY: the
                                           chord already handed to BRLTTY) */
    key_event ev;
    int action;
} btkb_msg;

/* Connects to the server at path (NULL: BTKB_SOCKET) and takes the keyboard, exclusively, its keys run through `keys`
   (set up by the caller; the reader thread's until btkb_close).  1 on success; 0 with the reason in msg (no server
   here, another program holds the keyboard, ...); *absent (NULL: not wanted) is 1 when there is no server at all (not
   a BT Speak or BT Braille). */
int btkb_open(btkb *b, const char *path, btkb_keys *keys, char *msg, int msglen, int *absent);
/* gives the keyboard back to BRLTTY (safe when not open, and on an all-zero btkb never opened: a static one) */
void btkb_close(btkb *b);
/* the fd to poll for what came of the keys (-1 when not open) */
int btkb_fd(const btkb *b);
/* what came of the keys, at most cap; how many, or -1 when the server is gone (then btkb_close it) */
int btkb_read(btkb *b, btkb_msg *out, int cap);
/* 1 while a gesture's keys are still down (btkb_keys_busy, asked of the reader thread's keys) */
int btkb_busy(btkb *b);
/* 1 while any chord key is down (btkb_keys_held, asked of the reader thread's keys) */
int btkb_held(btkb *b);

/* The console in front (/sys/class/tty/tty0/active: tty1 is 1); 0 when that cannot be read.  BLAZIE_BT_CONSOLE names
   another file to read it from (the tests'). */
int btkb_console(void);
/* The console this program runs on (its standard input /dev/ttyN: N); 0 when that is not a console (a terminal
   window, ssh, a pty) */
int btkb_own_console(void);

/* The chords BRLTTY's table runs a program for in its default context with Space and dot 7 or 8, M-chord and Z-chord
   with dot 7 left out (the program's), in the table's order: how many, at most cap; 0 with no table.  The table: NULL
   is BLAZIE_BT_GLOBALS if set (the tests'), else BTKB_GLOBALS_TABLE.  BRLTTY's rules (Programs/ktb_compile.c,
   datafile.c): an include's own variable level under its includer's and its context put back after it, assignGlobal
   for every file, key names in any case. */
int btkb_global_chords(const char *table, int *chords, int cap);

/* The BT Braille's panning keys as the user set them for BRLTTY (Blazie mode's navigation-key table: the user's own
   under /var/lib/BTSpeak, else the shipped one; else R2 and R3, the shipped default): the input codes of the keys
   bound to FWINLT (back) and FWINRT (advance), -1 each when none.  `tables`: the files to try, NULL for the
   device's own. */
void btkb_panning_keys(const char *const *tables, int *back_code, int *advance_code);

#endif
