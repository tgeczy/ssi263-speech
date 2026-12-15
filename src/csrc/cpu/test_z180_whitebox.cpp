// test_z180_whitebox.cpp -- tests of the MAME core that cpu.h cannot drive, with the core's state set directly.
//
// It includes z180_mame.cpp (so it is built alone, not linked with it).  Kept apart from test_z180_contract.c,
// which uses cpu.h only.
//   dma1_level   MAME's e0deaf3898b, the DMA1 hunk: /DREQ1's edge or level sense is DCNTL.DMS1 (the reverted hunk
//                read DIM1, the transfer direction).  Level sense with DIM1 = 1: a held /DREQ1 keeps transferring;
//                edge sense with DIM1 = 0: one transfer, then /DREQ1 is consumed.
// The step driver's quick paths against the code they stand for (measured on the Braille Lite's firmware, nine steps
// in ten are SLEEP slots, and each paid for MAME's per-T-state timer loop and its whole interrupt check):
//   fast_timers  drv_clock against MAME's handle_io_timers from random timer states: the FRC, its prescaler, both
//                PRTs, TCR and the latched requests end the same.
//   fast_accept  drv_accept with drv_quiet's shortcut against drv_accept calling check_interrupts every time, from
//                random interrupt states: the T-states, every register and latch, and the stack writes are the same.
//   fast_asci    the ASCI's catch-up and hold against their plain arithmetic (a division by the sampling divide,
//                done on every call) over random rates, times, bytes and register writes: every field the same.
//   fast_steps   random programs -- random bytes salted with writes to and reads of the on-chip registers, EI, DI,
//                HALT, SLP and the interrupt modes -- on two units, one with MAME's paths (z180_set_reference 1),
//                with random interrupt lines, serial bytes, /DCD0 and CSI/O clocks: after every step the T-states,
//                the cycle and step counts, every register, timer and latch, both ASCI channels, and every bus
//                callback with its T-state are the same.
// z180_run's SLEEP slots in one piece (CONTRACT.md 2) against the same run with every slot stepped:
//   bulk_run     programs that sleep between interrupts (both PRTs, the ASCI, the lines, an NMI, IOSTOP on and
//                off, sleeping with IFF1 clear), on two units whose board schedules its events by step count and
//                says through cpu_bus.idle how many boundaries are free: after every z180_run -- budgets of 0, 1-4,
//                31-33 and random ones -- the T-states returned, the counts, every register, timer and latch, both
//                ASCI channels and every bus callback with its T-state are the same.
//   bulk_edges   the same comparison from sleeping states set by hand, each bound swept across its edge: every
//                prescaler value with both FRC parities and counters at 0-3 on either PRT or both, with and without
//                TIE and IFF1; the ASCI's next tick at every phase with 1-10 ticks left in the bit, a byte arriving,
//                a byte leaving; a board event 1-6 steps away that raises /INT1, raises the NMI or changes /DCD0
//                (the last two do not show to the quiet check at once); IOSTOP; HALT with DMA.
// Their must-fail controls are contract_controls.py's (each quick path made wrong in a scratch copy).
#include <cstdio>
#include <cstring>
#include <vector>
#include "z180_mame.cpp"

// z180_asci's friend: its fields, and the catch-up as it was before the early exit moved into the header
struct z180_asci_whitebox {
    template <class F> static void fields(z180_asci &a, F f)
    {
        f(&a.m_cntla, sizeof a.m_cntla); f(&a.m_cntlb, sizeof a.m_cntlb); f(&a.m_stat, sizeof a.m_stat);
        f(&a.m_tdr, sizeof a.m_tdr); f(&a.m_rdr, sizeof a.m_rdr); f(&a.m_asext, sizeof a.m_asext);
        f(&a.m_astc, sizeof a.m_astc); f(&a.m_dcd, sizeof a.m_dcd); f(a.m_fifo, sizeof a.m_fifo);
        f(a.m_fifo_err, sizeof a.m_fifo_err); f(&a.m_fifo_rd, sizeof a.m_fifo_rd); f(&a.m_fifo_n, sizeof a.m_fifo_n);
        f(&a.m_frame_bits, sizeof a.m_frame_bits); f(&a.m_sample_shift, sizeof a.m_sample_shift);
        f(&a.m_brg, sizeof a.m_brg); f(&a.m_next_tick, sizeof a.m_next_tick); f(&a.m_brg_count, sizeof a.m_brg_count);
        f(&a.m_rx_bits, sizeof a.m_rx_bits); f(&a.m_rx_data, sizeof a.m_rx_data); f(&a.m_tx_bits, sizeof a.m_tx_bits);
        f(&a.m_tx_data, sizeof a.m_tx_data);
    }
    static void plain_catch_up(z180_asci &a, uint64_t now)
    {
        uint64_t div = (a.m_asext & z180_asci::ASEXT_X1) ? 1 : ((a.m_cntlb & z180_asci::CNTLB_DR) ? 64 : 16), ticks;
        if (a.m_index == 0 && a.m_bus->serial_pin)
            a.m_dcd = a.m_bus->serial_pin(a.m_bus->ctx, Z180_PIN_DCD0) ? 1 : 0;
        if (a.m_next_tick > now)
            return;
        ticks = (now - a.m_next_tick) / div + 1;
        a.m_next_tick += ticks * div;
        if (!a.m_brg)
            return;
        while (ticks >= a.m_brg_count) {
            ticks -= a.m_brg_count;
            a.m_brg_count = a.m_brg;
            a.bit_time();
        }
        a.m_brg_count -= (uint32_t)ticks;
    }
    // the request level as z180_asci.hpp words it: RIE with a byte, an error or (channel 0) /DCD0 high; TIE with TDRE
    static int plain_request(const z180_asci &a)
    {
        bool rie = (a.m_stat & 0x08) != 0, tie = (a.m_stat & 0x01) != 0;
        bool rx = (a.m_stat & 0xf0) != 0 || (a.m_index == 0 && !a.m_dcd && !(a.m_asext & 0x40));
        return (rie && rx) || (tie && (a.m_stat & 0x02) != 0);
    }
    template <class F> static void csio_fields(z180_csio &c, F f) { f(&c.m_cntr, sizeof c.m_cntr); f(&c.m_trdr, sizeof c.m_trdr); }
    static void set_phase(z180_asci &a, uint64_t next_tick, uint32_t ticks_left) { a.m_next_tick = next_tick; a.m_brg_count = ticks_left; }
    // quiet_slots by counting: the catch-ups at now, now + 3, ... that pass before one ends a bit time
    static uint64_t plain_quiet(const z180_asci &a, uint64_t now)
    {
        uint64_t next = a.m_next_tick, left = a.m_brg_count, n = 0;
        if (!a.m_brg)
            return ~(uint64_t)0;
        for (;; n++, now += 3) {
            uint64_t ticks = next <= now ? ((now - next) >> a.m_sample_shift) + 1 : 0;
            if (ticks >= left)
                return n;
            left -= ticks;
            next += ticks << a.m_sample_shift;
        }
    }
    // a byte one bit time short of arriving (rx) or of having left (tx): the bit that ends completes it
    static void seed_byte(z180_asci &a, int rx_bits, int tx_bits)
    {
        a.m_rx_bits = rx_bits; a.m_rx_data = 0x5a;
        a.m_tx_bits = tx_bits; a.m_tx_data = 0xa5;
    }
    static uint32_t brg(const z180_asci &a) { return a.m_brg; }
    static void plain_hold(z180_asci &a, uint64_t now)
    {
        uint64_t div = (a.m_asext & z180_asci::ASEXT_X1) ? 1 : ((a.m_cntlb & z180_asci::CNTLB_DR) ? 64 : 16);
        if (a.m_next_tick <= now)
            a.m_next_tick += ((now - a.m_next_tick) / div + 1) * div;
    }
};

