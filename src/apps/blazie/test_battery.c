/* test_battery.c -- the Braille Lite's battery gauge (../../csrc/blazie/bl_gauge.h): the status menu's % says what the
 * host gives it (emu_battery), as the BT Speak's worker passes on the device's own battery.
 *
 *   test_battery unit                    the gauge alone: a command and a write on its line, a reply read back
 *   test_battery bl FIRMWARE STATE       the English Braille Lite: 34-chord (the status menu), then % (dots 1-4-6)
 *
 * What the firmware says is read from its braille display, in braille ASCII: "#ce@3p n *>g+" is 35 percent, not
 * charging; "#ajj@3p *>g+" 100 percent, charging.  Checks: percentages at each count of digits (0, 1, 9, 10, 37, 99,
 * 100), charging and not, say what was set (every one from 0 to 100 did, run once while the gauge was written); a
 * reading set once says the same at every % for three minutes (the gauge's bits were clocked by
 * reads of B0h, which the firmware also makes where it does not use the gauge: they slid, and a unit at a steady
 * reading said "charging" now and then and 100 percent whatever it was given); a change between two % is said at the
 * next.
 *
 * With the double-speed upgrade on, the firmware's break is 2.97 ms, under the data sheet's 3 ms: the % must still
 * answer.
 *
 * Must fail: BL_GAUGE_BREAK=msb, the reply sent most significant bit first (bl_gauge.h bqg_msb_break): the unit test
 * reads the byte reversed and the firmware says the wrong percentages.  BL_GAUGE_BREAK=tb, a break only after the
 * sheet's full 3 ms (bqg_tb_break): the double-speed break is not one, and the % never answers.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "emu_unit.h"
#include "../../csrc/blazie/bl_gauge.h"

#define RATE 11025
#define BLOCK (RATE / 50)
#define HZ 6144000.0

static int failures;
static short buf[BLOCK];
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

static void expected(int percent, int charging, char *out, int cap)
{
    char digits[8];
    int i;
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
    display(u, got, cap);
    expected(percent, charging, want, sizeof want);
    return !strcmp(got, want);
}

static void firmware_tests(const char *firmware, const char *state)
{
    static const int PERCENT[] = {0, 1, 9, 10, 37, 99, 100};
    char err[256], got[64], d[160], first_bad[160] = "";
    int p, c, bad = 0, i, n = (int)(sizeof PERCENT / sizeof PERCENT[0]);
    emu_unit *u = emu_create(EMU_BRAILLE_LITE, firmware, state, RATE, 0, err, sizeof err);
    if (!u) {
        check("the unit starts", 0, err);
        return;
    }
    emu_set_flash_timed(u, 0);
    run(u, 8.0);
    emu_key(u, 0x4C);                        /* 34-chord: the status menu */
    run(u, 3.0);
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
    ask(u, 100, 0, got, sizeof got);
    check("more than 100 says 100", !strcmp(got, "#AJJ@3P N *>G+"), got);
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
    ask(u, 64, 1, got, sizeof got);
    snprintf(d, sizeof d, "%s (double speed %s)", got, emu_double_speed_now(u) ? "on" : "NOT on");
    check("with the double-speed upgrade on", emu_double_speed_now(u) && !strcmp(got, "#FD@3P *>G+"), d);
    emu_destroy(u);
}

int main(int argc, char **argv)
{
    const char *brk = getenv("BL_GAUGE_BREAK");
    bqg_msb_break = brk && !strcmp(brk, "msb");
    bqg_tb_break = brk && !strcmp(brk, "tb");
    if (argc >= 2 && !strcmp(argv[1], "unit"))
        unit_tests();
    else if (argc >= 4 && !strcmp(argv[1], "bl"))
        firmware_tests(argv[2], argv[3]);
    else {
        printf("usage: test_battery unit | bl FIRMWARE STATE\n");
        return 2;
    }
    printf("%s\n", failures ? "FAILED" : "all passed");
    return failures ? 1 : 0;
}
