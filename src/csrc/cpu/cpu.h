/* cpu.h -- the contract every CPU core in libssi263speech implements (DRAFT for review: Astra, Reply 73/76).
 *
 * One small C interface per core, the same shape for each: the Z180 (the Braille Lite), the 8085 (the Accent-PC)
 * and, later, an x86 real-mode core (Speak-Out, Accent-mini).  A board drives a core through it and never reaches
 * into a core's internals; a core never knows which board it is in.  CONTRACT.md defines the timing: what a step
 * is, when interrupts are sampled, what HALT, SLP and EI do, and what cycle count a callback sees.
 *
 * Version 2 (after Astra, Reply 78): a corrected path (*_step, *_run) and, for the Z180 only, a legacy compatibility
 * path (z180_run_legacy) that reproduces today's z180emu slice with its exceptions, so the current goldens hold
 * while the board moves onto this interface.  The Z180 for new work comes from MAME's BSD-3 core (Tomi's decision).
 * Nothing implements this yet.
 */
#ifndef SSI263_CPU_H
#define SSI263_CPU_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* What a core sees of its board.  *_create COPIES this struct; ctx must outlive the core.  Every callback gets ctx,
   the board's own instance: no globals anywhere, so two boards (two units) run side by side in one process, and on
   different threads.  Required: read, write, in, out.  Optional (NULL): fetch (-> read), irq_ack (-> FFh), serial_*,
   boundary.  A callback may call *_cycles, *_steps, *_pc, *_regs_get, *_set_irq and z180_csio_*; never *_step, *_run, *_reset or
   *_destroy.  CONTRACT.md 7 says what each callback sees, phase by phase. */
typedef struct cpu_bus {
    void *ctx;
    uint8_t (*read)(void *ctx, uint32_t addr);                /* memory: the PHYSICAL address (after any MMU) */
    uint8_t (*fetch)(void *ctx, uint32_t addr);               /* an opcode fetch; NULL: read */
    void (*write)(void *ctx, uint32_t addr, uint8_t value);
    uint8_t (*in)(void *ctx, uint16_t port);                  /* EXTERNAL I/O only: on-chip registers stay inside */
    void (*out)(void *ctx, uint16_t port, uint8_t value);
    /* the data bus during an interrupt acknowledge: byte n of the vector or, for the 8085's INTR, of the injected
       instruction (opcode, then operands); -1 = FFh */
    int (*irq_ack)(void *ctx, int line, int n);
    int (*serial_rx)(void *ctx, int channel);                 /* on-chip serial in: the next byte on the line, -1 = none */
    void (*serial_tx)(void *ctx, int channel, uint8_t byte);  /* on-chip serial out: a byte leaves the chip */
    int (*serial_pin)(void *ctx, int pin);                    /* input pins a core samples (Z180 /DCD0 /CTS; 8085 SID) */
    void (*serial_out_pin)(void *ctx, int pin, int level);    /* output pins (8085 SOD) */
    /* Phase D of every step (CONTRACT.md 1): after interrupt acceptance and its charge, after *_steps increments and
       the on-chip serial port has caught up; before the instruction.  The board's per-instruction work (scheduled
       keys, A/R readiness) happens here, so what it raises is sampled at the NEXT step's acceptance.  NULL: none. */
    void (*boundary)(void *ctx, uint32_t pc);
    /* x86 only: the host's software-interrupt seam (what Unicorn's UC_HOOK_INTR was; CONTRACT.md 4).  Called at E,
       from inside the instruction, for an INT n, INT 3, INTO taken (kind I86_INT_SOFTWARE) or a divide error
       (I86_INT_EXCEPTION), before anything is pushed; CS:IP are already past the instruction.  Nonzero: the host
       has serviced it -- nothing is pushed, the instruction ends there, and the registers are what the host left
       (it may call *_regs_set here); 0: the core vectors through the table as the CPU does.  Hardware interrupts
       and the single-step trap are never offered.  NULL: none. */
    int (*intercept)(void *ctx, int vector, int kind);
    /* Z180 only (CONTRACT.md 2, "SLEEP slots in one piece"): the board's consent to not being called.  Asked by
       z180_run between two steps while the CPU is asleep (SLP) with nothing requesting, after a step that began and
       ended asleep, so the board has seen a boundary at this PC.  The answer is how many of the COMING steps'
       boundaries -- the next step's is the first -- would do nothing at all and are not needed for anything else
       the board does, provided the CPU stays asleep and nobody calls into the board or the core in between; and
       serial_pin must answer the same at every one of those steps, from the first on, without side effects (a level
       the board changed at the boundary just taken is seen at the first, as stepping would see it).  0: none (step
       as usual).  The core then takes at most that many slots without calling boundary for them, fewer where its
       own timers, serial ports or the budget end sooner; serial_pin it asks at the first and the last of them only,
       with *_steps and *_cycles showing that slot's own; afterwards both stand as if each slot had been stepped.
       NULL: never (every board but one that sets it).  The last member, so source that zeroes its cpu_bus and was
       written before it existed means "never" once recompiled (an object built with the shorter struct does not:
       *_create copies the whole of it). */
    uint64_t (*idle)(void *ctx);
} cpu_bus;

