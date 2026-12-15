# src/csrc/cpu: the CPU cores behind the emulated boards

A board (the Braille Lite's `../blazie/bl_board.c`, later the Accent-PC's) runs its processor only through `cpu.h`.
The cores never know which board they are in.

| File | What it is for |
|---|---|
| `cpu.h` | The interface every core implements: create, step/run, interrupts, cycle and step counts, registers. MIT. |
| `CONTRACT.md` | What a step is, when interrupts are sampled, what HALT, SLP and EI do, and how a core is accepted. Read it before touching a core. |
| `z180_legacy.c` | The Z180 on z180emu (GPL-2.0+), legacy path only: reproduces today's timing so the current goldens hold. It is retired once the MAME core is accepted. |
| `mame_z180/` | MAME's Z180 instruction core, **copied unchanged** (BSD-3-Clause), with `PINNED.txt` (the upstream revision and exactly which files) and the licence text. Never edited in place. |
| `extract_z180_machine.py` | Generates `z180_mame_machine.cpp` from MAME's `z180.cpp`: exact upstream line ranges, each anchored, with every change named and marked `CHANGED`. Re-run it against a MAME checkout to update. |
| `z180_mame_machine.cpp` | **Generated; do not edit.** MAME's machine-level Z180 code: the internal registers (Z8S180's included), the MMU, DMA, the timers, the interrupt check, reset. |
| `z180_mame.hpp` | Our class around MAME's code: the member names it expects (from MAME's `z180.h`), the flag tables as members, and small stand-ins for the MAME framework (the bus, the daisy chain, logging). The class is the Z8S180. |
| `z180_mame.cpp` | **Our step driver** (the contract's phases A-G, following MAME's `execute_run`) and the `cpu.h` functions with C linkage. It includes `z180_mame_machine.cpp`: build this file, never the generated one alone. The header comment lists every deliberate difference from MAME. |
| `z180_trap.hpp` | Which prefixed opcodes the Z180 defines, from the manual's op code maps; every other one TRAPs. Ours; it decides, not MAME's tables. |
| `z180_asci.hpp`, `z180_asci.cpp` | Our own byte-level serial ports (ASCI 0 and 1) with MAME's register method names, and the CSI/O with an external clock (`z180_csio_clock`: the far end clocks each byte). Divisors from the chip's registers, `/DCD0`, the interrupts as levels. |
| `test_z180_whitebox.cpp` | Tests of the Z180 core that `cpu.h` cannot drive, with the core's state set directly (it includes `z180_mame.cpp`): `dma1_level`, and the step driver's quick paths against the code they stand for (`fast_timers`, `fast_accept`, `fast_asci`, and `fast_steps`: random programs on two units, one on MAME's own routines, compared after every step), and `z180_run`'s SLEEP slots in one piece against every slot stepped (`bulk_run`: sleeping programs and calls of every size; `bulk_edges`: each bound swept across its edge). In run_tests and the Linux gate; their controls are in `contract_controls.py`. |
| `test_z180_zex.c` | Runs a CP/M instruction exerciser (zexdoc/zexall, not in the repo) on either core. |
| `mame_i8085/` | Where MAME's 8085 comes from: `PINNED.txt` (the upstream revision, the files' hashes) and the licence text (BSD-3-Clause; Juergen Buchmueller, Roberto Fresca, Grull Osgo). Nothing of it is copied unchanged. |
| `extract_i8085_machine.py` | Generates `i8085_mame_machine.cpp` from MAME's `i8085.cpp` (pinned by revision and sha256): exact line ranges, each anchored, every change named and marked `CHANGED`. |
| `i8085_mame_machine.cpp` | **Generated; do not edit.** MAME's 8085: the tables, reset, the input lines, the interrupt check (acceptance 12 T, Intel's; INTR only accepted, its instruction injected at E), RIM/SIM, every instruction. |
| `i8085_mame.hpp` | Our class around it: the member names MAME's code expects (from `i8085.h`) and small stand-ins for the framework (the bus, the INTR acknowledge, SID/SOD). |
| `i8085_mame.cpp` | **Our step driver** (the contract's phases for the 8085) and the `cpu.h` functions. It includes `i8085_mame_machine.cpp`. The header comment lists every deliberate difference from MAME. |
| `test_i8085_contract.c` | CONTRACT.md's clauses on the 8085 core, one test each (TRAP, the RSTs, INTR's injected instructions, EI, HALT, RIM/SIM, SID/SOD, reset, two instances), T-states from Intel's manual. |
| `i8085_controls.py` | Its must-fail controls: each rule undone in a scratch copy, exactly its tests must fail (the runner guard is `contract_controls.py`'s). |
| `test_i8085_cpm.c` | Runs a CP/M 8080/8085 test program (TST8080, 8080PRE, 8080EXM, CPUTEST; GPL, not in the repo) on the 8085 core. |
| `mame_nec/` | Where MAME's NEC core (the V40, the Speak-Out's CPU) comes from: `PINNED.txt` (the upstream revision, each file's hash) and the licence text (BSD-3-Clause; Bryan McPhail). Nothing of it is copied unchanged. |
| `extract_v40_machine.py` | Generates `v40_mame_machine.cpp` from eight files of MAME's `src/devices/cpu/nec/` (pinned by revision and sha256): exact line ranges, each anchored, every change named and marked `CHANGED`. |
| `v40_mame_machine.cpp` | **Generated; do not edit.** MAME's V20/V40 instruction set: the class's members, fetch and the prefetch queue, the instruction table, reset, interrupts, every instruction. No 8080 mode, no V33 map, no on-chip peripherals. |
| `v40_mame.hpp` | The shim MAME's NEC code compiles against: the bus (8-bit, 20-bit addresses), I/O, the interrupt acknowledge, `logerror`. |
| `v40_mame.cpp` | **Our step driver** (the contract's phases for the V40: one REP iteration per step, NEC's interrupt deferrals and HALT release, the undefined-opcode count) and the `cpu.h` functions. It includes `v40_mame_machine.cpp`. The header comment lists every deliberate difference from MAME. |
| `test_v40_contract.c` | CONTRACT.md 12's clauses on the V40 core, one test each (28). |
| `v40_controls.py` | Its must-fail controls: each rule undone in a scratch copy, exactly its tests must fail (28). |
| `trace_i8085.py` | The 8085 core against the Python one (`src/hosts/i8085.py`) on the Accent-PC firmware's boot: per-step registers at the boundary, the first differences by class. |
| `mame_i86/` | Where MAME's 8086 comes from: `PINNED.txt` (the upstream revision, the files' hashes) and the licence text (BSD-3-Clause; Carl). Nothing of it is copied unchanged. |
| `extract_i86_machine.py` | Generates `i86_mame_machine.cpp` from MAME's `i86.cpp` and `i86inline.h` (pinned by revision and sha256): exact line ranges, each anchored, every change named and marked `CHANGED`. |
| `i86_mame_machine.cpp` | **Generated; do not edit.** MAME's 8086: the inline helpers, the cycle tables, reset, an interrupt's entry (with the INT seam), the input lines, execute_run's own opcodes and every other instruction. |
| `i86_mame.hpp` | Our class around it: one class with the member names MAME's code expects (from `i86.h`) and small stand-ins for the framework (the bus, the INTA vector, no coprocessor, no wait states). |
| `i86_mame.cpp` | **Our step driver** (the contract's phases, following execute_run) and the `cpu.h` functions (`i86_*`, with `i86_regs_set`, `i86_next_pc` and `i86_aliased` for a host that stands in for DOS). It includes `i86_mame_machine.cpp`. The header comment lists every deliberate difference from MAME. |
| `test_i86_contract.c` | CONTRACT.md's clauses on the 8086 core, one test each (42): reset, INTR and its vector, the shadows, NMI, INT n/IRET, the INT seam, HLT, WAIT (3 + 5n, interrupted; the prefixed WAIT's reproducer), prefixes, REP, the trap flag, the alias counter, T-states (Intel's 8086 rows, even and odd addresses; LOOPNE, TEST r/m,imm), IMUL's and MUL's CF/OF, I/O, FLAGS, forward progress. |
| `i86_controls.py` | Its must-fail controls (75): each rule undone in a scratch copy, exactly its tests must fail. |
| `compare_i86_accent.py` | The Accent-mini (`src/hosts/accent.py`) on the MAME 8086 against Unicorn: scripted scenarios; write values and times, audio, registers, FLAGS (by its stated policy), host log, INIT memory and snapshots must all match (with must-fail controls). |
| `census_i86_accent.py` | Which x86 SPKEMS.DVC needs: every block it runs under Unicorn, disassembled (needs capstone). |
| `fake6502/` | Where the 6502's instructions come from: `PINNED.txt` (Fake6502 v1.1, Mike Chambers, public domain; the copy EchoTalk vendors, its revision and hash) and EchoTalk's licence text. Nothing of it is copied unchanged. |
| `extract_6502_machine.py` | Generates `m6502_fake_machine.c` from the pinned `fake6502.c`: exact line ranges, each anchored, the CPU's state moved into the core, every change named and marked `CHANGED`. |
| `m6502_fake_machine.c` | **Generated; do not edit.** Fake6502's flag macros, stack helpers, addressing modes, every instruction and its tables. |
| `m6502.c` | **Our step driver** for the 6502 (CONTRACT.md 13: the poll after CLI/SEI/PLP, NMI an edge, IRQ a level) and the `cpu.h` functions; counts decimal-mode arithmetic and undocumented opcodes. It includes `m6502_fake_machine.c`. |
| `test_m6502_contract.c` | CONTRACT.md 13's clauses on the 6502 core, one test each (17). |
| `m6502_controls.py` | Its must-fail controls (10): each rule undone in a scratch copy, exactly its tests must fail. |
| `mame_m6809/` | Where MAME's 6809 comes from: `PINNED.txt` (the upstream revision, each file's hash, how the instructions' state machine is generated and that output's hash) and the licence text (BSD-3-Clause; Nathan Woods, Olivier Galibert). Nothing of it is copied unchanged. |
| `extract_m6809_machine.py` | Generates `m6809_mame_machine.cpp` from six files of MAME's `src/devices/cpu/m6809/` (pinned by revision and sha256). MAME's 6809 is itself generated, so the script runs MAME's own pinned generator (`m6809make.py`) on the pinned `m6809.lst`, checks the sha256 of what it prints, and adds exact line ranges of the other files, each anchored, every change named and marked `CHANGED`. |
| `m6809_mame_machine.cpp` | **Generated; do not edit.** MAME's 6809: the class's members, the inline functions, reset, the input lines, and the instructions as a cycle-by-cycle state machine with the interrupt entries, SYNC and CWAI inside it. |
| `m6809_mame.hpp` | The shim MAME's 6809 code compiles against: the bus (16-bit addresses, memory only), the unconnected outputs, and the step driver's state. |
| `m6809_mame.cpp` | **Our step driver** (CONTRACT.md 14: a whole instruction a step, its page prefix included; one-cycle slots in SYNC and CWAI; the step limit) and the `cpu.h` functions (`m6809_*`, with `m6809_regs_set` and `m6809_next_pc` for a host that calls into its program); counts the opcodes Motorola leaves unused. It includes `m6809_mame_machine.cpp`. The header comment lists every deliberate difference from MAME. |
| `test_m6809_contract.c` | CONTRACT.md 14's clauses on the 6809 core, one test each (29), every program hand-assembled in the test, the cycles Motorola's (the MC6809 data sheet). |
| `m6809_controls.py` | Its must-fail controls (53): each rule undone in a scratch copy, exactly its tests must fail. |
| `mame_z80/` | Where MAME's Z80 comes from: `PINNED.txt` (the two upstream revisions, each file's hash, how the instructions' loop is generated and that output's hash, and the one upstream file that is NOT taken, `z80.inc`, which has no licence header) and the licence text (BSD-3-Clause; Juergen Buchmueller, Andrei I. Holub). Nothing of it is copied unchanged. |
| `extract_z80_machine.py` | Generates `z80_mame_machine.cpp` from four files of MAME's `src/devices/cpu/z80/` (pinned by revision and sha256) and, for the short register and flag names alone, the BSD-3-Clause `z80.cpp` of 2024 that last held them. MAME's Z80 is itself generated, so the script runs MAME's own pinned generator (`z80make.py`) on the pinned `z80.lst`, checks the sha256 of the file it writes, and adds exact line ranges of `z80.cpp` and `z80.h`, each anchored, every change named and marked `CHANGED`. It refuses a folder that holds `z80.inc`. |
| `z80_mame_machine.cpp` | **Generated; do not edit.** MAME's Z80: the short names the instructions are written in, the class's members, the flag and ALU helpers, the power-on values, reset, the input lines, and `execute_run`'s loop -- the fetch, the interrupt acceptances and every instruction, step by step. |
| `z80_mame.hpp` | The shim MAME's Z80 code compiles against: the bus (16-bit addresses; ports with their 16 bits), the interrupt acknowledge, the unconnected outputs and the step driver's state. |
| `z80_mame.cpp` | **Our step driver** (CONTRACT.md 15: a whole instruction a step, its prefixes included; one acceptance, then the boundary, then the instruction; 4-T HALT slots; the step limit) and the `cpu.h` functions (`z80_*`, with `z80_regs_set` and `z80_next_pc` for a host that calls into its program). It includes `z80_mame_machine.cpp`. The header comment lists every deliberate difference from MAME. |
| `test_z80_contract.c` | CONTRACT.md 15's clauses on the Z80 core, one test each (27), every program hand-assembled in the test, the T-states Zilog's (the Z80 CPU User Manual). |
| `z80_controls.py` | Its must-fail controls (47): each rule undone in a scratch copy, exactly its tests must fail. With `--zex <folder>`: the exercisers' controls (a documented result undone, which zexdoc and zexall must both report; bits 3 and 5 of F, which zexall alone must). |
| `test_z80_zex.c` | Runs a CP/M Z80 instruction exerciser (zexdoc/zexall, not in the repo) on the Z80 core and judges it: exit 0 only when every group printed OK and the program ended at the warm boot. `--only <text>` runs the groups so named. |

