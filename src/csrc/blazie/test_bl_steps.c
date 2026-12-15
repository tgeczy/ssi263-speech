/* test_bl_steps.c -- the MAME Z180 core's quick paths against MAME's own routines, on a unit's firmware, one CPU step
 * at a time; and z180_run's SLEEP slots in one piece against every slot stepped, a call at a time.
 *
 * The step driver (../cpu/z180_mame.cpp) clocks the on-chip timers an FRC tick at a time (drv_clock) and skips
 * MAME's interrupt check when nothing could be taken or latched (drv_quiet).  Both stand for MAME's own code, which
 * stays in the core as the reference: ../cpu/cpu.h's z180_set_reference(1) runs it instead.  Here two units are made
 * from the same firmware and state, one each way, and given the same drive.  Each is run a single step at a time
 * (bl_run(u, 1): a budget of one T-state is one whole step, CONTRACT.md 2), and after every step the two must show
 * the same probe (the cycle count, PC, SP, the interrupt state, HALT and SLEEP, the chip's registers, A/R, the serial
 * state, the ports, the ASCI's registers), the same CCR and clock, the same CPU step count, the same events (chip
 * writes and serial bytes, in order) and the same moments: the board's own hash of every event, A/R edge and key
 * latched with the board time and the CPU step it came at (bl_edge_hash; after Astra's review -- an edge delayed
 * inside a call and made up for by its end would otherwise show nowhere); every 4,096 steps, and at the end, the
 * same RAM.
 *
 *   test_bl_steps FIRMWARE STATE speech [2|3]
 *       The voice's own way in (bl_voice.c's blv_create): the six boot chords that put the unit into speech-box
 *       mode, at the instruction counts the voice gives them; live mode; ^X, a line and its ^F, the volume; then
 *       lines with their ^F marks, a ^X in mid-speech and a line after it.  A/R is a stand-in for the chip:
 *       withdrawn at every phoneme load and given back 16 ms of unit time later.  It has to end with the lines
 *       spoken (phoneme loads after the boot), every byte taken by the unit, its ^F echoes back, and the ASCI's
 *       receive interrupt enabled while it took them.
 *   test_bl_steps FIRMWARE STATE double
 *       The firmware's own double-speed switch (test_double_speed.py's keys: the status menu, +, y, e-chord) on a
 *       unit that allows it, then letters and a read line at the doubled clock.  It has to end with CCR 80h and the
 *       board at double speed.
 *
 *       Its greeting (double speed allowed, the clock still the base one) and its last part (the letters and the
 *       read line at the doubled clock) are run as the hosts run a unit, many steps to a call (below): a unit that
 *       may run at double speed gives no consent, and no slot may be taken in one piece.
 *   test_bl_steps FIRMWARE STATE sliced
 *       z180_run's SLEEP slots in one piece (CONTRACT.md 2, the board's consent bl_board.c's idle) against every
 *       slot stepped.  The speech drive again, run as the hosts run a unit: the boot by bl_boot (10,000 T-states to
 *       a call, the scheduled keys and the board's own A/R stand-in inside, compared every 20,000 instructions),
 *       then calls of 3,072 T-states (the
 *       hosts' 0.5 ms), of 32 (run_ahead.c's slice), of 1 to 4 and 31 to 33, and of random sizes.  The reference
 *       unit steps every slot; after every call the two must show the same as above.  It has to end as speech
 *       does, with no slot taken in one piece on the reference unit and a third of the cycles so taken on the
 *       other.
 *
 * With a number the quick unit runs that control of z180_set_reference instead: the must-fail controls, which have
 * to end "steps DIFFER at step N" ("runs DIFFER at run N" for sliced), or FAILED where they say so.  For speech and
 * double, 2 or 3 (the timers' tick a T-state late; the interrupt lines' requests not looked at); for double also 7
 * (the board's consent ignored).  For sliced, 4 to 7 (one slot too many for the budget; the ASCI caught up to the end
 * of the last slot; the timers' bound ignored; the board's consent ignored) and 8 (every slot stepped: nothing
 * differs, and it has to end FAILED for taking no slot in one piece).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bl_board.h"

#define RAM_EVERY 4096L
#define HZ 6144000ULL                                    /* the unit's base clock: board time is in its T-states */
#define AR_BACK (HZ * 16 / 1000)                         /* the stand-in chip asks again 16 ms after a load */