/* ---- Z180 (Zilog Z80180 / Hitachi HD64180 family) ---------------------------------------------------------------- */
typedef struct z180 z180;

enum { Z180_INT0, Z180_INT1, Z180_INT2, Z180_NMI };            /* external lines; on-chip sources are internal */
enum { Z180_PIN_DCD0, Z180_PIN_CTS0 };                         /* bus->serial_pin: the ASCI's input pins */
#define Z180_DMA_CHUNK 16                                      /* burst DMA bytes per step (corrected path; model) */

typedef struct {                                               /* for lockstep tests: the programmer-visible state */
    uint16_t af, bc, de, hl, af2, bc2, de2, hl2, ix, iy, sp, pc;
    uint8_t i, r, im, iff1, iff2, halted, sleeping;
} z180_regs;

z180 *z180_create(const cpu_bus *bus, double clock_hz);
void z180_destroy(z180 *c);
void z180_reset(z180 *c);
int z180_step(z180 *c);                            /* one step (CONTRACT.md 1); returns its T-states */
uint64_t z180_run(z180 *c, uint64_t budget);       /* whole steps until >= budget T-states; returns those run */
/* Today's cpu_execute_z180(budget), exactly, exceptions included (CONTRACT.md 3): NMI only at slice entry, a burst
   DMA chunk taking the rest of the budget, SLP ending the slice.  NOT equivalent to repeated steps.  For the current
   goldens only; retired with them. */
uint64_t z180_run_legacy(z180 *c, uint64_t budget);
void z180_set_irq(z180 *c, int line, int asserted);
uint64_t z180_cycles(const z180 *c);               /* T-states since reset (CONTRACT.md 5) */
uint8_t z180_ccr(const z180 *c);                   /* the Z8S180's CCR as written (bit 7: PHI = XTAL, not XTAL/2);
                                                      0 on a core without one (the legacy path) */
uint64_t z180_steps(const z180 *c);                /* steps since reset, HALT and SLP slots included */
/* For tests.  The MAME core's step driver clocks the timers and decides whether an interrupt can be taken by quick
   paths of its own, and z180_run takes SLEEP slots in one piece where the board consents (cpu_bus.idle); mode 1
   makes this unit run MAME's routines and every slot singly instead, the reference the rest must equal
   (../blazie/test_bl_steps.c); 2 and 3 are that test's must-fail controls for the quick paths, 4 to 7 for the
   slots in one piece (one slot too many for the budget; the ASCI caught up to the end of the last slot as well as
   to its boundary; the timers' bound ignored; the board's consent ignored), each one thing made wrong; 8 is the quick
   paths with every slot stepped; 0, the default, is the shipped behaviour.  Nothing on the legacy core.
   z180_bulk_slots: the SLEEP slots taken in one piece so far (0 on the legacy core). */
void z180_set_reference(z180 *c, int mode);
uint64_t z180_bulk_slots(const z180 *c);
uint32_t z180_pc(const z180 *c);                   /* the SAVED instruction-start PC (regs_get: architectural) */
void z180_regs_get(const z180 *c, z180_regs *out);