Built by `../blazie/build_board.py` (the Braille Lite board on the MAME core: `bl_live_mame.exe`,
`test_bl_board_mame.exe`, beside the legacy ones) and `../../../build_linux.sh` (`test_bl_board_mame`). Gated in
`nvda/tools/run_tests.py`: the spoken values of both goldens (`bns_equiv.py --values-only`; times are not
compared, they legitimately differ), a must-fail control with one value flipped, and two units in one process.

**The step driver's quick paths.** Measured on the Braille Lite's firmware, nine steps in ten are SLEEP slots (the
unit waits asleep for its 100 ms timer tick and for the chip's request), and every step, asleep or not, ran MAME's
timer loop once per T-state and its whole interrupt check. The driver now clocks the timers an FRC tick at a time
(`drv_clock`) and skips the interrupt check when nothing could be taken or latched (`drv_quiet`); the ASCI's
per-step early exit and request level are in its header, and its sampling divide is a shift. MAME's own routines
stay in the core as the reference: `z180_set_reference(c, 1)` runs them instead, and three checks hold the quick
paths to them state for state: `test_z180_whitebox.cpp`'s `fast_*` (random states and random programs),
`../blazie/test_bl_steps.c` (the firmware on two units, one each way, compared after every single step: the
voice's own way into speech-box mode and its lines, English and Spanish, and the firmware's double-speed switch,
with two must-fail controls in run_tests and the Linux gate), and `contract_controls.py` (each
quick path made wrong in a scratch copy). On `z180_step` every step is still taken.

**SLEEP slots in one piece.** With the quick paths a slot still cost a whole step, and from the start of an
utterance to its first sound a letter is some 800,000 of them. `z180_run` now takes a run of SLEEP slots as one piece
of work where it can prove the result is what each slot stepped would leave (`bulk_slots` in `z180_mame.cpp`;
the rules are CONTRACT.md 2): bounded by the budget, by the timers (no PRT may reach its reload inside), by the ASCI
(no bit time may end inside) and by the board, which says through the new `cpu_bus.idle` how many coming boundaries
would do nothing (`../blazie/bl_board.c`: until the next scheduled key or the stand-in chip's next request; never
at double speed, with a clock controller or at the reset vector). `z180_step` is unchanged, a board without `idle`
is stepped slot by slot, and `z180_set_reference(c, 1)` steps every slot: the reference for `bulk_run` and
`bulk_edges` in `test_z180_whitebox.cpp` and for `../blazie/test_bl_steps.c`'s `sliced` (CONTRACT.md 10 lists what
each covers, their controls, and what is not covered).
The 0.7 shipping libraries use MAME. Legacy outputs are development references only.

