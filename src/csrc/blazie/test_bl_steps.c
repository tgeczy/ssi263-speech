/* test_bl_steps.c -- the MAME Z180 core's quick paths against MAME's own routines, on a unit's firmware, one CPU step
 * at a time.
 *
 * The step driver (../cpu/z180_mame.cpp) clocks the on-chip timers an FRC tick at a time (drv_clock) and skips
 * MAME's interrupt check when nothing could be taken or latched (drv_quiet).  Both stand for MAME's own code, which
 * stays in the core as the reference: ../cpu/cpu.h's z180_set_reference(1) runs it instead.  Here two units are made
 * from the same firmware and state, one each way, and given the same drive.  Each is run a single step at a time
 * (bl_run(u, 1): a budget of one T-state is one whole step, CONTRACT.md 2), and after every step the two must show
 * the same probe (the cycle count, PC, SP, the interrupt state, HALT and SLEEP, the chip's registers, A/R, the serial
 * state, the ports, the ASCI's registers), the same CCR and clock, and the same events (chip writes and serial bytes,
 * in order); every 4,096 steps, and at the end, the same RAM.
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
 * With 2 or 3 the quick unit runs that control of z180_set_reference instead (the timers' tick a T-state late; the
 * interrupt lines' requests not looked at): the must-fail controls, which have to end "steps DIFFER at step N".
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bl_board.h"

#define RAM_EVERY 4096L
#define HZ 6144000ULL                                    /* the unit's base clock: board time is in its T-states */
#define AR_BACK (HZ * 16 / 1000)                         /* the stand-in chip asks again 16 ms after a load */

static bl_unit *ref, *quick;
static long steps, asleep, halted, doubled, writes, serial, loads_live, rie_seen;
static int live, ar_low, seen;
static unsigned long long ar_at;

static void fail_at(const char *what, const bl_probe *pa, const bl_probe *pb, int na, int nb, int ram)
{
    printf("steps DIFFER at step %ld (%s): MAME's routines at cycle %llu, PC %04X, SP %04X, IFF1 %d, %s, CCR %02X, "
           "%d events; the quick paths at cycle %llu, PC %04X, SP %04X, IFF1 %d, %s, CCR %02X, %d events%s\n", steps,
           what, bl_cycles(ref), pa->pc, pa->sp, pa->iff1, pa->sleeping ? "asleep" : pa->halted ? "halted" : "running",
           bl_ccr(ref) & 0xFF, na, bl_cycles(quick), pb->pc, pb->sp, pb->iff1,
           pb->sleeping ? "asleep" : pb->halted ? "halted" : "running", bl_ccr(quick) & 0xFF, nb,
           ram ? "" : "; RAM differs");
    printf("FAILED\n");
    exit(1);
}

/* one step of each unit, compared; then the stand-in chip's A/R for both, from the reference unit's events */
static void step(const char *what, int last)
{
    bl_probe pa, pb;
    const bl_event *ea, *eb;
    const unsigned char *ma, *mb;
    int na, nb, ram = 1, i, check = (steps + 1) % RAM_EVERY == 0 || last;
    bl_run(ref, 1);
    bl_run(quick, 1);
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
            || bl_double_speed_now(ref) != bl_double_speed_now(quick))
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

static void run_steps(const char *what, long n)
{
    while (n-- > 0)
        step(what, 0);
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
    run_steps("the boot", boot);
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
    printf("%ld steps (%ld asleep, %ld halted), %ld SSI writes (%ld phoneme loads after the boot), %ld serial bytes "
           "back for %ld ^F sent, %d bytes left unread, the ASCI's receive interrupt enabled in %ld steps, %llu "
           "cycles: the quick paths as MAME's routines at every step\n", steps, asleep, halted, writes, loads_live,
           serial, echoes_due, p.queued, rie_seen, bl_cycles(ref));
    /* the drive has to be what it says: asleep most of the time, the lines spoken and echoed, the input taken */
    if (asleep < steps / 4 || loads_live < 60 || serial < echoes_due - 2 || p.queued != 0 || !rie_seen) {
        printf("the drive did not get there\nFAILED\n");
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
    run_ms("the greeting", 4000);
    both_key(0x4C); run_ms("the status menu", 2500);     /* dots 3-4 chord */
    both_key(0x2C); run_ms("+", 2000);                   /* dots 3-4-6 */
    both_key(0x3D); run_ms("y", 1500);
    both_key(0x51); run_ms("e-chord", 1000);
    for (i = 0; i < 5; i++) { both_key(letters[i]); run_ms("a letter at double speed", 400); }
    both_key(0x49); run_ms("a read line at double speed", 1500);   /* dots 1-4 chord */
    step("the end", 1);
    printf("%ld steps (%ld asleep, %ld at double speed), %ld SSI writes, CCR %02X, the board at double speed %d, "
           "%llu cycles: the quick paths as MAME's routines at every step\n", steps, asleep, doubled, writes,
           bl_ccr(ref) & 0xFF, bl_double_speed_now(ref), bl_cycles(ref));
    if ((bl_ccr(ref) & 0xFF) != 0x80 || !bl_double_speed_now(ref) || doubled < 100000 || writes < 200) {
        printf("the drive did not get there (want CCR 80, double speed 1)\nFAILED\n");
        return 1;
    }
    return 0;
}

int main(int argc, char **argv)
{
    int mode = argc > 4 ? atoi(argv[4]) : 0, bad;
    if (argc < 4 || (strcmp(argv[3], "speech") && strcmp(argv[3], "double"))) {
        fprintf(stderr, "usage: test_bl_steps FIRMWARE STATE speech|double [2|3]\n");
        return 2;
    }
    bad = strcmp(argv[3], "speech") ? double_speed(argv[1], argv[2], mode) : speech(argv[1], argv[2], mode);
    bl_destroy(ref);
    bl_destroy(quick);
    if (!bad)
        printf("ok\n");
    return bad;
}