typedef struct {                                               /* an ASCI channel's control registers, as written */
    uint8_t cntla, cntlb, stat, asext;
    uint16_t astc;
} z180_asci_regs;
/* An ASCI channel's (0 or 1) control registers, read without side effects, as the core holds them (CONTRACT.md 9:
   the pin bits differ between cores).  A board whose host carries the serial line to a real port programs that
   port from them (the line format the firmware chose). */
void z180_asci_get(const z180 *c, int channel, z180_asci_regs *out);
/* The CSI/O (clocked serial I/O) driven by an EXTERNAL clock (CNTR's SS = 111): the device on the far end is the
   master and clocks 8 bits whenever it likes.  z180_csio_clock is those 8 clocks: when a transfer is armed (CNTR TE
   and/or RE), TRDR's byte goes out (into *sent, when TE) and `in` comes into TRDR (when RE); TE and RE clear and EF
   sets, which requests the CSI/O interrupt while EIE is set (a level: reading or writing TRDR clears EF).  Returns
   the CNTR bits that were armed (10h TE, 20h RE), 0 when none was (the clocks move nothing a program can see).  The
   Z180's own clock (SS < 111) is not modelled.  z180_csio_cntr: CNTR as the core holds it, no side effects.  Both
   may be called from bus->boundary. */
int z180_csio_clock(z180 *c, uint8_t in, uint8_t *sent);
uint8_t z180_csio_cntr(const z180 *c);

/* ---- 8085 (Intel 8085A: the Accent-PC) ------------------------------------------------------------------------- */
typedef struct i8085 i8085;

enum { I8085_INTR, I8085_RST55, I8085_RST65, I8085_RST75, I8085_TRAP };   /* RST7.5 and TRAP edge-sensitive */
enum { I8085_PIN_SID = 0, I8085_PIN_SOD = 0 };

typedef struct {
    uint16_t af, bc, de, hl, sp, pc;
    uint8_t im;                                    /* the RIM view: masks, pending, IE */
    uint8_t halted;
} i8085_regs;

i8085 *i8085_create(const cpu_bus *bus, double clock_hz);
void i8085_destroy(i8085 *c);
void i8085_reset(i8085 *c);
int i8085_step(i8085 *c);
/* Board slice compatibility: a positive budget may end after a vectored acceptance's charge, before any
   instruction/boundary callback. Sets *accepted_only to 1 then (otherwise 0). No instruction effect is deferred
   artificially: it has not executed. The next call samples interrupts normally. Budget zero does nothing.
   Ordinary i8085_step and i8085_run retain their whole-step contract. */
int i8085_step_slice(i8085 *c, uint64_t budget, int *accepted_only);
uint64_t i8085_run(i8085 *c, uint64_t budget);
void i8085_set_irq(i8085 *c, int line, int asserted);
uint64_t i8085_cycles(const i8085 *c);
uint64_t i8085_steps(const i8085 *c);
uint32_t i8085_pc(const i8085 *c);                 /* the saved instruction-start PC; no side effects (no RIM) */
void i8085_regs_get(const i8085 *c, i8085_regs *out);

/* ---- V40 (NEC uPD70208: the Speak-Out) -------------------------------------------------------------------------
   The V20 instruction set on an 8-bit bus, 20-bit addresses.  The V40's on-chip peripherals (ICU, TCU, SCU, DMA) are
   NOT in the core: a board models what its firmware uses and drives INT from its interrupt controller.  Memory and
   port addresses reach the bus as they are (ports 16 bits, memory 20 bits).  CONTRACT.md 4 and 12 say what a step is
   here: a REP string instruction is one step per iteration. */
typedef struct v40 v40;

enum { V40_INT, V40_NMI };           /* INT: a level (the ICU's output), consumed by its acceptance; NMI: an edge */