static bl_unit *ref, *quick;
static long steps, many, asleep, halted, doubled, writes, serial, loads_live, rie_seen;
static int live, ar_low, seen;
static unsigned long long ar_at;
static int sliced;                                       /* calls of many steps, the hosts' sizes, not single steps */
static unsigned long long draw = 0x51ED5EEDULL;

/* the T-states of the next call: 1, a single step (CONTRACT.md 2), or one of the hosts' sizes */
static unsigned long long budget(void)
{
    static const unsigned edge[7] = {1, 2, 3, 4, 31, 32, 33};
    unsigned long long r;
    if (!sliced)
        return 1;
    draw = draw * 6364136223846793005ULL + 1442695040888963407ULL;
    r = draw >> 33;
    switch (r % 8) {
    case 0: return edge[(r >> 3) % 7];
    case 1: case 2: return 32;                           /* run_ahead.c's RA_SLICE */
    case 3: case 4: case 5: return 3072;                 /* 0.5 ms: the hosts' block */
    default: return 1 + (r >> 3) % 10000;
    }
}

static void fail_at(const char *what, const bl_probe *pa, const bl_probe *pb, int na, int nb, int ram)
{
    printf("%ss DIFFER at %s %ld (%s): MAME's routines at cycle %llu, step %llu, PC %04X, SP %04X, IFF1 %d, %s, CCR "
           "%02X, %d events; the quick paths at cycle %llu, step %llu, PC %04X, SP %04X, IFF1 %d, %s, CCR %02X, %d "
           "events%s%s\n", sliced ? "run" : "step", sliced ? "run" : "step", steps,
           what, bl_cycles(ref), bl_cpu_steps(ref), pa->pc, pa->sp, pa->iff1,
           pa->sleeping ? "asleep" : pa->halted ? "halted" : "running", bl_ccr(ref) & 0xFF, na, bl_cycles(quick),
           bl_cpu_steps(quick), pb->pc, pb->sp, pb->iff1,
           pb->sleeping ? "asleep" : pb->halted ? "halted" : "running", bl_ccr(quick) & 0xFF, nb,
           ram ? "" : "; RAM differs", bl_edge_hash(ref) == bl_edge_hash(quick) ? "" : "; the moments differ");
    printf("FAILED\n");
    exit(1);
}

/* the two units compared; then the stand-in chip's A/R for both, from the reference unit's events */
static void compare(const char *what, int last)
{
    bl_probe pa, pb;
    const bl_event *ea, *eb;
    const unsigned char *ma, *mb;
    int na, nb, ram = 1, i, check = (steps + 1) % (sliced ? RAM_EVERY / 256 : RAM_EVERY) == 0 || last;
    bl_probe_get(ref, &pa);
    bl_probe_get(quick, &pb);
    na = bl_events(ref, &ea);
    nb = bl_events(quick, &eb);
    if (check) {
        int sa = bl_memory(ref, 0, &ma), sb = bl_memory(quick, 0, &mb);
        ram = sa == sb && !memcmp(ma, mb, (size_t)sa);
    }
    if (memcmp(&pa, &pb, sizeof pa) || na != nb || (na && memcmp(ea, eb, (size_t)na * sizeof(bl_event))) || !ram
            || bl_cycles(ref) != bl_cycles(quick) || bl_ccr(ref) != bl_ccr(quick)
            || bl_double_speed_now(ref) != bl_double_speed_now(quick) || bl_cpu_steps(ref) != bl_cpu_steps(quick)
            || bl_edge_hash(ref) != bl_edge_hash(quick))
        fail_at(what, &pa, &pb, na, nb, ram);
    asleep += pa.sleeping != 0;
    halted += pa.halted != 0 && !pa.sleeping;
    doubled += bl_double_speed_now(ref) != 0;
    rie_seen += live && (pa.asci_stat & 0x08) != 0;
    for (i = seen; i < na; i++) {
        int load = ea[i].type == 'W' && ea[i].a == 0;    /* the duration/phoneme register: a phoneme loaded */
        writes += ea[i].type == 'W';
        serial += ea[i].type == 'T';
        loads_live += live && load;
        if (live && load) {
            bl_set_ar(ref, 0);
            bl_set_ar(quick, 0);
            ar_low = 1;
            ar_at = pa.cycles + AR_BACK;
        }
    }
    seen = na;
    if (live && ar_low && pa.cycles >= ar_at) {
        bl_set_ar(ref, 1);
        bl_set_ar(quick, 1);
        ar_low = 0;
    }
    if (check) {                                         /* compared: let go */
        bl_clear_events(ref);
        bl_clear_events(quick);
        seen = 0;
    }
    steps++;
}

