/* bl_gauge.c -- the Braille Lite's bq2010 battery gauge (see bl_gauge.h). */
#include <string.h>
#include "bl_gauge.h"

#define BQG_BREAK_S 2.25e-3                  /* a low longer than any bit (tSSU: a 0 is let go by 2.25 ms) is a break.
                                                The sheet's tB, 3 ms, is what a break must last to be sure of; the
                                                firmware's lasts 3.07 ms, and 2.97 ms with the double-speed upgrade on
                                                (its delays are timed, not counted, but not exactly): read as tB, the
                                                % waited for ever with the upgrade on (test_battery).  The firmware's
                                                0 is 2.18 ms, so 70 us under this: nothing stretches it, since every
                                                image with the gauge sends the break, the command and the reply between
                                                a DI and an EI (7165h-7181h in BL2ENG.BNS; its delay at 0B33h is a loop
                                                of IN0s) and the board raises no NMI */
#define BQG_TB_S 3.0e-3                      /* the control's (bqg_tb_break) */
#define BQG_SAMPLE_S 1.125e-3                /* the host's bit, read here after its fall: between tDSU (750 us, a 1
                                                is high by then) and tDV (1.5 ms, a 0 still low) */
#define BQG_CYCLE_S 3.5e-3                   /* the gauge's bits apart (tCYCB, 3 to 6 ms), from the command's last
                                                bit's fall to its first */
#define BQG_ONE_S 0.6e-3                     /* its 1: low for tSTRB (500 us or more), high by tDSU (750 us) */
#define BQG_ZERO_S 1.6e-3                    /* its 0: low past tDV (1.5 ms), high by tSSU (2.25 ms) */

int bqg_msb_break, bqg_tb_break;

static unsigned long long ticks(const bq_gauge *g, double s)
{
    return (unsigned long long)(s * g->hz + 0.5);
}

void bqg_init(bq_gauge *g, double hz)
{
    memset(g, 0, sizeof *g);
    g->hz = hz;
}

void bqg_on(bq_gauge *g, int on)
{
    g->on = on;
    g->nbits = 0;
    g->writing = 0;
    g->replying = 0;
}

void bqg_set(bq_gauge *g, int reg, int value)
{
    g->reg[reg & 0x7F] = (unsigned char)value;
}

int bqg_get(const bq_gauge *g, int reg)
{
    return g->reg[reg & 0x7F];
}

static void command_bit(bq_gauge *g, int bit, unsigned long long fell)
{
    g->bits |= (unsigned)bit << g->nbits;
    if (++g->nbits < 8)
        return;
    g->nbits = 0;
    if (g->writing) {                        /* the sheet's R/W registers take a write; the rest ignore it */
        int a = g->cmd & 0x7F;
        if (a == 0x03 || a == 0x04 || a == 0x05 || a == 0x0A)
            g->reg[a] = (unsigned char)g->bits;
        g->writing = 0;
    } else if (g->bits & 0x80) {             /* W/R 1: the next eight bits are written */
        g->cmd = g->bits;
        g->writing = 1;
    } else {
        g->reply = g->reg[g->bits & 0x7F];
        g->reply_at = fell + ticks(g, BQG_CYCLE_S);
        g->replying = 1;
    }
    g->bits = 0;
}

void bqg_host(bq_gauge *g, unsigned long long t, int low)
{
    if (!g->on || low == g->host_low)
        return;
    g->host_low = low;
    if (low) {
        g->low_at = t;
        return;
    }
    if (t - g->low_at >= ticks(g, bqg_tb_break ? BQG_TB_S : BQG_BREAK_S)) {   /* a break: what was under way ends */
        g->nbits = 0;
        g->bits = 0;
        g->writing = 0;
        g->replying = 0;
        return;
    }
    g->replying = 0;                         /* the host has the line: a reply is over */
    command_bit(g, t - g->low_at < ticks(g, BQG_SAMPLE_S), g->low_at);
}

int bqg_line(const bq_gauge *g, unsigned long long t)
{
    unsigned long long cycle, k, into;
    int bit;
    if (g->host_low)
        return 0;
    if (!g->on || !g->replying || t < g->reply_at)
        return 1;
    cycle = ticks(g, BQG_CYCLE_S);
    k = (t - g->reply_at) / cycle;
    if (k >= 8)
        return 1;
    into = (t - g->reply_at) - k * cycle;
    bit = (g->reply >> (bqg_msb_break ? 7 - (int)k : (int)k)) & 1;
    return into >= ticks(g, bit ? BQG_ONE_S : BQG_ZERO_S);
}