MAME's 8085 (the Accent-PC's CPU, to replace `src/hosts/i8085.py`) is built the same way: `test_i8085_contract.exe`
by `build_board.py`, `test_i8085_contract` by `build_linux.sh`, both gated. The Accent-PC
board in `../accentpc/` uses it by default.

MAME's 8086 (the Accent-mini's PC, to replace Unicorn under `src/hosts/accent.py`) likewise: `test_i86_contract.exe`
and `x64/`, `x86/pc86.dll` (`../pc86`) by `build_board.py`, `test_i86_contract` and `libpc86.so` by `build_linux.sh`.
Gated: the contract tests, `compare_i86_accent.py --quick` with its twelve controls (one value flipped; one write
time, one PCM sample, one register, one log line, one memory byte outside and one inside the allow-list, the MAME
snapshot's registers perturbed; FLAGS: IF flipped, CF flipped, a masked bit changed, the snapshot's IF flipped), and
driver_sim on the built add-on. MAME is the default; Unicorn is not packaged.

Licences: `cpu.h`, `CONTRACT.md` and our own files are MIT. A build containing `z180_legacy.c` is GPL (z180emu). A
build using only the MAME core is MIT plus MAME's BSD-3 notice.

## The MAME core against the legacy one (first comparison, 2026-09-29)