typedef struct {                     /* NEC's names (Intel's): the programmer-visible state */
    uint16_t aw, cw, dw, bw, sp, bp, ix, iy;    /* AX CX DX BX SP BP SI DI */
    uint16_t ds1, ps, ss, ds0;                   /* ES CS SS DS */
    uint16_t ip, psw;                            /* psw: the flags as PUSHF stores them */
    uint8_t halted;
    uint8_t fault;                   /* BRKEM entered the 8080 emulation mode, which this core does not model: it stops */
    uint32_t undefined;              /* undefined or unimplemented opcodes executed since reset (MAME's own handling) */
    uint32_t undefined_at;           /* the linear address of the last one's step */
} v40_regs;

v40 *v40_create(const cpu_bus *bus, double clock_hz);
void v40_destroy(v40 *c);
void v40_reset(v40 *c);                            /* PS = FFFFh, IP = 0: the first fetch is at FFFF0h */
int v40_step(v40 *c);                              /* one step (CONTRACT.md 1, 12); returns its clocks */
uint64_t v40_run(v40 *c, uint64_t budget);         /* whole steps until >= budget clocks; returns those run */
void v40_set_irq(v40 *c, int line, int asserted);
uint64_t v40_cycles(const v40 *c);                 /* clocks since reset */
uint64_t v40_steps(const v40 *c);
uint32_t v40_pc(const v40 *c);                     /* the saved step-start address, LINEAR (PS * 16 + IP, 20 bits) */
void v40_regs_get(const v40 *c, v40_regs *out);

/* ---- x86 real mode (Intel 8086/8088: the Accent-mini's PC, running Aicom's SPKEMS.DVC) ---------------------------- */
typedef struct i86 i86;

enum { I86_INTR, I86_NMI, I86_TEST };              /* INTR a level (vector from irq_ack byte 0); NMI an edge; TEST
                                                      LOGICAL: asserted = active = the TEST pin electrically LOW,
                                                      WAIT passes; not asserted = pin HIGH, WAIT waits (3 + 5n).
                                                      Asserted in a new core, kept over reset (CONTRACT.md 4) */
enum { I86_INT_SOFTWARE, I86_INT_EXCEPTION };      /* cpu_bus.intercept's kind */

typedef struct {
    uint16_t ax, cx, dx, bx, sp, bp, si, di;
    uint16_t es, cs, ss, ds, ip;
    uint16_t flags;                                /* as PUSHF stores them: the 8086's bits 12-15 read 1 */
    uint8_t halted;
} i86_regs;

i86 *i86_create(const cpu_bus *bus, double clock_hz);
void i86_destroy(i86 *c);
void i86_reset(i86 *c);                            /* CS:IP = FFFF:0000, flags cleared (IF off) */
int i86_step(i86 *c);
uint64_t i86_run(i86 *c, uint64_t budget);
void i86_set_irq(i86 *c, int line, int asserted);
uint64_t i86_cycles(const i86 *c);
uint64_t i86_steps(const i86 *c);
uint32_t i86_pc(const i86 *c);                     /* the saved instruction start, linear (CS * 16 + IP, 20 bits) */
uint32_t i86_next_pc(const i86 *c);                /* x86 only: CS * 16 + IP now, where the next step starts unless
                                                      an interrupt is accepted (a host's "run until" test) */
void i86_regs_get(const i86 *c, i86_regs *out);
/* x86 only: a host that stands in for DOS and the BIOS (the Accent-mini's) writes registers between steps and from
   bus->intercept -- far calls into the driver, a service's results, the carry flag, a saved machine.  `halted` is
   ignored; setting TF does not arm the single-step trap (only POPF and IRET do, as MAME). */
void i86_regs_set(i86 *c, const i86_regs *in);
/* How many opcodes met so far mean something else on the 80186 and later (0Fh, 60h-6Fh, C0h, C1h, C8h, C9h, F1h:
   the 8086 runs them as POP CS, Jcc, RET and LOCK aliases); the last one's linear address and byte.  A program that
   needs a later CPU shows here. */
uint64_t i86_aliased(const i86 *c, uint32_t *last_addr, uint8_t *last_op);

