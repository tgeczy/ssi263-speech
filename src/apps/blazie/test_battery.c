/* test_battery.c -- the battery as the units see it (emu_battery), as the BT Speak's worker passes on the device's own:
 * the battery gauge of the Braille Lite and the Braille 'n Speak 2000 (../../csrc/blazie/bl_gauge.h), whose status
 * menu's % says what the host gives it, and the Type 'n Speak's low-battery line.
 *
 *   test_battery unit                    the gauge alone: a command and a write on its line, a reply read back
 *   test_battery bl FIRMWARE STATE       the English Braille Lite: 34-chord (the status menu), then % (dots 1-4-6)
 *   test_battery bns FIRMWARE STATE      the English Braille 'n Speak 2000: the same keys, the same gauge routines
 *   test_battery tns FIRMWARE            a Type 'n Speak: its low-battery line (tns_board.h tns_battery_low)
 *   test_battery bns640 FIRMWARE STATE   a Braille 'n Speak 640: its low-battery line (bl_board.h
 *                                        bl_battery_low)
 *
 * What the Braille Lite says is read from its braille display, in braille ASCII: "#ce@3p n *>g+" is 35 percent, not
 * charging; "#ajj@3p *>g+" 100 percent, charging.  The Braille 'n Speak has no display: its words are read from its
 * RAM, where both units write them before they speak them ("35% not charging").  The place is found at the first %
 * (the words absent before it) and every later % is read there, so an earlier answer left in RAM cannot pass.
 *
 * Checks, on both units: percentages at each count of digits (0, 1, 9, 10, 37, 99, 100), charging and not, say what
 * was set (every one from 0 to 100 did on the Braille Lite, run once while the gauge was written); a reading set once
 * says the same at every % for three minutes (the gauge's bits were clocked by reads of B0h, which the firmware also
 * makes where it does not use the gauge: they slid, and a unit at a steady reading said "charging" now and then and
 * 100 percent whatever it was given); a change between two % is said at the next.
 *
 * With the double-speed upgrade on, the firmware's break is 2.97 ms, under the data sheet's 3 ms: the % must still
 * answer.
 *
 * Must fail: BL_GAUGE_BREAK=msb, the reply sent most significant bit first (bl_gauge.h bqg_msb_break): the unit test
 * reads the byte reversed and the firmware says the wrong percentages.  BL_GAUGE_BREAK=tb, a break only after the
 * sheet's full 3 ms (bqg_tb_break): the double-speed break is not one, and the % never answers.
 *
 * The Type 'n Speak has no gauge, only a low-battery line (E0h bit 1), which emu_battery holds low at 15 percent or
 * less, not charging.  Its firmware's timer tick notes the line (D40Fh); from each start it may warn five times, a
 * count at DA35h set at the end of the start (a start held at a question, such as "initialize flash system?" when its
 * flash fails its check, sets none until it is answered), each time saying "battery low." (the English unit's message
 * 35EDh), about 26 s apart.  Read by running it, the English and the Spanish: a unit started from its factory state,
 * the line low, warns five times and no more; charging, or at 50 percent, it does not warn.  A warning is the
 * firmware's own count used, with sound as it is used or just after (the count's place read from the firmware:
 * warning_count).
 *
 * Must fail: TNS_BATTERY_BREAK=1, the line left high whatever the host says (tns_board.h tns_battery_break): no
 * warning.
 *
 * The Braille 'n Speak 640 has no gauge either: its line is bit 7 of the keyboard's byte (port 40h), which its key
 * routine reads with each key.  Set, the firmware notes it (D40Fh) and adds "battery low." to what the key says, then
 * gives one of its counted warnings (a count of five, at DA79h in the June 2003 build) within seconds; the next key
 * notes it again.  Read by running it, both English builds and the Polish: from the factory state, the line low, a key
 * (34-chord) brings one warning, also with the line low from the start; charging, or at 50 percent, none.  Must
 * fail: BL_BATTERY_LOW_BREAK=1, the line left clear (bl_board.h bl_battery_low_break): no warning.  It does not
 * repeat for ever: run with a key every 25 to 60 s, all three builds said it with each of the first six keys (the
 * count used by the first five) and then no more, each key from the seventh as long as with the line clear (720-760
 * ms against 680-740, the June 2003 English, whose D40Fh stays 1 from the sixth) -- read by running, not checked
 * here.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <process.h>
#else
#include <unistd.h>
#define _getpid getpid
#endif
#include "emu_unit.h"
#include "tns_setup.h"
#include "../../csrc/blazie/bl_gauge.h"
#include "../../csrc/blazie/tns_board.h"

#define RATE 11025
#define BLOCK (RATE / 50)
#define HZ 6144000.0

static int failures;
static short buf[BLOCK];
static int g_ram;                            /* 1: the answer read from RAM (the Braille 'n Speak), 0: the display */
static long g_said_at = -1;                  /* where in RAM the answer is written, found at the first % */
static const char BRAILLE_ASCII[] = " A1B'K2L@CIF/MSP\"E3H9O6R^DJG>NTQ,*5<-U8V.%[$+X!&;:4\\0Z7(_?W]#Y)=";