- The instruction exercisers: zexdoc's and zexall's first 50 groups give the same result on both cores, CRCs
  included. Then the legacy core TRAPs on an undefined opcode (z180emu added the Z180's TRAP; zexall's
  `ld <bcdexya>` runs DD/FD before non-HL instructions); MAME's core has none, runs the unprefixed instruction, and
  finishes (zexdoc: every group OK).
- The Braille Lite (`nvda/tools/bns_equiv.py`): the same SSI-263 writes, every value identical (English 3,709,
  Spanish 3,597). The times differ:
  - phonemes inside an utterance: within 11 microseconds;
  - utterance starts: up to 2.7 ms. That's the serial port: back-to-back bytes took 12 bit times on the legacy
    core, 10 here, as on the chip;
  - one start-up wait: 34 ms (English) and 60 ms (Spanish). The CPU sleeps until the 100 ms PRT0 tick, and on the
    legacy core the timers fall behind board time at each SLP. That's its slice-ending quirk (CONTRACT.md 3),
    measured at 335,299 cycles at that wake.
  - The unit's XON/XOFF stream differs with those times.
- Two units in one process (`../blazie/test_bl_board.c` built with `BL_Z180_MAME`): identical alone and interleaved.
- TRAP (after Astra, Reply 92): the MAME core now TRAPs every opcode the Z180's op code maps leave undefined
  (`z180_trap.hpp`, from the manual's Tables 48-50), with ITC.TRAP/UFO and the stacked PC as the manual says.
- Known limits of the MAME core: MAME's wait states (DCNTL, charged on every access; the legacy core
  charged them only in DMA).