/* one call of each unit (a single step, or sliced: the next of the hosts' sizes), compared */
static void step(const char *what, int last)
{
    unsigned long long t = budget();
    bl_run(ref, t);
    bl_run(quick, t);
    many += sliced;
    compare(what, last);
}

/* the boot, to that instruction count: step by step, or sliced: by bl_boot as the voice does it, compared (the RAM
   too) every 20,000 instructions */
static void run_boot(const char *what, long n)
{
    long to;
    if (!sliced) {
        while (n-- > 0)
            step(what, 0);
        return;
    }
    for (to = 20000; to <= n; to += 20000) {
        many++;
        bl_boot(ref, (unsigned long long)to);
        bl_boot(quick, (unsigned long long)to);
        compare(what, 1);
    }
}

static void run_ms(const char *what, unsigned ms)        /* that much board time */
{
    bl_probe p;
    unsigned long long until;
    bl_probe_get(ref, &p);
    until = p.cycles + HZ * ms / 1000;
    do {
        step(what, 0);
        bl_probe_get(ref, &p);
    } while (p.cycles < until);
}

static void both_queue(const char *bytes, int n)
{
    bl_queue(ref, (const unsigned char *)bytes, n);
    bl_queue(quick, (const unsigned char *)bytes, n);
}

static void both_key(int chord)
{
    bl_key(ref, chord);
    bl_key(quick, chord);
}

static bl_unit *make(const char *fw, const char *st, int mode, const unsigned long long *at, const unsigned char *keys,
                     int n)
{
    char err[256];
    bl_unit *u = bl_create(fw, st, 5.0, at, keys, n, err, sizeof err);
    if (!u) { fprintf(stderr, "%s\n", err); exit(2); }
    bl_cpu_reference(u, mode);
    return u;
}

#define SAY(s) both_queue(s, (int)sizeof(s) - 1)

static int speech(const char *fw, const char *st, int mode)
{
    /* bl_voice.c: the speech menu (345-chord, z, n, 123456-chord, L, e), from 3,000,000 instructions, 1,500,000 apart */
    static const unsigned char keys[6] = {0x5C, 0x35, 0x1D, 0x7F, 0x07, 0x51};
    unsigned long long at[6];
    bl_probe p;
    long boot = 3000000L + 6 * 1500000L, echoes_due = 0;
    int i;
    for (i = 0; i < 6; i++)
        at[i] = 3000000ULL + (unsigned long long)i * 1500000ULL;
    ref = make(fw, st, 1, at, keys, 6);
    quick = make(fw, st, mode, at, keys, 6);
    run_boot("the boot", boot);
    bl_live(ref);
    bl_live(quick);
    bl_set_ar(ref, 1);
    bl_set_ar(quick, 1);
    live = 1;
    SAY("\x18");
    SAY("\r\x06"); echoes_due++;
    run_ms("the voice's first line", 300);
    SAY("\x05" "9V");
    run_ms("the volume", 50);
    SAY("Hello, how are you?\r\x06"); echoes_due++;
    run_ms("a line", 1500);
    SAY("The quick brown fox jumps over the lazy dog. 1 2 3.\r\x06"); echoes_due++;
    run_ms("a long line", 1200);
    bl_urgent(ref, 0x18);                                /* ^X in mid-speech: the unit's own cancel */
    bl_urgent(quick, 0x18);
    run_ms("the cancel", 300);
    SAY("a\r\x06"); echoes_due++;
    run_ms("a letter", 600);
    SAY("One more line, after the cancel.\r\x06"); echoes_due++;
    run_ms("the last line", 2500);
    step("the end", 1);
    bl_probe_get(ref, &p);
    printf("%ld %s (%ld asleep, %ld halted), %ld SSI writes (%ld phoneme loads after the boot), %ld serial bytes "
           "back for %ld ^F sent, %d bytes left unread, the ASCI's receive interrupt enabled in %ld %s, %llu "
           "cycles", steps, sliced ? "calls" : "steps", asleep, halted, writes, loads_live, serial, echoes_due,
           p.queued, rie_seen, sliced ? "calls" : "steps", bl_cycles(ref));
    if (sliced)
        printf(", %llu SLEEP slots taken in one piece (%llu on the reference unit): as with every slot stepped, "
               "after every call\n", bl_cpu_bulk_slots(quick), bl_cpu_bulk_slots(ref));
    else
        printf(": the quick paths as MAME's routines at every step\n");
    /* the drive has to be what it says: asleep most of the time, the lines spoken and echoed, the input taken */
    if (asleep < steps / 4 || loads_live < 60 || serial < echoes_due - 2 || p.queued != 0 || !rie_seen) {
        printf("the drive did not get there\nFAILED\n");
        return 1;
    }
    /* and sliced, what it is for: the SLEEP slots taken in one piece (3 T-states each; measured, 41% of this
       drive's cycles, 98.5% of its SLEEP slots -- the boot's long waits are HALTs, which are stepped) */
    if (sliced && (bl_cpu_bulk_slots(ref) != 0 || bl_cpu_bulk_slots(quick) * 9 < bl_cycles(ref))) {
        printf("the SLEEP slots were not taken in one piece (want none on the reference unit, a third of the cycles "
               "on the other)\nFAILED\n");
        return 1;
    }
    return 0;
}