static void check(const char *name, int ok, const char *detail)
{
    printf("%-4s %-40s %s\n", ok ? "ok" : "FAIL", name, detail);
    failures += !ok;
}

/* ---- the gauge alone: the host's side as the firmware drives it (bl_gauge.h), the line read back ----------------- */
static unsigned long long T(double ms)
{
    return (unsigned long long)(ms * HZ / 1000.0);
}

/* a break, then 8 command bits (a 1 low 54 us, a 0 low 2.18 ms, one every 3.4 ms, as the firmware's) from t ms;
   returns where the last bit fell.  fast: as the firmware's with the double-speed upgrade on (a break of 2.97 ms,
   bits of 42 us and 2.11 ms, traced) */
static double send_at(bq_gauge *g, double t, int byte, int with_break, int fast)
{
    int i;
    if (with_break) {
        bqg_host(g, T(t), 1);
        bqg_host(g, T(t + (fast ? 2.97 : 3.07)), 0);
        t += 4.1;
    }
    for (i = 0; i < 8; i++, t += 3.4) {
        bqg_host(g, T(t), 1);
        bqg_host(g, T(t + ((byte >> i) & 1 ? (fast ? 0.042 : 0.054) : (fast ? 2.11 : 2.18))), 0);
    }
    return t - 3.4;
}

static double send(bq_gauge *g, double t, int byte, int with_break)
{
    return send_at(g, t, byte, with_break, 0);
}

/* the reply as the firmware reads it: wait for the line to fall, read it 0.81 ms later, then 1.3 ms before looking
   for the next fall (its loop at 71DBh, step 0.01 ms) */
static int receive(const bq_gauge *g, double t)
{
    int i, v = 0;
    for (i = 0; i < 8; i++) {
        double end = t + 20.0;
        while (t < end && bqg_line(g, T(t)))
            t += 0.01;
        if (t >= end)
            return -1;                       /* no reply: the firmware would wait for ever */
        t += 0.81;
        v |= bqg_line(g, T(t)) << i;
        t += 1.3;
    }
    return v;
}

static void unit_tests(void)
{
    static bq_gauge g;
    char d[128];
    double t;
    int v;
    bqg_init(&g, HZ);
    bqg_on(&g, 1);
    bqg_set(&g, BQG_NACH, 0x65);
    t = send(&g, 10.0, BQG_NACH, 1);                  /* the data sheet's Figure 3: CMDR 03h, NAC 65h */
    v = receive(&g, t + 2.18 + 0.98);
    snprintf(d, sizeof d, "read %02Xh (65h)", v);
    check("unit: a read (the sheet's Figure 3)", v == 0x65, d);
    t = send(&g, 200.0, 0x80 | BQG_LMD, 1);           /* W/R 1: the next eight bits are LMD */
    send(&g, t + 3.4, 0xC8, 0);
    t = send(&g, 400.0, BQG_LMD, 1);
    v = receive(&g, t + 2.18 + 0.98);
    snprintf(d, sizeof d, "LMD %02Xh after writing C8h", v);
    check("unit: a write, read back", v == 0xC8 && bqg_get(&g, BQG_LMD) == 0xC8, d);
    t = send(&g, 500.0, 0x13, 1);                     /* a command cut off by a break: the next one is read */
    t = send_at(&g, t + 3.4, BQG_NACH, 1, 1);
    v = receive(&g, t + 2.11 + 0.98);
    if (v < 0)
        snprintf(d, sizeof d, "no reply (65h): the firmware would wait for ever");
    else
        snprintf(d, sizeof d, "read %02Xh (65h)", v);
    check("unit: the double-speed upgrade's break", v == 0x65, d);
    bqg_on(&g, 0);
    t = send(&g, 600.0, BQG_NACH, 1);
    v = receive(&g, t + 2.18 + 0.98);
    check("unit: no gauge, no reply", v == -1, v == -1 ? "the line stays high" : "a reply came");
}