## The MAME 8085 against the Python core (first comparison, 2026-09-29)

- The CP/M test programs (`test_i8085_cpm.c`; not in the repo): TST8080 ("CPU IS OPERATIONAL") and 8080PRE pass.
  8080EXM: 2 of 25 groups pass; CPUTEST stops at its test 000Bh (INR B: F = 00h, "should contain 02h"). Both
  check PSW bits 1, 3 and 5, which Intel leaves undefined on the 8085 (the PUSH PSW listing's "X") and an 8080
  holds at 1, 0, 0; MAME keeps its undocumented V and K flags there. A scratch run with PUSH PSW forced to the
  8080's bits (not a change to the core): 8080EXM 23 of 25, the two left being `aluop` (the 8085's ANA sets AC,
  Intel's ANA listing), and CPUTEST reports no error before it waits for console input.
- The Accent-PC firmware (`trace_i8085.py`, both cores in lockstep on a stub board, 400,000 instructions of boot
  and "Hello."): the same 312 SSI-263 writes at the same instructions, the same interrupts (TRAP 55, RST 6.5 14),
  the same T-states for every instruction and acceptance (12), and the same registers except PSW bits 1/3/5 from
  the reset value on. `--control` (an 11-T acceptance) must be reported, and is. With `--trap-after-ei 1` (a
  TRAP raised right after an EI) the cores part: the MAME core takes TRAP at once (CONTRACT.md 5), the Python
  core runs the next instruction first.

## The MAME V40 against Unicorn (first comparison, 2026-09-30)

The Speak-Out on the board in `../speakout/`, against today's Unicorn host, same chip model, same scenario (the
greeting, six sentences spoken to their end, one cut by ^X): `nvda/tools/speakout_core_compare.py`.

