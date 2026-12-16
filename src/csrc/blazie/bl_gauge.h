/* bl_gauge.h -- the Braille Lite's battery gauge: a Benchmarq bq2010 gas gauge on a single-wire (HDQ) line, as the
 * firmware uses it for the status menu's % ("100 percent not charging").  Every Braille Lite 2000 language and both
 * Braille 'n Speak 2000s carry the same routines; the English Braille 'n Speak's % runs as the Braille Lite's
 * (test_battery bns).  The Braille 'n Speak 640 has none.
 *
 * Found by running the English Braille Lite 2000's firmware (port traces of the status menu's %), then read against
 * the bq2010's data sheet ("bq2010 Gas Gauge IC", Benchmarq's revision D of April 1995 as TI serves it: its "Serial
 * Communication Timing Specification", Table 6 and Figure 3).  The firmware's routines are at 718Eh-7207h (bank b,
 * physical 1918Eh):
 *
 *   The line: port A0h bit 5 drives it (0 pulls it low, 1 lets it go); port 81h bit 3 reads it.
 *   A break: low for 3.07 ms (the sheet's tB, 3 ms or more), then high; 2.97 ms with the double-speed upgrade on.
 *   A command bit, least significant first: a 1 low for 54 us, a 0 low for 2.18 ms (the sheet's tDSU at most
 *   750 us for a 1, tDV at least 1.5 ms for a 0); a bit every 3.4 ms or more (tCYCH, 3 ms).  With the upgrade on,
 *   42 us and 2.11 ms: the firmware times its delays rather than counting them.
 *   The reply, least significant first: the firmware waits for the line to fall, waits 0.81 ms and reads it.
 *   The % reads three registers, each with a break: 01h (FLGS1: bit 7, CHGS, is "charging"), 03h (NACH, the
 *   available charge) and 05h (LMD, the last measured discharge: the 100 % reference), and says NACH * 100 / LMD.
 *
 * The register map and every limit are the sheet's.  A break is any low longer than a bit can last (the sheet's
 * tSSU), not tB's 3 ms: the firmware's own break is shorter than that at double speed.  Chosen within the sheet's
 * limits, not measured on a unit: where the gauge samples the host's bits (BQG_SAMPLE_S), how long its own bits stay
 * low (BQG_ONE_S, BQG_ZERO_S) and how far apart they are (BQG_CYCLE_S), which also places its first bit after the
 * command's last.  Not modelled: the gauge counting charge itself (the host sets what it reads: bqg_set), the RST
 * register, the LED display.
 *
 * Time is the board's (T-states at its base clock, hz); a host that never calls bqg_on has no gauge, and the line
 * stays high: the firmware then waits for a reply forever, as a unit without its gauge would.
 * Portable C, no globals but the tests' controls.
 */
#ifndef BL_GAUGE_H
#define BL_GAUGE_H

#define BQG_FLGS1 0x01                       /* the primary status flags; bit 7 CHGS (charging), 1 EDV1, 0 EDVF */
#define BQG_NACH 0x03                        /* the nominal available charge, high byte */
#define BQG_LMD 0x05                         /* the last measured discharge (the 100 % reference) */
#define BQG_CHGS 0x80

typedef struct {
    double hz;                               /* board T-states per second */
    int on;                                  /* a gauge on the board */
    unsigned char reg[128];                  /* its registers, by the command's 7-bit address */
    int host_low;                            /* the host is pulling the line low */
    unsigned long long low_at;               /* since then */
    int nbits;                               /* bits of the command or data so far */
    unsigned bits;
    int writing;                             /* a write command came: the next 8 bits are its data */
    unsigned cmd;
    int replying;                            /* the reply's byte goes out from reply_at */
    unsigned char reply;
    unsigned long long reply_at;
} bq_gauge;

void bqg_init(bq_gauge *g, double hz);
void bqg_on(bq_gauge *g, int on);
void bqg_set(bq_gauge *g, int reg, int value);
int bqg_get(const bq_gauge *g, int reg);
/* the host's side of the line at board time t: low 1 pulls it low, 0 lets it go */
void bqg_host(bq_gauge *g, unsigned long long t, int low);
/* the line at board time t: 1 high, 0 low (the host's pull or the gauge's) */
int bqg_line(const bq_gauge *g, unsigned long long t);

/* the tests' controls: BL_GAUGE_BREAK=msb, the reply sent most significant bit first; BL_GAUGE_BREAK=tb, a break
   only after the sheet's full 3 ms */
extern int bqg_msb_break, bqg_tb_break;

#endif