/* ---- the firmware's own % --------------------------------------------------------------------------------------- */
static void run(emu_unit *u, double seconds)
{
    int n = (int)(seconds * RATE), i;
    for (i = 0; i < n; i += BLOCK)
        emu_render(u, buf, BLOCK);
}

/* the display, in braille ASCII, trailing blanks dropped */
static void display(const emu_unit *u, char *out, int cap)
{
    unsigned char cells[EMU_CELLS];
    int n = emu_braille(u, cells, EMU_CELLS), i;
    for (i = 0; i < n && i < cap - 1; i++)
        out[i] = BRAILLE_ASCII[cells[i] & 0x3F];
    out[i] = 0;
    while (i > 0 && out[i - 1] == ' ')
        out[--i] = 0;
}

/* the words in RAM at the answer's place, up to the first byte that is not text, trailing blanks dropped */
static void said(const emu_unit *u, char *out, int cap)
{
    const unsigned char *m;
    int n = emu_memory(u, &m), i = 0;
    if (g_said_at >= 0)
        for (; g_said_at + i < n && i < cap - 1 && m[g_said_at + i] >= 32 && m[g_said_at + i] < 127; i++)
            out[i] = (char)m[g_said_at + i];
    out[i] = 0;
    while (i > 0 && out[i - 1] == ' ')
        out[--i] = 0;
}

/* where the words first appear in RAM, a digit not just before them ("0% ..." is not "10% ..."); -1: nowhere */
static long ram_find(const emu_unit *u, const char *text)
{
    const unsigned char *m;
    int n = emu_memory(u, &m), len = (int)strlen(text), i;
    for (i = 0; i + len <= n; i++)
        if (!memcmp(m + i, text, (size_t)len) && !(i > 0 && m[i - 1] >= '0' && m[i - 1] <= '9'))
            return i;
    return -1;
}

static void expected(int percent, int charging, char *out, int cap)
{
    char digits[8];
    int i;
    if (g_ram) {
        snprintf(out, cap, "%d%% %scharging", percent, charging ? "" : "not ");
        return;
    }
    snprintf(digits, sizeof digits, "%d", percent);
    for (i = 0; digits[i]; i++)
        digits[i] = "JABCDEFGHI"[digits[i] - '0'];
    snprintf(out, cap, "#%s@3P %s*>G+", digits, charging ? "" : "N ");
}

static int ask(emu_unit *u, int percent, int charging, char *got, int cap)
{
    char want[32];
    emu_key(u, 0x29);                        /* %: dots 1-4-6 */
    run(u, 4.0);
    expected(percent, charging, want, sizeof want);
    if (g_ram) {
        if (g_said_at < 0)
            g_said_at = ram_find(u, want);
        said(u, got, cap);
    } else
        display(u, got, cap);
    return !strcmp(got, want);
}