- Steps coupled to chip time as Unicorn's instructions (`mame-steps`): all 4,268 SSI-263 writes identical, values
  and times. One counting difference had to be matched first: Unicorn counts a REP string instruction that ends by
  its count as n + 1 instructions (the exit test is one more), this core as n steps (`so_run_steps_unicorn`, tested
  against Unicorn's own counts). **This is the migration candidate** for replacing Unicorn under the existing host
  (Astra, Reply 103): the host's scheduling stays what it is, and only the CPU changes.
- Clocks at 8 MHz (`mame`), **experimental**: every speech frame of every utterance identical (the cut one up to the
  cut). The firmware writes more idle frames (PA at rate F) while its rules work, and the times move: an utterance's
  first phoneme lands about twice as late after the text is sent (e.g. 74 against 34.5 ms, 160 against 69.5 ms), and
  phonemes inside long utterances lag their first by up to 65 ms more than on Unicorn; the greeting gains 6 idle
  frames inside it.
- MAME charges this firmware 12.7 clocks per instruction on average (the V20's clock counts and its prefetch), so
  Unicorn's 1.5 million instructions a second match a 19.1 MHz V40 on this workload, where the times fall within a
  few ms of Unicorn's. That ratio is this workload's, not a conversion constant, and neither 8 MHz nor 19.1 MHz is
  this board's clock: 8 MHz is the uPD70208-8's speed grade, not a measurement; the unit's oscillator is not read,
  and the V40 may divide it to get its CPU clock.
- **What the identical frames do not show** (withdrawn, after Astra, Reply 103: an earlier draft read this comparison
  as "the clock is the open quantity, not the CPU"). Matching this firmware's speech frames leaves the CPU's
  semantics, its interrupt timing and the host's scheduling each open; four interrupt rules of the V40 were wrong in
  this core while the frames matched (next).
- No undefined opcode was executed.

## NEC's interrupt rules on the V40 (after Astra, Reply 103; 2026-09-30)

NEC's 1990 16-bit V-Series Data Book (the uPD70208 section, printed p.34, PDF p.159) and Instruction Manual
U11301EJ5V0UMJ1 (printed pp.80, 98, 118) corrected four behaviours and added two deferrals MAME lacks (CONTRACT.md 12):
EI delays INT, not NMI, through the next instruction; a move FROM a segment register, POP DS0/DS1 and a completed POLL
defer NMI and INT like MOV/POP SS; an INT with IE = 0 releases HALT without an acknowledge, execution resuming after
the HLT and the INT waiting for IE. Astra's four probes (`v40_manual_probe.c`) now pass on the core; each rule has its
test and its must-fail control (`v40_controls.py`).

What they change on the Speak-Out (`speakout_core_compare.py`, the same scenario; which rules the firmware reaches was
counted with a scratch-instrumented build, not in the tree):
- The firmware executes EI 1.86 million times, MOV r/m,sreg 8, POP DS1 931,415, POP DS0 2,949 (`mame-steps`), and
  never HLT, POLL or BUSLOCK: the HALT release and the POLL deferral are never reached.
- An interrupt was pending right after an EI 102 times (`mame-steps`), after nothing else the new rules cover. Each is
  a slice edge: the host offers the chip's or the serial request at a slice's start when IE is set, and the slice
  before ended on an EI. Unicorn (and the old core) vectored before the next instruction; the corrected core runs it
  first. `mame-steps`: every one of the 4,268 writes still identical to Unicorn's, values and times; the clock total
  moved by 4 (451,891,320 to 451,891,324).
- `mame` at 8 MHz: 31 deferrals after EI and 1 after POP DS1 changed the run from utterance 1 on: 4,532 writes against
  4,552, 794 acceptances against 798, every speech frame still identical to Unicorn's; the idle frames written with
  utterances 2, 3 and 6 changed (19, 28, 41 against 18, 27, 47; still none inside an utterance) and speech phonemes
  moved by -9.6 to +4.4 ms. The coupling's times were already not the chip's (above).

## The MAME 8086 against Unicorn (first comparison, 2026-09-30)

- **Which CPU.** An instruction census of SPKEMS.DVC under Unicorn (a block hook, every distinct block disassembled;
  INIT, boot, eight texts with numbers and punctuation, rate/pitch/volume/voice commands, a cancel mid-sentence:
  3,761 distinct blocks, 5,471 chip writes, some 180 million instructions) found 48 mnemonics, all 8086: no 0Fh,
  60h-6Fh, C0h/C1h, C8h/C9h, no operand-size, address-size, FS or GS prefix; the only prefixes CS:, ES: and REP.
  PUSHF/POPF only save and restore IF around critical sections (no CPU-type test). So MAME's `i8086` (the 8088 is
  the same code on a narrower bus): the lowest core, and the PC the card was sold for. The core counts every opcode
  whose meaning differs on the 80186 and later (`i86_aliased`) and `pc86.py` stops on one: none in 625 million steps
  of `compare_i86_accent.py`.
- **The writes** (`compare_i86_accent.py`, full run): INIT 17, the demo dialogue 13,317, settings 2,823, seeded
  cancels 1,447, the add-on's snapshot path 687 -- every value AND every time identical, the audio identical, the
  registers and the host's log identical; INIT's snapshots (registers, chip writes, card and EMS state) identical;
  64- and 32-bit Python. Memory after INIT differs in 4 bytes: FLAGS images on the stack, bits 12-15 set on the
  8086 (F2h) and clear on Unicorn (02h, a 386 in real mode) -- never read back as data. Every one of these is the
  tool's pass/fail predicate (Astra, Reply 104: it used to fail only on write values): values, times, audio,
  registers, host log per scenario, INIT's snapshots, and memory after INIT byte for byte except an explicit
  allow-list of those 4 addresses, each still required to be a FLAGS image's byte (Unicorn's high nibble 0, MAME's
  F, the low nibble equal). The registers are accent.py's `regs()`; FLAGS is compared on its own line by an
  explicit policy (Astra, Reply 106; `FLAGS_POLICY` in the tool): sampled at every software interrupt the driver
  raises (at the host's seam, before the host acts), every OUT and the end -- 323,705 samples in the full run, 133,112
  of them in the demo dialogue -- bits 0-11 must be equal (IF, DF, TF, the fixed bits, and the arithmetic flags: none
  has differed anywhere, so no undefined flag is masked), and bits 12-15 are masked but must be exactly 0h on
  Unicorn (a 386 in real mode) and Fh on MAME (the 8086) at every sample. The INIT snapshots' FLAGS likewise.
- **Timing, classified.** Both CPUs are driven the host's way, `cpu_ips` (5 million) instructions per second of chip
  time in slices, so a write's time can move only where the two count instructions differently and a slice ends in
  between. The known cases: (1) a REP string instruction with CX = n: Unicorn counts n + 1 (a last pass that finds
  CX = 0), MAME n. The driver's only REP is the REPE CMPSB of its EMS check, inside INIT's single unsliced call: no
  effect. (2) LOCK is its own step on MAME (unused by the driver). None occurred.
- **The coupling is a compatibility policy, not a clock** (Astra, Reply 104). The host is a virtual PC running the
  DOS driver, not a model of one particular physical PC; 5 million instructions a second is the setting Unicorn's
  host has always used, kept so that changing the CPU does not also change the scheduler. The core counts T-states
  beside it (`i86_cycles`, Intel's counts: CONTRACT.md 4) and steps (`i86_steps`), separately; the host reads only
  the steps, so the clock corrections move no write. The workload's 14-15 T-states an instruction do not make the
  policy a real 74 MHz 8086, and a 4.77 MHz PC's rate is not the policy either. Clock-based board timing is future
  work, a decision for Tomi and Astra, not made here.
- **complete_fuzz on the MAME core** (`COMPLETE_FUZZ_SYNTH=accent`, SIM_SPEED=10) reports 1-4 incomplete utterances
  per 150 steps where Unicorn reports none. Not the CPU: the driver's calls recorded from such a run and replayed on
  both CPUs give the live run's 29,518 writes exactly, on either; Unicorn slowed by 25% (a sleep after each run/say)
  fails the same way; with the fuzz's 0.5 s wait after "done" made 1.5 s, the MAME core passes every seed. The
  utterances finish, later than the check looks: `pc86.dll` is about 1.2 times slower than Unicorn's JIT on this
  driver, and the fuzz's margin is host-speed dependent. Not gated on the MAME core for that reason.
- **Clock counts from Intel's manual** (Astra, Reply 104; CONTRACT.md 4, each a named change with its control):
  INT n 51, INT 3 52, INTO 53, IRET 24 (MAME 0, 2, 2, 44), the same when the host intercepts one (the omitted
  handler's time is not modelled); INTR 61, NMI 50, the trap 50 (MAME 0); the divide error's entry 51 (a model);
  REP string forms 9 + n a repetition (MAME 2 + the plain instruction a pass); NOP 3, LOCK 2, ESC per the table;
  4 more per word transfer at an odd address. Every step now costs at least 2 T, so `i86_run` always returns:
  Astra's probe (an INT 21h vectored at itself, 0 T a step on MAME's counts) looped `i86_run(cpu, 1)` for ever.
  After the corrections the comparison is unchanged: every write identical in value and time, as the host counts
  steps.
- **One CPU, the 8086's rows** (Astra, Reply 106; CONTRACT.md 4): MAME's stack, word-port, LDS/LES and word MUL/DIV
  rows (the 8088's 4 a word transfer built in) and its returns (neither CPU's) are Intel's 8086 figures, the odd-
  address 4 added once per actual transfer; WAIT is 3 + 5n (entry 3, a 5-T recheck a step); the trap stays 50, the
  sources' disagreement (51 in AP-67) recorded, not resolved. After these too, every write is identical in value and
  time on 64- and 32-bit Python.
- **Reply 110** (CONTRACT.md 4): IMUL's CF and OF, byte and word, now Intel's (set when the signed product does not
  fit the source's width; MAME tested AH/DX nonzero, MUL's rule); LOOPNE taken 19, TEST r,imm 5 and m,imm 11 + EA
  (TEST AL/AX,imm keeps its 4). None of these is in the census above (no IMUL, TEST, LOOPNE or WAIT among its 48
  mnemonics), which is why 323,705 FLAGS samples never showed IMUL's divergence; every write is still identical in
  value and time. A prefixed WAIT restarts at its WAIT byte without the prefix: recorded by a reproducer
  (`wait_prefixed`), not changed.
- **Known limits (MAME's, kept):** MUL/DIV are one figure (Intel's lowest), and the undefined flags are MAME's.

The 6502 (the Apple II's, for the Mockingboard in `../mockingboard/`) is plain C: `test_m6502_contract` and its
controls build with gcc alone (`m6502_controls.py`).

MAME's 6809 is built as the 8085: `test_m6809_contract.exe` by `build_board.py`, `test_m6809_contract` by
`build_linux.sh`, both gated, and `m6809_controls.py` in `nvda/tools/run_tests.py` (a control: `--quick` leaves it
out). The Super Voice host (`../supervoice/`) runs on it; no library carries it yet: a build that does must ship
`mame_m6809/LICENSE-BSD-3-Clause.txt` with it, as the 8085's notice is shipped.

MAME's Z80 is built as the 6809: `test_z80_contract.exe` and `test_z80_zex.exe` by `build_board.py`,
`test_z80_contract` and `test_z80_zex` by `build_linux.sh`; the contract tests gated on both, `z80_controls.py` in
`nvda/tools/run_tests.py` (a control: `--quick` leaves it out). No board or library uses it yet: a build that does
must ship `mame_z80/LICENSE-BSD-3-Clause.txt` with it.

## The MAME Z80 on the instruction exercisers (2026-11-20)

zexdoc.com and zexall.com (Frank Cringle's CP/M exercisers, GPL: test inputs, not in the repository; 8,704 bytes
each, the same bytes from two public mirrors: sha256
`34923a7ed82285d3038b2d54bd64899e12173eebb61f9d07b4fc72e78af2ae8f` and
`6e2da55147a04f28d303d5da6a1e6b771557ac244653590a0f24a2d39c8537e8`) on `test_z80_zex.c`'s minimal CP/M:

- zexdoc (the documented flags): 67 of 67 groups OK, ending at the warm boot; 46,735,197,020 T-states.
- zexall (every bit of F, the undocumented opcodes' results): 67 of 67 groups OK, ending at the warm boot; the same
  count of T-states.
- Some 40 s each on the build machine (a 64-bit `-O3` build; the suite's 32-bit one likewise).
- Gated where the exercisers are at hand: when `paths.local`'s `ZEX` (or `SSI263_ZEX`) names their folder, in
  `nvda/tools/run_tests.py` and in `tools/linux_tests.sh` (which names a skip otherwise). Without them the contract
  tests still run; the exercisers' result above is then not re-checked.
- Their controls (`z80_controls.py --zex`): DAA's low-digit adjustment undone -- zexdoc and zexall both report
  `<daa,cpl,scf,ccf>`; CP's bits 3 and 5 of F taken from the result, not the operand -- zexall reports `aluop a,nn`,
  zexdoc passes it.
- Upstream says it models a ZiLOG NMOS Z80 (OUT (C),0 writes 00h; a CMOS part writes FFh). The exercisers do not
  tell the two apart (neither runs OUT (C),0), and no CMOS Z80 was measured here.