/* ---- 6502 (MOS 6502, NMOS: the Apple II, running Sweet Micro Systems' Mockingboard text-to-speech) -------------
   Fake6502's instructions (public domain, Mike Chambers; via Jayson Smith's EchoTalk) behind our step driver,
   CONTRACT.md 13.  Memory-mapped I/O only: the bus's in and out are never called and may be NULL.  Decimal-mode
   ADC/SBC are upstream's and not the NMOS chip's (they store the binary sum), and the undocumented opcodes are
   upstream's guesses: both are counted (m6502_regs), so a board shows its firmware never reaches them. */
typedef struct m6502 m6502;

enum { M6502_IRQ, M6502_NMI };       /* IRQ: a level, masked by I; NMI: an edge */

typedef struct {
    uint16_t pc;
    uint8_t a, x, y, sp;
    uint8_t p;                       /* as PHP pushes it, less B: bit 5 reads 1 */
    uint32_t decimal;                /* ADC/SBC run with D set since reset */
    uint32_t undocumented;           /* undocumented opcodes run since reset */
    uint16_t undocumented_at;        /* the last one's address */
} m6502_regs;

m6502 *m6502_create(const cpu_bus *bus, double clock_hz);
void m6502_destroy(m6502 *c);
void m6502_reset(m6502 *c);                        /* PC from FFFCh-FFFDh, SP FDh, I set */
int m6502_step(m6502 *c);                          /* one step (CONTRACT.md 1, 13); returns its cycles */
uint64_t m6502_run(m6502 *c, uint64_t budget);
void m6502_set_irq(m6502 *c, int line, int asserted);
uint64_t m6502_cycles(const m6502 *c);
uint64_t m6502_steps(const m6502 *c);
uint32_t m6502_pc(const m6502 *c);                 /* the saved instruction-start PC */
void m6502_regs_get(const m6502 *c, m6502_regs *out);
/* A host that calls into its firmware (a JSR with its own return trap) sets the registers between steps; the counts
   in `in` are ignored. */
void m6502_regs_set(m6502 *c, const m6502_regs *in);

/* ---- 6809 (Motorola MC6809) ------------------------------------------------------------------------------------
   MAME's 6809 (BSD-3-Clause, Nathan Woods; its instructions generated from m6809.lst) behind our step driver,
   CONTRACT.md 14.  Memory-mapped I/O only: the bus's in and out are never called and may be NULL; irq_ack is not
   called either (the vectors are plain reads of FFF2h-FFFFh).  Cycles are E-clock cycles, one per bus cycle (on an
   MC6809 E is the crystal divided by 4).  A step is one whole instruction, its page prefix (10h, 11h) included; a
   core inside SYNC or CWAI does one-cycle slots.  The opcodes Motorola leaves unused run as upstream runs them and
   are counted (m6809_regs), so a board shows its program never reaches them. */
typedef struct m6809 m6809;

enum { M6809_IRQ, M6809_FIRQ, M6809_NMI };     /* IRQ and FIRQ: levels, masked by I and F; NMI: an edge, taken only
                                                  once S has been loaded (m6809_regs.nmi_armed) */
enum { M6809_RUNNING, M6809_IN_SYNC, M6809_IN_CWAI };          /* m6809_regs.waiting */

typedef struct {
    uint16_t pc, s, u, x, y;
    uint8_t a, b, dp;
    uint8_t cc;                      /* E F H I N Z V C, bit 7 to bit 0 */
    uint8_t nmi_armed;               /* S has been loaded since reset (LDS, LEAS, TFR r,S): NMI edges are latched */
    uint8_t waiting;                 /* M6809_IN_SYNC or M6809_IN_CWAI: the steps are one-cycle slots until a line ends it */
    uint8_t free_run;                /* 14h, 15h or CDh was executed: upstream's model of the chip's test mode, every
                                        step one read of the next address, until reset */
    uint8_t fault;                   /* the state machine met a state it does not have (upstream's fatalerror; no
                                        6809 code reaches it): one-cycle slots until reset */
    uint32_t undefined;              /* opcodes Motorola's opcode map leaves unused, run since reset */
    uint16_t undefined_at;           /* the last one's instruction address */
} m6809_regs;