static void firmware_tests(const char *firmware, const char *state)
{
    static const int PERCENT[] = {0, 1, 9, 10, 37, 99, 100};
    char err[256], got[64], want[32], d[160], first_bad[160] = "";
    int p, c, bad = 0, i, ok, n = (int)(sizeof PERCENT / sizeof PERCENT[0]);
    emu_unit *u = emu_create(EMU_BRAILLE_LITE, firmware, state, RATE, 0, err, sizeof err);
    if (!u) {
        check("the unit starts", 0, err);
        return;
    }
    emu_set_flash_timed(u, 0);
    run(u, 8.0);
    emu_key(u, 0x4C);                        /* 34-chord: the status menu */
    run(u, 3.0);
    if (g_ram) {
        expected(100, 0, want, sizeof want);
        check("its words not in RAM before the first %", ram_find(u, want) < 0, want);
    }
    if (!ask(u, 100, 0, got, sizeof got)) {
        snprintf(d, sizeof d, "said \"%s\"", got);
        check("a new unit: 100 percent, not charging", 0, d);
    } else
        check("a new unit: 100 percent, not charging", 1, got);
    for (c = 0; c < 2; c++)
        for (i = 0; i < n; i++) {
            p = PERCENT[i];
            emu_battery(u, p, c);
            if (!ask(u, p, c, got, sizeof got) && !bad++)
                snprintf(first_bad, sizeof first_bad, "%d%%%s said \"%s\"", p, c ? " charging" : "", got);
        }
    if (bad)
        snprintf(d, sizeof d, "%d of %d wrong; first: %s", bad, 2 * n, first_bad);
    else
        snprintf(d, sizeof d, "all %d said as set", 2 * n);
    check("percentages, charging or not", !bad, d);
    emu_battery(u, 37, 1);
    for (i = 0, bad = 0; i < 6; i++) {       /* a reading held: the same at every % for three minutes */
        run(u, 26.0);
        if (!ask(u, 37, 1, got, sizeof got) && !bad++)
            snprintf(first_bad, sizeof first_bad, "at %d s said \"%s\"", 30 * (i + 1), got);
    }
    snprintf(d, sizeof d, bad ? "%d of 6 wrong; first: %s" : "37%% charging, six times", bad, first_bad);
    check("a steady reading stays steady", !bad, d);
    emu_battery(u, 140, 0);                  /* more than full: full */
    check("more than 100 says 100", ask(u, 100, 0, got, sizeof got), got);
    emu_set_double_speed(u, 1);              /* the upgrade, switched on as the firmware does: +, y, out, in again */
    emu_key(u, 0x2C);                        /* + (dots 3-4-6) */
    run(u, 3.0);
    emu_key(u, 0x3D);                        /* y */
    run(u, 3.0);
    emu_key(u, 0x51);                        /* e-chord: out of the menu */
    run(u, 3.0);
    emu_key(u, 0x4C);
    run(u, 3.0);
    emu_battery(u, 64, 1);
    ok = ask(u, 64, 1, got, sizeof got);
    snprintf(d, sizeof d, "%s (double speed %s)", got, emu_double_speed_now(u) ? "on" : "NOT on");
    check("with the double-speed upgrade on", emu_double_speed_now(u) && ok, d);
    emu_destroy(u);
}

/* ---- the Type 'n Speak's low-battery line ----------------------------------------------------------------------- */
static long g_warnings;                      /* where the firmware keeps its count of warnings left (warning_count) */

/* That count's physical address, read from the firmware itself: where it says "battery low." it loads the count,
   returns at 0, and stores it less one before the message (LD A,(nn); OR A; RET Z; DEC A; LD (nn),A; LD DE,msg; CALL)
   -- DA35h in both Type 'n Speaks, DA79h and DA2Fh in the 640's June 2003 and September 2000 builds, DA2Fh in the
   Polish 640.  The sequence occurs once in each image (every Blazie firmware here was searched), so it is taken
   whatever the message, which is in the unit's own language.  The count is in common area 1, at CBR 34h.  -1: not
   found, or found more than once */
static long warning_count(const char *firmware)
{
    unsigned char *d;
    long n, i, found = -1;
    int hits = 0;
    FILE *f = fopen(firmware, "rb");
    if (!f)
        return -1;
    d = (unsigned char *)malloc(1 << 20);
    n = d ? (long)fread(d, 1, 1 << 20, f) : 0;
    fclose(f);
    for (i = 0; i + 13 <= n; i++)
        if (d[i] == 0x3A && d[i + 3] == 0xB7 && d[i + 4] == 0xC8 && d[i + 5] == 0x3D && d[i + 6] == 0x32 &&
            d[i + 7] == d[i + 1] && d[i + 8] == d[i + 2] && d[i + 9] == 0x11 && d[i + 12] == 0xCD) {
            found = 0x34000L + (d[i + 1] | d[i + 2] << 8);
            hits++;
        }
    free(d);
    return hits == 1 ? found : -1;
}

/* the warnings given over that many seconds: the count used (at g_warnings), with sound in the same 2 s or the next
   (the count goes down as the words start, which can be at the end of one) */
static int warnings(emu_unit *u, double seconds, int *left)
{
    const unsigned char *m;
    int given = 0, waiting = 0, i, k, before, loud;
    for (i = 0; i < (int)(seconds / 2.0); i++) {
        emu_memory(u, &m);
        before = m[g_warnings];
        for (k = 0, loud = 0; k < 2 * 50; k++) {
            int j;
            emu_render(u, buf, BLOCK);
            for (j = 0; j < BLOCK && !loud; j++)
                loud = buf[j] > 300 || buf[j] < -300;
        }
        emu_memory(u, &m);
        if (waiting && loud)
            given++, waiting = 0;
        if (m[g_warnings] < before) {
            if (loud)
                given++;
            else
                waiting = 1;
        } else
            waiting = 0;
    }
    emu_memory(u, &m);
    *left = m[g_warnings];
    return given;
}