static int double_speed(const char *fw, const char *st, int mode)
{
    static const int letters[5] = {0x13, 0x11, 0x07, 0x07, 0x15};   /* h e l l o */
    int i;
    ref = make(fw, st, 1, NULL, NULL, 0);
    quick = make(fw, st, mode, NULL, NULL, 0);
    bl_set_double_speed(ref, 1);
    bl_set_double_speed(quick, 1);
    sliced = 1;                                          /* as the hosts run a unit: allowed, the clock still base */
    run_ms("the greeting", 4000);
    sliced = 0;                                          /* the switch itself, step by step */
    both_key(0x4C); run_ms("the status menu", 2500);     /* dots 3-4 chord */
    both_key(0x2C); run_ms("+", 2000);                   /* dots 3-4-6 */
    both_key(0x3D); run_ms("y", 1500);
    both_key(0x51); run_ms("e-chord", 1000);
    sliced = 1;                                          /* and at the doubled clock, as the hosts run a unit */
    for (i = 0; i < 5; i++) { both_key(letters[i]); run_ms("a letter at double speed", 400); }
    both_key(0x49); run_ms("a read line at double speed", 1500);   /* dots 1-4 chord */
    step("the end", 1);
    printf("%ld steps and %ld calls of many (%ld asleep, %ld at double speed), %ld SSI writes, CCR %02X, the board "
           "at double speed %d, %llu cycles, %llu SLEEP slots taken in one piece: the quick paths as MAME's routines "
           "at every one\n", steps - many, many, asleep, doubled, writes, bl_ccr(ref) & 0xFF,
           bl_double_speed_now(ref), bl_cycles(ref), bl_cpu_bulk_slots(quick));
    if ((bl_ccr(ref) & 0xFF) != 0x80 || !bl_double_speed_now(ref) || doubled < 100000 || writes < 200) {
        printf("the drive did not get there (want CCR 80, double speed 1)\nFAILED\n");
        return 1;
    }
    if (bl_cpu_bulk_slots(quick) != 0) {
        printf("SLEEP slots were taken in one piece on a unit that may run at double speed\nFAILED\n");
        return 1;
    }
    return 0;
}

int main(int argc, char **argv)
{
    int mode = argc > 4 ? atoi(argv[4]) : 0, bad;
    if (argc < 4 || (strcmp(argv[3], "speech") && strcmp(argv[3], "double") && strcmp(argv[3], "sliced"))) {
        fprintf(stderr, "usage: test_bl_steps FIRMWARE STATE speech|double|sliced [CONTROL]\n");
        return 2;
    }
    sliced = !strcmp(argv[3], "sliced");
    bad = strcmp(argv[3], "double") ? speech(argv[1], argv[2], mode) : double_speed(argv[1], argv[2], mode);
    bl_destroy(ref);
    bl_destroy(quick);
    if (!bad)
        printf("ok\n");
    return bad;
}