namespace {

uint8_t mem[65536];
uint8_t rd(void *, uint32_t a) { return mem[a & 0xffff]; }
void wr(void *, uint32_t a, uint8_t v) { mem[a & 0xffff] = v; }
uint8_t in(void *, uint16_t) { return 0x5a; }
void out(void *, uint16_t, uint8_t) {}

int failures;

void report(const char *name, bool ok, const char *detail)
{
    std::printf("%-4s %-13s %s\n", ok ? "ok" : "FAIL", name, detail);
    failures += !ok;
}

// DMA1 with 8 bytes to go, /DREQ1 asserted and held, over 4 steps of NOPs; returns the bytes transferred
int dma1_transfers(uint8_t dcntl)
{
    std::memset(mem, 0, sizeof mem);            // NOPs
    cpu_bus bus = {};
    bus.read = rd;
    bus.write = wr;
    bus.in = in;
    bus.out = out;
    z180 *c = z180_create(&bus, 6144000.0);
    z180_device &d = *c->dev;
    d.m_dcntl = dcntl;                          // no wait states; DMS1 / DIM1 as given
    d.m_dma_mar1.d = 0x1000;
    d.m_dma_iar1.d = 0x0080;                    // an external port
    d.m_dma_bcr[1].w = 8;
    d.m_dstat = Z180_DSTAT_DE1 | Z180_DSTAT_DME;
    d.execute_set_input(Z180_INPUT_LINE_DREQ1, ASSERT_LINE);
    for (int i = 0; i < 4; i++)
        z180_step(c);
    int n = 8 - d.m_dma_bcr[1].w;
    z180_destroy(c);
    return n;
}

// ---- the quick paths against the code they stand for --------------------------------------------------------------

uint64_t rnd(uint64_t &s)                              // 53 random bits: take nothing from above bit 52
{
    s ^= s << 13;
    s ^= s >> 7;
    s ^= s << 17;
    return s >> 11;
}

// Everything a step can change in the core, in a fixed order (f(address, size)).  Not the instruction's scratch
// values (m_ea, m_rtemp, m_ioltemp, m_icount, m_extra_cycles): they are rewritten before they are read.
template <class F> void core_fields(z180_device &d, F f)
{
#define FIELD(x) f(&d.x, sizeof d.x)
    FIELD(m_PREPC); FIELD(m_PC); FIELD(m_SP); FIELD(m_AF); FIELD(m_BC); FIELD(m_DE); FIELD(m_HL); FIELD(m_IX);
    FIELD(m_IY); FIELD(m_AF2); FIELD(m_BC2); FIELD(m_DE2); FIELD(m_HL2); FIELD(m_R); FIELD(m_R2); FIELD(m_IFF1);
    FIELD(m_IFF2); FIELD(m_HALT); FIELD(m_IM); FIELD(m_I); FIELD(m_tmdr_latch); FIELD(m_read_tcr_tmdr); FIELD(m_iol);
    FIELD(m_tmdr); FIELD(m_rldr); FIELD(m_tcr); FIELD(m_frc); FIELD(m_frc_prescale); FIELD(m_dma_sar0);
    FIELD(m_dma_dar0); FIELD(m_dma_bcr); FIELD(m_dma_mar1); FIELD(m_dma_iar1); FIELD(m_dstat); FIELD(m_dmode);
    FIELD(m_dcntl); FIELD(m_il); FIELD(m_itc); FIELD(m_rcr); FIELD(m_mmu_cbr); FIELD(m_mmu_bbr); FIELD(m_mmu_cbar);
    FIELD(m_omcr); FIELD(m_iocr); FIELD(m_mmu); FIELD(m_tmdrh); FIELD(m_tmdr_value); FIELD(m_nmi_state);
    FIELD(m_nmi_pending); FIELD(m_irq_state); FIELD(m_int_pending); FIELD(m_after_EI); FIELD(m_inject_pending);
#undef FIELD
    z180_asci_whitebox::fields(d.m_asci_0, f);
    z180_asci_whitebox::fields(d.m_asci_1, f);
    z180_asci_whitebox::csio_fields(d.m_csio_0, f);
    z8s180_device &s = static_cast<z8s180_device &>(d);        // z180_create makes a Z8S180: CCR and CMR
    f(&s.m_ccr, sizeof s.m_ccr);
    f(&s.m_cmr, sizeof s.m_cmr);
}

// What reset leaves as it finds it (the PRT's data and reload registers, the DMA registers, the scratch values):
// given a value, so two units start from the same defined state and nothing compared was never written.
void seed_unset(z180_device &d)
{
    for (int i = 0; i < 2; i++) {
        d.m_tmdr[i].w = 0xffff;
        d.m_rldr[i].w = 0xffff;
        d.m_dma_bcr[i].w = 0;
    }
    d.m_dma_sar0.d = d.m_dma_dar0.d = d.m_dma_mar1.d = d.m_dma_iar1.d = 0;
    d.m_rtemp = 0;
    d.m_ioltemp = 0;
    d.m_icount = 0;
    d.m_extra_cycles = 0;
    d.m_inject_pc0 = 0;
    d.m_inject_trapped = 0;
}

void core_state(z180_device &d, std::vector<uint8_t> &v)
{
    v.clear();
    core_fields(d, [&v](const void *p, size_t n) { v.insert(v.end(), (const uint8_t *)p, (const uint8_t *)p + n); });
}

bool core_same(z180_device &a, z180_device &b)
{
    static std::vector<uint8_t> va, vb;                 // kept: millions of comparisons
    core_state(a, va);
    core_state(b, vb);
    return va == vb;
}

void core_copy(z180_device &to, z180_device &from)       // every field of core_fields; not the bus, not the tables
{
    std::vector<uint8_t> v;
    size_t at = 0;
    core_state(from, v);
    core_fields(to, [&v, &at](void *p, size_t n) { std::memcpy(p, v.data() + at, n); at += n; });
}

// A machine for the quick-path tests: 1 MB of memory, and a bus whose every answer comes from the machine's own
// random stream, so two machines given the same seed answer alike as long as their cores ask alike.  h is a hash of
// every callback with the T-state it came at.
struct rmachine {
    std::vector<uint8_t> mem;
    uint64_t rng, h;
    z180 *c;
    int dcd;
    // For the slots-in-one-piece tests: the board's events come by step count (next_event: the step whose boundary
    // has one) or, by_time, by T-state (next_time: the first boundary at or after it), so it can say how many
    // boundaries before the next are free (m_idle); between events its boundary does nothing and leaves no trace.
    // force: every event raises /INT1 (1), raises the NMI (2), pulls /DCD0 low (3) or raises /INT0 for an IM 0
    // acknowledge that injects an SLP and lets the line go (4); 0, a random one.
    // Its pin leaves no trace either, but it checks the counts the core shows it (Astra's review of the first
    // version: the getters must be the sampling slot's own): a sample belongs to a step after the last boundary's,
    // at least 3 T-states on; a later sample with no boundary between (slots taken in one piece) is 3 T-states a
    // step after that one while the CPU sleeps, and no less once an acceptance has woken it.  Anything else goes
    // into the hash, which the unit stepped slot by slot never does.
    bool sched = false, by_time = false;
    int force = 0;
    uint64_t next_event = 0, next_time = 0;
    bool b_seen = false, p_seen = false;
    uint64_t b_step = 0, b_cycle = 0, p_step = 0, p_cycle = 0;
    long injected = 0;                    // the SLPs injected (force 4)
    long tx_seen = 0, rx_asked = 0;       // bytes that left; times the bus was asked for one
    bool ev_seen = false;                 // an event has come, when this many slots had been taken in one piece
    uint64_t bulk_at_ev = 0;
    std::vector<uint64_t> *pin_log = nullptr;   // every pin sample's step and cycle counts, when asked for
    void mix(uint64_t x) { h = (h ^ x) * 1099511628211ULL; }
    void stamp(uint64_t x) { mix(x); mix(c ? z180_cycles(c) : 0); }
};
uint8_t m_rd(void *x, uint32_t a) { rmachine *m = (rmachine *)x; m->stamp(a); return m->mem[a & 0xfffff]; }
void m_wr(void *x, uint32_t a, uint8_t v) { rmachine *m = (rmachine *)x; m->stamp(((uint64_t)a << 8) | v); m->mem[a & 0xfffff] = v; }
uint8_t m_in(void *x, uint16_t p) { rmachine *m = (rmachine *)x; uint8_t v = (uint8_t)rnd(m->rng); m->stamp(0x10000 | p); return v; }
void m_out(void *x, uint16_t p, uint8_t v) { rmachine *m = (rmachine *)x; m->stamp(0x2000000 | ((uint64_t)p << 8) | v); }
int m_ack(void *x, int line, int n)
{
    rmachine *m = (rmachine *)x;
    m->stamp(0x3000000 | (line << 8) | n);
    if (m->force == 4) {                  // IM 0: the injected instruction is SLP, and the device lets /INT0 go
        z180_set_irq(m->c, Z180_INT0, 0);
        m->injected += n == 1;
        return n == 0 ? 0xed : 0x76;
    }
    return (int)(rnd(m->rng) & 0xff);
}
int m_srx(void *x, int ch)
{
    rmachine *m = (rmachine *)x;
    uint64_t r = rnd(m->rng);
    m->stamp(0x4000000 | ch);
    m->rx_asked++;
    return r % 5 == 0 ? (int)((r >> 8) & 0xff) : -1;
}
void m_stx(void *x, int ch, uint8_t v) { rmachine *m = (rmachine *)x; m->stamp(0x5000000 | (ch << 8) | v); m->tx_seen++; }
int m_pin(void *x, int pin)
{
    rmachine *m = (rmachine *)x;
    if (!m->sched)
        m->stamp(0x7000000 | pin);
    else if (m->c && m->pin_log) {
        m->pin_log->push_back(z180_steps(m->c));
        m->pin_log->push_back(z180_cycles(m->c));
    }
    if (m->sched && m->c && m->b_seen) {
        uint64_t s = z180_steps(m->c), t = z180_cycles(m->c);
        uint64_t due = m->p_cycle + 3 * (s - m->p_step);
        bool ok = s == m->b_step + 1 ? t >= m->b_cycle + 3
                                     : s > m->b_step + 1 && m->p_seen && (m->c->dev->m_HALT == 2 ? t == due : t >= due);
        if (!ok)
            m->mix(0xBAD0000 | pin);
        if (s == m->b_step + 1) {
            m->p_seen = true;
            m->p_step = s;
            m->p_cycle = t;
        }
    }
    return pin == Z180_PIN_DCD0 ? m->dcd : 0;
}
// the boundaries of the coming steps are at steps s + 1, s + 2, ..., and, asleep, at T-states T, T + 3, ...
uint64_t m_idle(void *x)
{
    rmachine *m = (rmachine *)x;
    uint64_t s = z180_steps(m->c), t = z180_cycles(m->c);
    if (m->by_time)
        return m->next_time > t ? (m->next_time - t + 2) / 3 : 0;
    return m->next_event > s + 1 ? m->next_event - s - 1 : 0;
}
void m_boundary(void *x, uint32_t pc)
{
    rmachine *m = (rmachine *)x;
    if (m->sched) {
        m->b_seen = true;
        m->p_seen = false;
        m->b_step = z180_steps(m->c);
        m->b_cycle = z180_cycles(m->c);
        if (m->by_time ? m->b_cycle < m->next_time : m->b_step < m->next_event)
            return;
        uint64_t r = rnd(m->rng);
        uint8_t sent = 0;
        m->stamp(0x6000000 | pc);
        if (!m->ev_seen) {
            m->ev_seen = true;
            m->bulk_at_ev = z180_bulk_slots(m->c);
        }
        if (m->force == 1) z180_set_irq(m->c, Z180_INT1, 1);
        else if (m->force == 2) z180_set_irq(m->c, Z180_NMI, 1);
        else if (m->force == 3) m->dcd = 0;
        else if (m->force == 4) z180_set_irq(m->c, Z180_INT0, 1);
        else if (r % 4 == 0) z180_set_irq(m->c, (int)((r >> 8) % 3), (int)((r >> 16) % 3 == 0));
        else if (r % 4 == 1) m->mix((uint64_t)z180_csio_clock(m->c, (uint8_t)(r >> 24), &sent) << 8 | sent);
        else if (r % 4 == 2) m->dcd ^= (int)((r >> 8) % 3 == 0);
        else if ((r >> 8) % 7 == 0) z180_set_irq(m->c, Z180_NMI, (int)((r >> 20) & 1));
        else for (int k = 0; k < 3; k++) z180_set_irq(m->c, k, 0);                 // the lines let go
        uint64_t gap = (r >> 30) % 6 == 0 ? (r >> 34) % 4 : (r >> 34) % 1500;
        m->next_event = m->b_step + 1 + gap;
        m->next_time = m->b_cycle + 1 + 3 * gap + (r >> 27) % 3;      // (at any phase of the 3 T-states)
        return;
    }
    uint64_t r = rnd(m->rng);
    uint8_t sent = 0;
    m->stamp(0x6000000 | pc);
    if (r % 97 == 0) z180_set_irq(m->c, (int)((r >> 8) % 3), (int)((r >> 16) & 1));
    if (r % 1009 == 0) z180_set_irq(m->c, Z180_NMI, (int)((r >> 20) & 1));
    if (r % 211 == 0) m->mix((uint64_t)z180_csio_clock(m->c, (uint8_t)(r >> 24), &sent) << 8 | sent);
    if (r % 4001 == 0) m->dcd ^= 1;
}

cpu_bus rbus(rmachine *m)
{
    cpu_bus bus = {};
    bus.ctx = m;
    bus.read = m_rd;
    bus.write = m_wr;
    bus.in = m_in;
    bus.out = m_out;
    bus.irq_ack = m_ack;
    bus.serial_rx = m_srx;
    bus.serial_tx = m_stx;
    bus.serial_pin = m_pin;
    bus.boundary = m_boundary;
    bus.idle = m_idle;                    // (asked only by z180_run, and only of a unit not in reference mode)
    return bus;
}

// A random program: random bytes, salted with what makes the on-chip peripherals and the interrupt system move.
void random_program(std::vector<uint8_t> &mem, uint64_t seed)
{
    static const uint8_t ports[] = {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c,
                                    0x0d, 0x0e, 0x0f, 0x10, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x1a, 0x1b,
                                    0x1f, 0x20, 0x26, 0x2e, 0x30, 0x31, 0x32, 0x33, 0x34, 0x36, 0x38, 0x39, 0x3a,
                                    0x3f};
    // values that start things: ASCI enables and rates, RIE/TIE, the PRTs running with their interrupts, the
    // interrupt lines' enables, and now and then IOSTOP
    static const uint8_t starts[][2] = {{0x00, 0x64}, {0x02, 0x00}, {0x04, 0x09}, {0x01, 0x64}, {0x03, 0x01},
                                        {0x05, 0x09}, {0x10, 0x33}, {0x10, 0x11}, {0x0e, 0x03}, {0x0f, 0x00},
                                        {0x16, 0x07}, {0x17, 0x00}, {0x34, 0x07}, {0x3f, 0x20}, {0x3f, 0x00},
                                        {0x0a, 0x47}, {0x12, 0x10}, {0x06, 0x55},
                                        // DMA: counts, then channel 0 enabled (cycle steal; burst with MMOD),
                                        // channel 1 enabled, their interrupts
                                        {0x26, 0x09}, {0x27, 0x00}, {0x2e, 0x05}, {0x2f, 0x00}, {0x31, 0x00},
                                        {0x31, 0x02}, {0x30, 0x60}, {0x30, 0x90}, {0x30, 0x6c}, {0x32, 0x00}};
    uint64_t s = seed * 0x9E3779B97F4A7C15ULL + 1;
    size_t i = 0;
    mem.assign(1 << 20, 0);
    while (i + 8 < mem.size()) {
        uint64_t r = rnd(s);
        switch (r % 16) {
        case 0: {                                       // LD A,n ; OUT0 (p),A
            mem[i++] = 0x3e; mem[i++] = (uint8_t)(r >> 8);
            mem[i++] = 0xed; mem[i++] = 0x39; mem[i++] = ports[(r >> 16) % sizeof ports];
            break;
        }
        case 1: {                                       // ... one that starts something
            const uint8_t *q = starts[(r >> 8) % (sizeof starts / sizeof starts[0])];
            mem[i++] = 0x3e; mem[i++] = q[1];
            mem[i++] = 0xed; mem[i++] = 0x39; mem[i++] = q[0];
            break;
        }
        case 2: mem[i++] = 0xed; mem[i++] = 0x38; mem[i++] = ports[(r >> 8) % sizeof ports]; break;   // IN0 A,(p)
        case 3: mem[i++] = 0xfb; break;                 // EI
        case 4:
            if ((r >> 8) % 4 == 0) { mem[i++] = 0xed; mem[i++] = 0x76; }          // SLP
            else if ((r >> 8) % 4 == 1) mem[i++] = 0x76;                          // HALT
            else if ((r >> 8) % 4 == 2) mem[i++] = 0xf3;                          // DI
            else { mem[i++] = 0xed; mem[i++] = (r >> 12) & 1 ? 0x56 : 0x5e; }     // IM 1 / IM 2
            break;
        case 5: mem[i++] = 0x00; break;                 // NOP: lets a started timer run
        default: mem[i++] = (uint8_t)(r >> 8); break;
        }
    }
}

struct ref_pair {
    rmachine a, b;                                      // a: MAME's own paths; b: the quick ones
    ref_pair(uint64_t seed)
    {
        a.rng = b.rng = seed * 2654435761ULL + 99;
        a.h = b.h = 1469598103934665603ULL;
        a.dcd = b.dcd = 1;
        a.c = b.c = nullptr;
        random_program(a.mem, seed);
        b.mem = a.mem;
        cpu_bus ba = rbus(&a), bb = rbus(&b);
        a.c = z180_create(&ba, 6144000.0);
        b.c = z180_create(&bb, 6144000.0);
        seed_unset(*a.c->dev);
        core_copy(*b.c->dev, *a.c->dev);
        z180_set_reference(a.c, 1);
    }
    ~ref_pair() { z180_destroy(a.c); z180_destroy(b.c); }
};

void fast_steps()
{
    char dsc[240];
    long steps = 0, sleeps = 0, halts = 0, taken = 0, ticks = 0, dma = 0, bursts = 0;
    for (uint64_t seed = 1; seed <= 120; seed++) {
        ref_pair p(seed);
        for (int k = 0; k < 20000; k++) {
            int halt = p.a.c->dev->m_HALT;
            uint8_t frc = p.a.c->dev->m_frc;
            uint16_t bcr0 = p.a.c->dev->m_dma_bcr[0].w, bcr1 = p.a.c->dev->m_dma_bcr[1].w;
            bool burst = p.a.c->dev->drv_burst();
            uint64_t before = p.a.c->cycles;
            int ta = z180_step(p.a.c), tb = z180_step(p.b.c);
            bool same = ta == tb && p.a.c->cycles == p.b.c->cycles && p.a.c->steps == p.b.c->steps
                        && p.a.c->pc == p.b.c->pc && p.a.h == p.b.h && p.a.dcd == p.b.dcd
                        && core_same(*p.a.c->dev, *p.b.c->dev);
            if (!same) {
                std::vector<uint8_t> sa, sb;
                size_t at = 0;
                core_state(*p.a.c->dev, sa);
                core_state(*p.b.c->dev, sb);
                while (at < sa.size() && sa[at] == sb[at])
                    at++;
                std::snprintf(dsc, sizeof dsc, "program %d, step %d: MAME's paths %d T to cycle %llu, the quick ones "
                              "%d T to %llu; callbacks %s; state differs first at byte %d of %d", (int)seed, k, ta,
                              (unsigned long long)p.a.c->cycles, tb, (unsigned long long)p.b.c->cycles,
                              p.a.h == p.b.h ? "the same" : "DIFFER", (int)(at < sa.size() ? at : -1), (int)sa.size());
                report("fast_steps", false, dsc);
                return;
            }
            steps++;
            sleeps += halt == 2;
            halts += halt == 1;
            taken += ta != 3 && halt != 0 && p.a.c->dev->m_HALT == 0;
            ticks += p.a.c->dev->m_frc != frc || p.a.c->cycles - before >= 10;
            dma += p.a.c->dev->m_dma_bcr[0].w != bcr0 || p.a.c->dev->m_dma_bcr[1].w != bcr1;
            bursts += burst;
        }
    }
    std::snprintf(dsc, sizeof dsc, "120 random programs, %ld steps (%ld SLEEP slots, %ld HALT slots, %ld of them "
                  "ended by an interrupt; an FRC tick in %ld; a DMA transfer in %ld, %ld burst chunks): the quick "
                  "paths as MAME's own at every one", steps, sleeps, halts, taken, ticks, dma, bursts);
    // the programs must reach the states the quick paths are for, or the comparison shows nothing
    report("fast_steps", sleeps > 20000 && halts > 20000 && taken > 500 && ticks > 100000 && dma > 1000
           && bursts > 100, dsc);
}

void fast_timers()
{
    char dsc[200];
    rmachine ma, mb;
    ma.c = mb.c = nullptr;
    ma.rng = mb.rng = 7;
    ma.h = mb.h = 0;
    ma.dcd = mb.dcd = 1;
    ma.mem.assign(1 << 20, 0);
    mb.mem = ma.mem;
    cpu_bus ba = rbus(&ma), bb = rbus(&mb);
    ma.c = z180_create(&ba, 6144000.0);
    mb.c = z180_create(&bb, 6144000.0);
    z180_device &a = *ma.c->dev, &b = *mb.c->dev;
    seed_unset(a);
    uint64_t s = 0x1234567;
    long cases = 0, ticked = 0, flagged = 0, long_runs = 0;
    bool ok = true;
    for (; cases < 1000000 && ok; cases++) {
        uint64_t r = rnd(s);
        a.m_frc = (uint8_t)r;
        a.m_frc_prescale = (uint8_t)((r >> 8) % 37 == 0 ? (r >> 16) : (r >> 16) % 10);   // now and then out of range
        a.m_tcr = (uint8_t)(r >> 24);
        a.m_tmdr_value[0] = (uint16_t)((r >> 32) % 5 ? (r >> 34) % 6 : r >> 34);
        a.m_tmdr_value[1] = (uint16_t)((r >> 40) % 5 ? (r >> 42) % 6 : r >> 42);
        r = rnd(s);
        a.m_rldr[0].w = (uint16_t)r;
        a.m_rldr[1].w = (uint16_t)(r >> 16);
        a.m_IFF1 = (r >> 32) & 1;
        a.m_after_EI = (r >> 33) % 7 == 0;
        std::memset(a.m_int_pending, 0, sizeof a.m_int_pending);
        if ((r >> 36) % 5 == 0)
            a.m_int_pending[(r >> 40) % sizeof a.m_int_pending] = 1;
        core_copy(b, a);
        r = rnd(s);
        // T-states: an instruction's or a slot's few, an acceptance's or a DMA chunk's tens, and now and then far more
        int n = (int)(r % 11 == 0 ? (r >> 8) % 3000 : r % 13 == 0 ? 192 : r % 5 == 0 ? (r >> 8) % 200 : (r >> 8) % 48);   // (192: a burst-DMA chunk, test_z180_contract.c)
        uint8_t tcr = a.m_tcr, frc = a.m_frc;
        long_runs += n >= 100;
        a.handle_io_timers(n);
        b.drv_clock(n);
        ok = core_same(a, b);
        ticked += a.m_frc != frc;
        flagged += a.m_tcr != tcr;
    }
    std::snprintf(dsc, sizeof dsc, "%ld random timer states (the FRC ticked in %ld, a PRT's flag rose in %ld, %ld "
                  "runs of 100 T-states or more): drv_clock %s MAME's handle_io_timers", cases, ticked, flagged,
                  long_runs, ok ? "as" : "NOT as");
    report("fast_timers", ok && ticked > 250000 && flagged > 10000 && long_runs > 50000, dsc);
    z180_destroy(ma.c);
    z180_destroy(mb.c);
}

void fast_accept()
{
    char dsc[220];
    rmachine ma, mb;
    ma.c = mb.c = nullptr;
    ma.rng = mb.rng = 11;
    ma.h = mb.h = 0;
    ma.dcd = mb.dcd = 1;
    ma.mem.assign(1 << 20, 0);
    mb.mem = ma.mem;
    cpu_bus ba = rbus(&ma), bb = rbus(&mb);
    ma.c = z180_create(&ba, 6144000.0);
    mb.c = z180_create(&bb, 6144000.0);
    z180_device &a = *ma.c->dev, &b = *mb.c->dev;
    seed_unset(a);
    uint64_t s = 0x7654321;
    long cases = 0, taken = 0, quiet = 0;
    bool ok = true;
    a.m_drv_mode = 1;
    for (; cases < 500000 && ok; cases++) {
        uint64_t r = rnd(s);
        a.m_IFF1 = (r & 3) != 0;
        a.m_IFF2 = (r >> 2) & 1;
        a.m_after_EI = (r >> 3) % 9 == 0;
        a.m_IM = (uint8_t)((r >> 8) % 3);
        a.m_HALT = (uint8_t)((r >> 10) % 4 == 0 ? 1 + ((r >> 12) & 1) : 0);
        a.m_nmi_pending = (r >> 13) % 61 == 0;
        for (int i = 0; i < 3; i++)
            a.m_irq_state[i] = (r >> (14 + i)) % 5 == 0 ? ASSERT_LINE : CLEAR_LINE;
        a.m_itc = (uint8_t)((r >> 20) & 7);
        a.m_tcr = (uint8_t)((r >> 24) % 3 == 0 ? r >> 26 : 0);
        std::memset(a.m_int_pending, 0, sizeof a.m_int_pending);
        if ((r >> 34) % 4 == 0)
            a.m_int_pending[(r >> 36) % sizeof a.m_int_pending] = 1;
        r = rnd(s);
        ma.dcd = mb.dcd = (r >> 50) % 4 != 0;                    // /DCD0 high now and then: a request of its own
        a.m_asci_0.reset();
        a.m_asci_1.reset();
        a.m_asci_0.catch_up(0);                                 // samples /DCD0
        a.m_csio_0.reset();
        a.m_asci_0.stat_w((uint8_t)(r % 4 == 0 ? r >> 8 : 0));           // RIE and TIE (TDRE is set after reset)
        a.m_asci_1.stat_w((uint8_t)((r >> 16) % 4 == 0 ? r >> 18 : 0));
        if ((r >> 26) % 6 == 0) a.m_asci_0.rdr_w((uint8_t)r);             // a byte in the receiver: RDRF
        if ((r >> 30) % 6 == 0) a.m_asci_1.rdr_w((uint8_t)r);
        if ((r >> 34) % 7 == 0) { uint8_t sent; a.m_csio_0.cntr_w(0x67); a.m_csio_0.clock(0x5a, &sent); }   // EF with EIE
        uint64_t r2 = rnd(s);
        a.m_PC.d = (uint32_t)(r2 & 0xffff);
        a.m_SP.d = 0x8000 + (uint32_t)((r2 >> 16) & 0xfff);
        a.m_I = (uint8_t)(r2 >> 28);
        a.m_il = (uint8_t)((r2 >> 36) & 0xe0);
        a.m_inject_pending = 0;
        core_copy(b, a);
        bool burst = r2 % 13 == 0;                              // a burst-DMA step: only an NMI is accepted
        ma.h = mb.h = 0;                                // (the stack writes go into h, each with its address)
        quiet += a.m_IFF1 && !a.m_after_EI && b.drv_quiet();
        int ta = a.drv_accept(burst), tb = b.drv_accept(burst);
        ok = ta == tb && ma.h == mb.h && core_same(a, b);
        taken += ta != 0;
    }
    std::snprintf(dsc, sizeof dsc, "%ld random interrupt states (%ld accepted one, %ld were quiet with IFF1 set): "
                  "drv_accept with the shortcut %s with check_interrupts every time", cases, taken, quiet,
                  ok ? "as" : "NOT as");
    report("fast_accept", ok && taken > 50000 && quiet > 50000, dsc);
    z180_destroy(ma.c);
    z180_destroy(mb.c);
}

void fast_asci()
{
    char dsc[200];
    rmachine ma, mb;
    ma.c = mb.c = nullptr;
    ma.rng = mb.rng = 5;
    ma.h = mb.h = 0;
    ma.dcd = mb.dcd = 1;
    cpu_bus ba = rbus(&ma), bb = rbus(&mb);
    uint64_t s = 0xabcdef, now = 0;
    long ops = 0, bytes = 0, requests = 0;
    bool ok = true;
    std::vector<uint8_t> va, vb;
    for (int ch = 0; ch < 2 && ok; ch++) {
        z180_asci a(ch, &ba), b(ch, &bb);
        for (long k = 0; k < 400000 && ok; k++, ops++) {
            uint64_t r = rnd(s);
            switch (r % 23) {
            case 0: { uint8_t v = (uint8_t)(r >> 8); a.cntla_w(v); b.cntla_w(v); break; }
            case 1: { uint8_t v = (uint8_t)((r >> 8) & 0x2f); if ((r >> 20) % 3) v = (uint8_t)(v & ~7); a.cntlb_w(v); b.cntlb_w(v); break; }
            case 2: { uint8_t v = (uint8_t)(r >> 8); a.stat_w(v); b.stat_w(v); break; }
            case 3: { uint8_t v = (uint8_t)(r >> 8); a.tdr_w(v); b.tdr_w(v); break; }
            case 4: ok = a.rdr_r() == b.rdr_r(); break;
            case 5: { uint8_t v = (uint8_t)((r >> 8) & 0x58); if ((r >> 20) % 4) v = (uint8_t)(v & ~0x18); a.asext_w(v); b.asext_w(v); break; }
            case 6: { uint8_t v = (uint8_t)(r >> 8); a.astcl_w(v); b.astcl_w(v); break; }
            case 7: ma.dcd = mb.dcd = (int)((r >> 8) & 1); break;
            case 8: now += (r >> 8) % 5000; a.hold(now); z180_asci_whitebox::plain_hold(b, now); break;
            default:
                now += (r >> 8) % 7 == 0 ? (r >> 12) % 20000 : (r >> 12) % 40;
                a.catch_up(now);
                z180_asci_whitebox::plain_catch_up(b, now);
                break;
            }
            va.clear();
            vb.clear();
            z180_asci_whitebox::fields(a, [&va](const void *q, size_t n) { va.insert(va.end(), (const uint8_t *)q, (const uint8_t *)q + n); });
            z180_asci_whitebox::fields(b, [&vb](const void *q, size_t n) { vb.insert(vb.end(), (const uint8_t *)q, (const uint8_t *)q + n); });
            ok = ok && va == vb && ma.h == mb.h && a.stat_r() == b.stat_r()
                 && (a.check_interrupt() != 0) == (z180_asci_whitebox::plain_request(b) != 0);
            requests += a.check_interrupt() != 0;
        }
        bytes += (long)(ma.h != 0);
        ma.h = mb.h = 0;                                // each channel's bytes its own
    }
    std::snprintf(dsc, sizeof dsc, "%ld random register writes, reads, holds and catch-ups on both channels "
                  "(requesting after %ld): the ASCI's fields, its bytes and its request level %s with the plain "
                  "arithmetic", ops, requests, ok ? "as" : "NOT as");
    report("fast_asci", ok && bytes == 2 && requests > 10000, dsc);
}

// ---- z180_run's SLEEP slots in one piece ---------------------------------------------------------------------------

void emit(std::vector<uint8_t> &mem, size_t &at, std::initializer_list<int> bytes)
{
    for (int b : bytes)
        mem[at++] = (uint8_t)b;
}

// The interrupt side of a sleeping program: IM 1 and INT0 at 0038h, every on-chip vector (I = 10h, IL = 0) at 0070h,
// whose handler reads what lets each source go (TCR and both TMDRs, both ASCI's STAT and RDR, the CSI/O's CNTR and
// TRDR), turns both ASCI's transmit interrupts off again (nothing is ever sent, so TDRE would request for ever) and
// returns with interrupts enabled.  The NMI at 0066h goes to sleep at once (a step that wakes and ends asleep
// again: the slots that follow may be taken in one piece), and returns when the next request ends that sleep.
// (Astra's review: the handler was at 0040h and 40 bytes long, over the NMI's own two.)
void sleeper_vectors(std::vector<uint8_t> &mem)
{
    size_t at = 0x38;
    emit(mem, at, {0xc3, 0x70, 0x00});
    at = 0x66;
    emit(mem, at, {0xed, 0x76, 0xed, 0x45});
    at = 0x70;
    emit(mem, at, {0xf5, 0xed, 0x38, 0x10, 0xed, 0x38, 0x0c, 0xed, 0x38, 0x14, 0xed, 0x38, 0x04, 0xed, 0x38, 0x08,
                   0xed, 0x38, 0x05, 0xed, 0x38, 0x09, 0xed, 0x38, 0x0a, 0xed, 0x38, 0x0b,
                   0x3e, 0x08, 0xed, 0x39, 0x04, 0xed, 0x39, 0x05, 0xf1, 0xfb, 0xed, 0x4d});
    for (at = 0x1000; at < 0x1020;)
        emit(mem, at, {0x70, 0x00});
}

// A program that sleeps between interrupts: set-up, then a loop of blocks -- a few plain instructions, now and then a
// register changed (the PRTs' enables and reloads, the ASCI's interrupts and rate, IOSTOP, the lines' enables), EI
// or DI, SLP -- and back to the loop's start.
void sleeper_program(std::vector<uint8_t> &mem, uint64_t seed)
{
    static const uint8_t sets[][2] = {{0x10, 0x11}, {0x10, 0x33}, {0x10, 0x22}, {0x10, 0x03}, {0x10, 0x00},
                                      {0x04, 0x09}, {0x04, 0x08}, {0x04, 0x01}, {0x04, 0x00}, {0x02, 0x00},
                                      {0x02, 0x08}, {0x02, 0x01}, {0x3f, 0x20}, {0x3f, 0x00}, {0x3f, 0x00},
                                      {0x34, 0x07}, {0x34, 0x01}, {0x34, 0x06}, {0x05, 0x09}, {0x03, 0x00},
                                      {0x06, 0x5a}, {0x0a, 0x67}, {0x0a, 0x57}, {0x0a, 0x07}};
    uint64_t s = seed * 0x9E3779B97F4A7C15ULL + 7;
    size_t at = 0;
    mem.assign(1 << 20, 0);
    sleeper_vectors(mem);
    emit(mem, at, {0xc3, 0x00, 0x08});                                  // the set-up, clear of the vectors
    at = 0x800;
    // SP, I = 10h, IL = 0, IM 1, the lines' enables, both reloads and counters, the ASCI on, the timers started
    emit(mem, at, {0x31, 0x00, 0x90, 0x3e, 0x10, 0xed, 0x47, 0x3e, 0x00, 0xed, 0x39, 0x33, 0xed, 0x56,
                   0x3e, 0x07, 0xed, 0x39, 0x34});
    for (int port : {0x0e, 0x0c, 0x16, 0x14}) {
        emit(mem, at, {0x3e, (int)(3 + rnd(s) % 250), 0xed, 0x39, port});
        emit(mem, at, {0x3e, (int)(rnd(s) % 5 == 0 ? 1 : 0), 0xed, 0x39, port + 1});
    }
    emit(mem, at, {0x3e, 0x64, 0xed, 0x39, 0x00, 0x3e, 0x64, 0xed, 0x39, 0x01, 0x3e, 0x00, 0xed, 0x39, 0x02,
                   0x3e, 0x08, 0xed, 0x39, 0x04, 0x3e, 0x11, 0xed, 0x39, 0x10, 0xc3, 0x00, 0x01});
    at = 0x100;
    for (int block = 0; block < 60; block++) {
        uint64_t r = rnd(s);
        for (int k = (int)(r % 4); k > 0; k--)
            emit(mem, at, {k & 1 ? 0x04 : 0x00});                       // INC B / NOP
        if ((r >> 8) % 3 == 0) {
            const uint8_t *q = sets[(r >> 12) % (sizeof sets / sizeof sets[0])];
            emit(mem, at, {0x3e, q[1], 0xed, 0x39, q[0]});
        }
        if ((r >> 20) % 5 == 0)
            emit(mem, at, {0x3e, (int)(1 + (r >> 24) % 200), 0xed, 0x39, (r >> 32) & 1 ? 0x0e : 0x16});   // a reload
        emit(mem, at, {(r >> 36) % 6 == 0 ? 0xf3 : 0xfb});              // DI now and then: sleep ended without service
        emit(mem, at, {0xed, 0x76});
    }
    emit(mem, at, {0xc3, 0x00, 0x01});
}

// two units for the slots in one piece: a steps every slot (z180_set_reference 1), b takes them as shipped
struct bulk_pair {
    rmachine a, b;
    bulk_pair(uint64_t seed, int force)
    {
        a.rng = b.rng = seed * 2654435761ULL + 5;
        a.h = b.h = 1469598103934665603ULL;
        a.dcd = b.dcd = 1;
        a.sched = b.sched = true;
        a.by_time = b.by_time = (seed & 1) != 0;         // every other program's board keeps time, not steps
        a.force = b.force = force;
        a.next_event = b.next_event = 200;
        a.next_time = b.next_time = 2000;
        a.c = b.c = nullptr;
        cpu_bus ba = rbus(&a), bb = rbus(&b);
        a.c = z180_create(&ba, 6144000.0);
        b.c = z180_create(&bb, 6144000.0);
        seed_unset(*a.c->dev);
        core_copy(*b.c->dev, *a.c->dev);
        z180_set_reference(a.c, 1);
    }
    ~bulk_pair() { z180_destroy(a.c); z180_destroy(b.c); }
    // one z180_run of each; false, with why, when they differ
    bool run(uint64_t budget, char *why, size_t cap)
    {
        uint64_t ta = z180_run(a.c, budget), tb = z180_run(b.c, budget);
        if (ta == tb && a.c->cycles == b.c->cycles && a.c->steps == b.c->steps && a.c->pc == b.c->pc && a.h == b.h
                && a.dcd == b.dcd && a.next_event == b.next_event && a.next_time == b.next_time
                && core_same(*a.c->dev, *b.c->dev))
            return true;
        std::vector<uint8_t> sa, sb;
        size_t at = 0;
        core_state(*a.c->dev, sa);
        core_state(*b.c->dev, sb);
        while (at < sa.size() && sa[at] == sb[at])
            at++;
        std::snprintf(why, cap, "a budget of %llu: slot by slot %llu T to cycle %llu, step %llu; in one piece %llu T "
                      "to cycle %llu, step %llu; callbacks %s; state differs first at byte %d of %d",
                      (unsigned long long)budget, (unsigned long long)ta, (unsigned long long)a.c->cycles,
                      (unsigned long long)a.c->steps, (unsigned long long)tb, (unsigned long long)b.c->cycles,
                      (unsigned long long)b.c->steps, a.h == b.h ? "the same" : "DIFFER",
                      (int)(at < sa.size() ? at : -1), (int)sa.size());
        return false;
    }
};

void bulk_run()
{
    static const uint64_t fixed[] = {0, 1, 2, 3, 4, 31, 32, 33};
    char dsc[400], why[300];
    uint64_t runs = 0, bulk = 0, steps = 0, s = 0x5151;
    for (uint64_t seed = 1; seed <= 40; seed++) {
        bulk_pair p(seed, 0);
        sleeper_program(p.a.mem, seed);
        p.b.mem = p.a.mem;
        for (int k = 0; k < 4000; k++, runs++) {
            uint64_t r = rnd(s);
            uint64_t budget = r % 4 == 0 ? fixed[(r >> 8) % 8] : r % 4 == 1 ? 3072 : 1 + (r >> 8) % 6000;
            if (!p.run(budget, why, sizeof why)) {
                std::snprintf(dsc, sizeof dsc, "program %d, run %d, %s", (int)seed, k, why);
                report("bulk_run", false, dsc);
                return;
            }
        }
        bulk += z180_bulk_slots(p.b.c);
        steps += p.b.c->steps;
    }
    std::snprintf(dsc, sizeof dsc, "40 sleeping programs, %llu runs, %llu steps, %llu of them SLEEP slots taken in "
                  "one piece: as with every slot stepped after every run", (unsigned long long)runs,
                  (unsigned long long)steps, (unsigned long long)bulk);
    report("bulk_run", bulk > steps / 4 && bulk > 2000000, dsc);
}

// A unit asleep at an SLP with nothing requesting, for bulk_edges: built by running the first instruction of a
// memory full of SLPs.  set() then puts both units into the state a case asks for.
struct edge_pair : bulk_pair {
    std::vector<uint8_t> rest;                         // the sleeping state, to start every case from
    edge_pair() : bulk_pair(77, 1)
    {
        a.mem.assign(1 << 20, 0);
        for (size_t at = 0x100; at < 0x400;)
            emit(a.mem, at, {0xed, 0x76, 0x00});
        sleeper_vectors(a.mem);
        b.mem = a.mem;
        for (rmachine *m : {&a, &b}) {
            z180_device &d = *m->c->dev;
            d.m_PC.d = 0x100;
            d.m_SP.d = 0x9000;
            d.m_I = 0x10;
            d.m_IM = 1;
            d.m_itc = 0x07;
            d.m_dcntl = 0;
            m->by_time = false;
            m->next_event = ~(uint64_t)0 >> 1;
            z180_step(m->c);
        }
        core_state(*a.c->dev, rest);
    }
    void start(uint64_t cycles)
    {
        for (rmachine *m : {&a, &b}) {
            size_t at = 0;
            core_fields(*m->c->dev, [this, &at](void *q, size_t n) { std::memcpy(q, rest.data() + at, n); at += n; });
            m->c->cycles = cycles;
            m->c->steps = 1000;
            m->c->pc = 0x100;
            m->c->bulk = 0;
            m->rng = 4242 * 0x9E3779B97F4A7C15ULL;       // (a small seed's first draws are small: no gap at all)
            m->h = 1;
            m->dcd = 1;
            m->force = 1;
            m->by_time = false;
            m->next_event = m->next_time = ~(uint64_t)0 >> 1;
            m->b_seen = m->p_seen = m->ev_seen = false;
            m->injected = m->tx_seen = m->rx_asked = 0;
            m->pin_log = nullptr;
            for (int k = 0; k <= Z180_NMI; k++)
                z180_set_irq(m->c, k, 0);
            m->c->dev->m_nmi_pending = 0;
        }
    }
    // the case's own run, and then what follows it (an interrupt served, the next sleep)
    bool go(uint64_t budget, char *why, size_t cap) { return run(budget, why, cap) && run(60, why, cap) && run(150, why, cap); }
};

void bulk_edges()
{
    char name[200] = "", dsc[560], why[300];
    long cases = 0;
    uint64_t bulk = 0, by_kind[5] = {0, 0, 0, 0, 0};
    long injected = 0;
    bool ok = true;
    edge_pair p;
#define BOTH(stmt) for (rmachine *m : {&p.a, &p.b}) { z180_device &d = *m->c->dev; (void)d; stmt; }
#define NAME(...) std::snprintf(name, sizeof name, __VA_ARGS__)
#define CASE(budget) do { \
        ok = p.go(budget, why, sizeof why); \
        cases++; \
        bulk += z180_bulk_slots(p.b.c); \
        if (!ok) { std::snprintf(dsc, sizeof dsc, "%s: %s", name, why); report("bulk_edges", false, dsc); return; } \
    } while (0)
    // the timers: every prescaler value, both FRC parities, counters 0-3 on either PRT or both, TIE, IFF1
    for (int pre = 0; pre < 10; pre++)
        for (int frc = 0x80; frc <= 0x81; frc++)
            for (int which = 1; which <= 3; which++)
                for (int v0 = 0; v0 < 4; v0++)
                    for (int v1 = 0; v1 < (which == 3 ? 4 : 1); v1++)
                        for (int flags = 0; flags < 4; flags++)
                            for (uint64_t budget = 1; budget <= 150; budget += (budget < 70 ? 1 : 7)) {
                                p.start(50000);
                                BOTH(d.m_frc_prescale = (uint8_t)pre; d.m_frc = (uint8_t)frc;
                                     d.m_tcr = (uint8_t)((which & 1 ? Z180_TCR_TDE0 : 0) | (which & 2 ? Z180_TCR_TDE1 : 0)
                                                         | (flags & 1 ? Z180_TCR_TIE0 | Z180_TCR_TIE1 : 0));
                                     d.m_tmdr_value[0] = (uint16_t)(which == 2 ? 9 : v0);
                                     d.m_tmdr_value[1] = (uint16_t)(which == 2 ? v0 : which == 3 ? v1 : 9);
                                     d.m_rldr[0].w = 6; d.m_rldr[1].w = 4;
                                     d.m_IFF1 = d.m_IFF2 = (uint8_t)(flags >> 1));
                                NAME("prescaler %d, FRC %02X, PRTs %d at %d and %d, flags %d", pre, frc, which, v0, v1,
                                     flags);
                                CASE(budget);
                            }
    // the ASCI, either channel, at each rate it can be clocked at -- 16 T-states a tick and 10 ticks a bit; X1, a
    // tick a T-state; the BRG mode's time constant, 5 ticks a bit; the divide by 64 -- the next tick at several
    // phases, every count of ticks left in the bit (by 64: 1, 2, 3 and 10).  The bit that ends completes a byte: one
    // coming in (RIE: RDRF requests, and the bus is asked for the next) or one going out (TIE: the next leaves TDR,
    // and TDRE requests); IFF1 set and clear.  Each case starts with nothing requesting.  (Astra's reviews: a whole
    // frame from an idle line does not fit the budgets, so the byte is seeded one bit short -- the one in flight
    // before the next is written, or that write goes straight to the shift register and TDRE requests at once.)
    static const int offs[8] = {0, 1, 2, 3, 7, 15, 16, 17}, offs64[8] = {0, 1, 2, 3, 7, 33, 63, 64};
    long tx_done = 0, rx_done = 0, tx_woke = 0, rx_woke = 0;
    for (int ch = 0; ch < 2; ch++)
        for (int rate = 0; rate < 4; rate++)
            for (int oi = 0; oi < (rate == 1 ? 4 : 8); oi++)
                for (uint32_t left = 1; left <= (rate == 2 ? 5u : 10u); left += (rate == 3 && left == 3 ? 7 : 1))
                    for (int kind = 0; kind < 4; kind++)
                        for (uint64_t budget = 1; budget <= (rate == 1 ? 45u : rate == 3 ? 720u : 200u);
                             budget += (budget < 12 ? 1 : rate == 3 ? 13 : 7)) {
                            int off = (rate == 3 ? offs64 : offs)[oi];
                            p.start(50000);
                            BOTH(z180_asci &a = ch ? d.m_asci_1 : d.m_asci_0;
                                 a.cntlb_w((uint8_t)(rate == 3 ? 0x08 : 0x00));
                                 a.asext_w((uint8_t)(rate == 1 ? 0x10 : rate == 2 ? 0x08 : 0x00));
                                 if (rate == 2) { a.astcl_w(3); a.astch_w(0); }
                                 a.cntla_w((uint8_t)(kind & 1 ? 0x24 : 0x44));
                                 z180_asci_whitebox::seed_byte(a, kind & 1 ? 0 : 1, kind & 1 ? 1 : 0);
                                 if (kind & 1) a.tdr_w(0x5a);
                                 a.stat_w((uint8_t)(kind & 1 ? 0x01 : 0x08));
                                 z180_asci_whitebox::set_phase(a, 50000 + (uint64_t)off, left);
                                 d.m_IFF1 = d.m_IFF2 = (uint8_t)(kind >> 1));
                            NAME("ASCI%d at rate %d, its tick %d T-states on, %u ticks left, kind %d", ch, rate,
                                 off, left, kind);
                            if (!p.b.c->dev->drv_quiet()) {
                                std::snprintf(dsc, sizeof dsc, "%s: the case starts with a request", name);
                                report("bulk_edges", false, dsc);
                                return;
                            }
                            // the bound itself, exactly (with the pin's counts right, one slot more shows nowhere
                            // else: a bit that ends at the last slot's D is what stepping does too -- but its
                            // serial callbacks are calls into the board, which the board's consent excludes)
                            for (uint64_t at = 50000; at < 50006; at++) {
                                const z180_asci &q = ch ? p.b.c->dev->m_asci_1 : p.b.c->dev->m_asci_0;
                                uint64_t got = q.quiet_slots(at), want = z180_asci_whitebox::plain_quiet(q, at);
                                if (got != want) {
                                    std::snprintf(dsc, sizeof dsc, "%s: quiet_slots at %llu says %llu, counting the "
                                                  "catch-ups says %llu", name, (unsigned long long)at,
                                                  (unsigned long long)got, (unsigned long long)want);
                                    report("bulk_edges", false, dsc);
                                    return;
                                }
                            }
                            CASE(budget);
                            {                              // the byte completed, and its request ended the sleep
                                bool woke = p.b.c->dev->m_HALT != 2 || p.b.c->dev->m_PC.w.l != 0x100;
                                tx_done += (kind & 1) && p.b.tx_seen;
                                tx_woke += (kind & 1) && p.b.tx_seen && woke;
                                rx_done += !(kind & 1) && p.b.rx_asked;
                                rx_woke += !(kind & 1) && p.b.rx_asked && woke;
                            }
                        }
    // the board: an event at the boundary 1-6 steps on, scheduled by step count or by T-state (at each phase of a
    // slot's 3 T-states) -- /INT1 raised; the NMI raised (not a request the quiet check sees); /DCD0 pulled low
    // with RIE set (it shows only at the next catch-up, and requests a slot after that); /INT0 in IM 0, whose
    // acknowledge injects an SLP and lets the line go (a step that wakes and ends asleep again, the slots after it
    // taken in one piece) -- with IFF1 set and clear, the ASCI's baud clock running
    for (int what = 1; what <= 4; what++)
        for (int away = 1; away <= 6; away++)
            for (int clock = 0; clock < 4; clock++)              // 0: by step count; 1-3: by T-state, each phase
                for (uint64_t budget = 1; budget <= 60; budget++)
                    for (int iff = 0; iff < 2; iff++) {
                        p.start(50000);
                        BOTH(m->force = what; d.m_IFF1 = d.m_IFF2 = (uint8_t)iff;
                             if (what == 4) d.m_IM = 0;
                             if (clock) { m->by_time = true; m->next_time = 50000 + 3 * (uint64_t)(away - 1) - (uint64_t)(clock - 1); }
                             else m->next_event = 1000 + (uint64_t)away;
                             m->rng = (9000 + 131 * budget + 17 * (uint64_t)away + 3 * (uint64_t)clock + (uint64_t)iff)
                                      * 0x9E3779B97F4A7C15ULL;         // the gap after it, case by case
                             d.m_asci_0.cntlb_w(0x00); d.m_asci_0.cntla_w(0x44); d.m_asci_0.stat_w(0x08);
                             z180_asci_whitebox::set_phase(d.m_asci_0, 50000 + 7, 10));
                        NAME("a board event of kind %d, %d steps away, clock %d, IFF1 %d", what, away, clock, iff);
                        CASE(budget);
                        // the slots taken in one piece AFTER the event came -- but for /INT1, which is held
                        // and leaves no sleep after it: there the piece BEFORE it, which has to end at its boundary
                        if (p.b.ev_seen)
                            by_kind[what] += what == 1 ? p.b.bulk_at_ev : z180_bulk_slots(p.b.c) - p.b.bulk_at_ev;
                        injected += p.b.injected;
                    }
    // the pin's samples themselves (Astra's second review: the check inside the pin sees only the samples that
    // come): a call of four slots, the first stepped and three taken in one piece, asks the pin at the stepped
    // slot and at the piece's first and last, each with that slot's own counts; stepped, at all four
    {
        static const uint64_t every[8] = {1001, 50000, 1002, 50003, 1003, 50006, 1004, 50009};
        static const uint64_t piece[6] = {1001, 50000, 1002, 50003, 1004, 50009};
        std::vector<uint64_t> la, lb;
        p.start(50000);
        p.a.pin_log = &la;
        p.b.pin_log = &lb;
        NAME("the pin's samples over four slots");
        ok = p.run(12, why, sizeof why);
        p.a.pin_log = p.b.pin_log = nullptr;
        cases++;
        if (ok && (la != std::vector<uint64_t>(every, every + 8) || lb != std::vector<uint64_t>(piece, piece + 6))) {
            std::snprintf(why, sizeof why, "stepped, %d samples; in one piece, %d, the last at step %llu, cycle %llu "
                          "(want 4, and 3 with the last at step 1004, cycle 50009)", (int)la.size() / 2,
                          (int)lb.size() / 2, lb.size() >= 2 ? (unsigned long long)lb[lb.size() - 2] : 0ULL,
                          lb.size() >= 2 ? (unsigned long long)lb[lb.size() - 1] : 0ULL);
            ok = false;
        }
        if (!ok) { std::snprintf(dsc, sizeof dsc, "%s: %s", name, why); report("bulk_edges", false, dsc); return; }
    }
    // the 64-bit cycle count about to wrap: no piece is taken across it (ASCI0 on an external clock, its next
    // tick 4 T-states on: a catch-up that jumped the wrap would leave that tick where it was)
    for (uint64_t budget = 1; budget <= 90; budget++) {
        uint64_t t0 = ~(uint64_t)0 - 19 - budget % 3;
        p.start(t0);
        BOTH(d.m_asci_0.cntlb_w(0x07); z180_asci_whitebox::set_phase(d.m_asci_0, t0 + 4, 0));
        NAME("the cycle count %d T-states from its wrap", (int)(20 + budget % 3));
        CASE(budget);
    }
    // IOSTOP with the timers and the ASCI set to fire; HALT, not SLEEP, with DMA ready and without
    for (int pre = 0; pre < 10; pre++)
        for (uint64_t budget = 1; budget <= 400; budget += 3) {
            p.start(50000);
            BOTH(d.m_iocr |= Z180_IOCR_IOSTP; d.m_frc_prescale = (uint8_t)pre; d.m_tcr = Z180_TCR_TDE0 | Z180_TCR_TIE0;
                 d.m_tmdr_value[0] = 1; d.m_asci_0.cntlb_w(0x00); d.m_asci_0.cntla_w(0x44); d.m_asci_0.stat_w(0x08);
                 z180_asci_whitebox::set_phase(d.m_asci_0, 50000 + (uint64_t)pre, 2); d.m_IFF1 = d.m_IFF2 = 1);
            NAME("IOSTOP, prescaler %d", pre);
            CASE(budget);
        }
    for (uint64_t budget = 1; budget <= 60; budget++) {
        for (int dme = 0; dme < 2; dme++) {
            p.start(50000);
            BOTH(d.m_HALT = 1; d.m_dma_bcr[1].w = 20; d.m_dma_mar1.d = 0x2000; d.m_dma_iar1.d = 0x80;
                 d.m_dstat = (uint8_t)(dme ? Z180_DSTAT_DE1 | Z180_DSTAT_DME : 0); d.m_dcntl = Z180_DCNTL_DIM1;
                 d.m_iol |= Z180_DREQ1);
            NAME(dme ? "HALT with DMA" : "HALT without DMA");
            CASE(budget);
        }
    }
#undef CASE
#undef NAME
#undef BOTH
    std::snprintf(dsc, sizeof dsc, "%ld sleeping states set by hand, each bound swept across its edge (%llu SLEEP "
                  "slots taken in one piece; of them before a board event raised /INT1 %llu, after one had raised the "
                  "NMI %llu, changed /DCD0 %llu, injected an SLP %llu, %ld of those injected; a byte left in %ld cases "
                  "and its request "
                  "ended the sleep in %ld, one arrived in %ld and %ld): as with every slot stepped, then and after",
                  cases, (unsigned long long)bulk, (unsigned long long)by_kind[1], (unsigned long long)by_kind[2],
                  (unsigned long long)by_kind[3], (unsigned long long)by_kind[4], injected, tx_done, tx_woke, rx_done,
                  rx_woke);
    report("bulk_edges", ok && bulk > 1000000 && by_kind[1] && by_kind[2] && by_kind[3] && by_kind[4] && injected > 100
           && tx_woke > 1000 && rx_woke > 1000, dsc);
}

}  // namespace

int main()
{
    char dsc[200];
    int level = dma1_transfers(Z180_DCNTL_DIM1);          // level sense, I/O -> memory
    int edge = dma1_transfers(Z180_DCNTL_DMS1);           // edge sense, memory -> I/O
    std::snprintf(dsc, sizeof dsc, "level sense (DIM1 = 1): %d transfers in 4 steps (want 4); edge sense (DIM1 = 0): "
                  "%d (want 1)", level, edge);
    report("dma1_level", level == 4 && edge == 1, dsc);
    fast_timers();
    fast_accept();
    fast_asci();
    fast_steps();
    bulk_run();
    bulk_edges();
    std::printf("%s\n", failures ? "FAILED" : "all passed");
    return failures ? 1 : 0;
}
