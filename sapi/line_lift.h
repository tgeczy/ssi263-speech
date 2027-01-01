/* line_lift.h -- which request the Braille Lite's "Lift line starts (as note-taking mode)" lifts, on SAPI.
 *
 * The unit lifts the start of a line moved to and no line of a text it reads on (measured on the emulated units: its
 * read-on command lifts none, bl_voice.h).  SAPI tells an engine neither: a request is a request.  What it does show
 * is when each one came against the last one's sound, and a program that reads on sends its next text as that sound
 * ends, while a line the listener moved to comes whenever they pressed the key.  So, as on Apple and Android
 * (LineLift.swift, LineLift.kt), with three choices:
 *
 *   Off         no line is lifted;
 *   Predictive  a request is reading on, and is spoken flat, once it and the one before it both came "just after the
 *               end" of the text before -- or at once when SAPI itself had it queued behind the last (it comes the
 *               moment that one returns, with nothing stopped between).  Every other request is lifted.  Going by
 *               timing it can miss: the first two pieces of a read are lifted, and a listener who moves twice in a
 *               row in the band gets a flat line;
 *   Always      every request is lifted.
 *
 * "Just after the end": the end of the last request's sound is when its first audio was written plus its length, and
 * it must have been written whole (an abort is a move).  The band is measured, and it is the program's more than
 * ours -- NVDA 2026.3 beta 2's SAPI 5 driver (64-bit), two reads of twelve lines and 27 moves in Notepad: the 22
 * pieces read on came 155 to 178 ms after the end; its own chained announcements 161 to 195 ms; a move after a line
 * had ended 260 to 1299 ms; a move that cut a line off 253 to 301 ms before the end.  Its 32-bit SAPI 5 synth, run
 * with Predictive on: eleven pieces read on 154 to 177 ms after the end (the first two lifted, nine flat), nine moves
 * 675 to 1367 ms and two cut-ins, all lifted.  Not measured: JAWS, and programs playing through SAPI's own audio
 * output (their queued requests are the "at once" case above).
 *
 * Plain C, no Windows: the engine keeps one ssi_lift (ssi263_sapi.cpp) and sapi/test_sapi_lift.py holds the rule to
 * the measured runs through the development DLL.  MIT.
 */
#ifndef SSI_LINE_LIFT_H
#define SSI_LINE_LIFT_H

#include <string.h>

enum { SSI_LIFT_OFF = 0, SSI_LIFT_PREDICTIVE = 1, SSI_LIFT_ALWAYS = 2 };
#define SSI_LIFT_READ_ON 2              /* so many requests in a row just after the end: reading on */
#define SSI_LIFT_QUEUED_MS 10           /* came within this of the last one's return: SAPI had it queued */
#define SSI_LIFT_AFTER_MIN_MS 130       /* "just after the end" of the last sound: the band, in ms */
#define SSI_LIFT_AFTER_MAX_MS 220

typedef struct {
    int have;                           /* a request has been spoken */
    int whole;                          /* ... and all of it was written: no abort, no failure */
    long long first_ms, returned_ms;    /* when its first audio was written, and when the call returned */
    long length_ms;                     /* how long its sound is */
    int close;                          /* how many requests in a row came just after the end */
} ssi_lift;

/* The registry's LineLift as a mode: 0 off, 2 always, and 1 -- what the setting's switch stored up to 0.9.6 -- or
   anything else predictive. */
static int ssi_lift_mode(unsigned long stored)
{
    return stored == 0 ? SSI_LIFT_OFF : stored == 2 ? SSI_LIFT_ALWAYS : SSI_LIFT_PREDICTIVE;
}

/* A request with text arrives at now_ms (the clock of ssi_lift_spoken's times): 1 if it is lifted.  Called for every
   such request whatever the mode, so a choice changed in the settings finds the count as it stands.  brk: a control
   (the development DLL's SSI263_SAPI_TEST_BREAK) -- "lift-one", one request in the band is reading on already;
   "lift-queued", a request SAPI had queued is not looked for. */
static int ssi_lift_decide(ssi_lift *l, int mode, long long now_ms, const char *brk)
{
    const int usable = l->have && l->whole;
    const long long from_end = now_ms - (l->first_ms + l->length_ms);
    const int queued = usable && now_ms - l->returned_ms < SSI_LIFT_QUEUED_MS && strcmp(brk, "lift-queued");
    if (queued)
        l->close = SSI_LIFT_READ_ON;
    else if (usable && from_end >= SSI_LIFT_AFTER_MIN_MS && from_end <= SSI_LIFT_AFTER_MAX_MS)
        l->close++;
    else
        l->close = 0;
    if (mode == SSI_LIFT_ALWAYS)
        return 1;
    if (mode != SSI_LIFT_PREDICTIVE)
        return 0;
    return l->close < (strcmp(brk, "lift-one") ? SSI_LIFT_READ_ON : 1);
}

/* The request is over.  wrote: it wrote audio, the first at first_ms and length_ms of it; whole: all of it.  A request
   stopped before its first audio leaves the last sound's times and marks it as cut: the next one is a move.  One
   that had nothing to say, and was not stopped, changes nothing. */
static void ssi_lift_spoken(ssi_lift *l, int wrote, long long first_ms, long length_ms, int whole, long long returned_ms)
{
    if (!wrote && whole)
        return;
    if (wrote) {
        l->have = 1;
        l->first_ms = first_ms;
        l->length_ms = length_ms;
    }
    l->whole = wrote && whole;
    l->returned_ms = returned_ms;
}

#endif