m6809 *m6809_create(const cpu_bus *bus, double clock_hz);
void m6809_destroy(m6809 *c);
void m6809_reset(m6809 *c);                        /* DP = 0, I and F set, PC from FFFEh-FFFFh (read now), NMI disarmed */
int m6809_step(m6809 *c);                          /* one step (CONTRACT.md 1, 14); returns its E cycles */
uint64_t m6809_run(m6809 *c, uint64_t budget);     /* whole steps until >= budget cycles; returns those run */
void m6809_set_irq(m6809 *c, int line, int asserted);
uint64_t m6809_cycles(const m6809 *c);             /* E cycles since reset */
uint64_t m6809_steps(const m6809 *c);
uint32_t m6809_pc(const m6809 *c);                 /* the saved instruction-start PC */
uint32_t m6809_next_pc(const m6809 *c);            /* PC now: where the next step starts unless an interrupt is
                                                      accepted (a host's "run until" test, as i86_next_pc) */
void m6809_regs_get(const m6809 *c, m6809_regs *out);
/* A host that calls into its program (the entry point in PC, its own return address on the stack) sets the
   registers between steps.  It leaves any wait: the next step starts a new instruction at `in->pc`.  nmi_armed is
   set as given (the host's S stands in for the program's LDS); waiting, free_run, fault and the counts in `in` are
   ignored. */
void m6809_regs_set(m6809 *c, const m6809_regs *in);

/* ---- Z80 (Zilog Z80) ---------------------------------------------------------------------------------------------
   MAME's Z80 (BSD-3-Clause, Juergen Buchmueller; its instructions generated from z80.lst) behind our step driver,
   CONTRACT.md 15.  A plain Z80: no on-chip I/O, so every port reaches the bus's in and out, with the 16 address
   lines the chip drives during an I/O cycle (BC for IN r,(C) and OUT (C),r; A in the high byte for IN A,(n) and
   OUT (n),A): a board that decodes 8 bits masks the port.  A step is one instruction, its prefixes (CBh, DDh, EDh,
   FDh) included, one repetition of a block instruction (LDIR ...), or one 4-T HALT slot.  The undocumented opcodes
   run as upstream runs them. */
typedef struct z80 z80;

enum { Z80_INT, Z80_NMI };           /* INT: a level, masked by IFF1; its acknowledge reads irq_ack byte 0 (modes 0
                                        and 2 use it; mode 0 also bytes 1 and 2 after a CALL or JP opcode).  NMI: an
                                        edge, one acceptance for each time the line goes from released to asserted */

typedef struct {                     /* the programmer-visible state (z180_regs' fields, less the Z180's own) */
    uint16_t af, bc, de, hl, af2, bc2, de2, hl2, ix, iy, sp, pc;
    uint8_t i, r, im, iff1, iff2, halted;
    uint8_t fault;                   /* the generated machine met a state it does not have (upstream's assert; no
                                        Z80 code reaches it): 4-T slots until reset */
} z80_regs;

z80 *z80_create(const cpu_bus *bus, double clock_hz);
void z80_destroy(z80 *c);
void z80_reset(z80 *c);                            /* PC = 0, I = R = 0, IFF1 = IFF2 = 0, mode 0; the other registers
                                                      kept; a pending NMI edge dropped */
int z80_step(z80 *c);                              /* one step (CONTRACT.md 1, 15); returns its T-states */
uint64_t z80_run(z80 *c, uint64_t budget);         /* whole steps until >= budget T-states; returns those run */
void z80_set_irq(z80 *c, int line, int asserted);
uint64_t z80_cycles(const z80 *c);                 /* T-states since reset */
uint64_t z80_steps(const z80 *c);
uint32_t z80_pc(const z80 *c);                     /* the saved instruction-start PC */
uint32_t z80_next_pc(const z80 *c);                /* PC now: where the next step starts unless an interrupt is
                                                      accepted (a host's "run until" test, as i86_next_pc) */
void z80_regs_get(const z80 *c, z80_regs *out);
/* A host that calls into its program sets the registers between steps.  It leaves HALT, the EI delay and any cut
   instruction: the next step starts a new instruction at `in->pc`.  halted and fault in `in` are ignored. */
void z80_regs_set(z80 *c, const z80_regs *in);

#ifdef __cplusplus
}
#endif
#endif