static void tns_case(const char *firmware, const char *state, const char *name, int percent, int charging,
                     double seconds, int want)
{
    char err[256], d[160];
    int given, left;
    emu_unit *u = emu_create(EMU_TYPE_N_SPEAK, firmware, state, RATE, 0, err, sizeof err);
    if (!u) {
        check(name, 0, err);
        return;
    }
    emu_set_flash_timed(u, 0);
    emu_battery(u, percent, charging);
    given = warnings(u, seconds, &left);
    snprintf(d, sizeof d, "%d warning%s in %.0f s, %d left", given, given == 1 ? "" : "s", seconds, left);
    check(name, given == want, d);
    emu_destroy(u);
}

static void tns_tests(const char *firmware)
{
    char err[256], state[64];
    if ((g_warnings = warning_count(firmware)) < 0) {
        check("its warning found in the firmware", 0, firmware);
        return;
    }
    snprintf(state, sizeof state, "test_battery.%d.state", (int)_getpid());
    if (!tns_factory_setup(firmware, state, err, sizeof err)) {
        check("the factory start", 0, err);
        return;
    }
    tns_case(firmware, state, "10 percent: five warnings, no more", 10, 0, 170.0, 5);
    tns_case(firmware, state, "10 percent, charging: none", 10, 1, 40.0, 0);
    tns_case(firmware, state, "50 percent: none", 50, 0, 40.0, 0);
    remove(state);
}

/* early: the line set before the unit runs at all, as the BT Speak's worker passes the device's battery at its first
   resume -- the start-up's own reads of 40h (held keys, the key-release wait) must take no key from bit 7 */
static void bns640_case(const char *firmware, const char *state, const char *name, int percent, int charging,
                        int early, int want)
{
    char err[256], d[160];
    int given, left;
    emu_unit *u = emu_create(EMU_BRAILLE_LITE, firmware, state, RATE, 0, err, sizeof err);
    if (!u) {
        check(name, 0, err);
        return;
    }
    emu_set_flash_timed(u, 0);
    if (early)
        emu_battery(u, percent, charging);
    run(u, 8.0);
    emu_battery(u, percent, charging);
    run(u, 10.0);                            /* the line alone: nothing until a key */
    emu_key(u, 0x4C);                        /* 34-chord */
    given = warnings(u, 30.0, &left);
    snprintf(d, sizeof d, "%d warning%s in 30 s after a key, %d left", given, given == 1 ? "" : "s", left);
    check(name, given == want, d);
    emu_destroy(u);
}

static void bns640_tests(const char *firmware, const char *state)
{
    if ((g_warnings = warning_count(firmware)) < 0) {
        check("its warning found in the firmware", 0, firmware);
        return;
    }
    bns640_case(firmware, state, "10 percent: a key, then a warning", 10, 0, 0, 1);
    bns640_case(firmware, state, "10 percent from the start: the same", 10, 0, 1, 1);
    bns640_case(firmware, state, "10 percent, charging: none", 10, 1, 0, 0);
    bns640_case(firmware, state, "50 percent: none", 50, 0, 0, 0);
}

int main(int argc, char **argv)
{
    const char *brk = getenv("BL_GAUGE_BREAK");
    bqg_msb_break = brk && !strcmp(brk, "msb");
    bqg_tb_break = brk && !strcmp(brk, "tb");
    tns_battery_break = getenv("TNS_BATTERY_BREAK") != NULL;
    bl_battery_low_break = getenv("BL_BATTERY_LOW_BREAK") != NULL;
    if (argc >= 2 && !strcmp(argv[1], "unit"))
        unit_tests();
    else if (argc >= 3 && !strcmp(argv[1], "tns"))
        tns_tests(argv[2]);
    else if (argc >= 4 && !strcmp(argv[1], "bns640"))
        bns640_tests(argv[2], argv[3]);
    else if (argc >= 4 && (!strcmp(argv[1], "bl") || !strcmp(argv[1], "bns"))) {
        g_ram = !strcmp(argv[1], "bns");
        firmware_tests(argv[2], argv[3]);
    } else {
        printf("usage: test_battery unit | bl FIRMWARE STATE | bns FIRMWARE STATE | tns FIRMWARE |\n"
               "       bns640 FIRMWARE STATE\n");
        return 2;
    }
    printf("%s\n", failures ? "FAILED" : "all passed");
    return failures ? 1 : 0;
}
