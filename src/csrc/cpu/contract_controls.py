"""Must-fail controls for test_z180_contract.c and test_z180_whitebox.cpp: each variant undoes one rule of the
MAME core's step driver (z180_mame.cpp), or makes one of its quick paths wrong, in a temporary copy, and exactly
that rule's tests must then fail.  Proves the tests see what they claim to (the repo's rule for any fix claim).
Not in run_tests: sixty C++ builds, each with a run of both test programs; they go several at a time (a quarter
of the cores, or SSI263_TEST_JOBS) and take a few minutes.

    python src/csrc/cpu/contract_controls.py
"""
import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, REPO)
from tools import repo_paths  # noqa: E402

# a rule -> (its file, its code, the same code with the rule undone, the tests that must then fail -- and no others)
VARIANTS = {
    "burst chunk before G": (
        "z180_mame.cpp",
        "    if (!burst && d.m_HALT != 2 && (d.m_dstat & Z180_DSTAT_DME) && !d.drv_burst()) {",
        "    if (!burst && d.m_HALT != 2 && (d.m_dstat & Z180_DSTAT_DME)) {", ["burst_dma"]),
    "SLP wake without service": (
        "z180_mame.cpp", "    if (t == 0 && m_HALT == 2 && !m_IFF1 && drv_sleep_wake_request())", "    if (0)",
        ["bulk_run", "slp_wake"]),
    "IOSTOP": (
        "z180_mame.cpp", "    if (!(c->dev->m_iocr & Z180_IOCR_IOSTP))\n        c->dev->drv_clock(t);",
        "    c->dev->drv_clock(t);",
        ["bulk_edges", "bulk_run", "iostop"]),
    "NMI at every step": (
        "z180_mame.cpp", "    if (m_nmi_pending) {                  // execute_run's NMI entry, as upstream",
        "    if (m_nmi_pending && 0) {",
        ["accept_pc", "bulk_edges", "bulk_run", "nmi_per_step", "nmi_stops_dma"]),
    "IM0 injected": (
        "z180_mame.cpp", "    if (m_IM == 0 && m_IFF1 && !m_after_EI", "    if (0 && m_IM == 0 && m_IFF1 && !m_after_EI",
        ["bulk_edges", "im0_call", "im0_jpix_collision", "im0_jpix_ordinary", "im0_ldir_once", "im0_nop",
         "im0_nop_nowait", "im0_prefixed", "im0_retn_collision", "im0_retn_ordinary", "im0_rst",
         "im0_rst_nowait", "im0_undefined", "im0_wrap"]),
    "no DMA in sleep": (
        "z180_mame.cpp", "    if (!burst && d.m_HALT != 2 && (d.m_dstat",
        "    if (!burst && (d.m_dstat", ["sleep_dma"]),
    "acceptance PC": (
        "z180_mame.cpp", "    c->pc = (uint32_t)((d.m_PC.w.l + (d.m_HALT == 2 ? 2 : d.m_HALT ? 1 : 0)) & 0xffff);",
        "", ["accept_pc"]),
    "EFR = 0 clears": (
        "z180_asci.cpp", "    if (!(data & CNTLA_EFR))", "    if (data & CNTLA_EFR)", ["asci_efr"]),
    # TRAP (z180_trap.hpp, drv_trap): each classification, the stacked PC and ITC's set-protection
    "TRAP: CB map": (
        "z180_mame.cpp", "        if (!z180_trap::cb_defined(b2))", "        if (0)", ["trap_cb_sll"]),
    "TRAP: ED map": (
        "z180_mame.cpp", "        if (!z180_trap::ed_defined(b2))", "        if (0)", ["trap_ed_dup", "trap_ed_in_c"]),
    "TRAP: DD/FD rule": (
        "z180_mame.cpp", "        if (!z180_trap::xy_defined(b2))", "        if (0)",
        ["trap_dd_nop", "trap_ixh", "trap_fd_exdehl", "trapbus_2nd", "im0_undefined"]),
    "TRAP: DDCB/FDCB rule": (
        "z180_mame.cpp", "        if (!z180_trap::xycb_defined(b4))", "        if (0)", ["trap_ddcb_reg", "trap_ddcb_sll", "trapbus_3rd"]),
    "TRAP: UFO's stacked PC": (
        "z180_mame.cpp", "(uint16_t)((_PCD - (ufo ? 2 : 1)) & 0xffff)", "(uint16_t)((_PCD - 1) & 0xffff)",
        ["trap_ddcb_reg", "trap_ddcb_sll"]),
    "TRAP: ITC cannot be set": (
        "z180_mame_machine.cpp", "(m_itc & data & Z180_ITC_TRAP)", "(data & Z180_ITC_TRAP)",
        ["trap_dd_nop", "trap_ixh", "trap_fd_exdehl", "trap_ed_dup", "trap_ed_in_c", "trap_cb_sll", "trap_ddcb_reg",
         "trap_ddcb_sll"]),
    # after Astra, Replies 93/94
    "PRT requests from TIF/TIE": (
        "z180_mame_machine.cpp",
        "\t\tm_int_pending[Z180_INT_PRT0] = (m_tcr & Z180_TCR_TIE0) && (m_tcr & Z180_TCR_TIF0);\n"
        "\t\tm_int_pending[Z180_INT_PRT1] = (m_tcr & Z180_TCR_TIE1) && (m_tcr & Z180_TCR_TIF1);\n", "",
        ["prt_priority"]),
    "IM0 acknowledge cycle 5 T": (
        "z180_mame.cpp", "    t += 5 - 3;", "    t += 0;",
        ["im0_nop", "im0_rst", "im0_call", "im0_rst_nowait", "im0_nop_nowait"]),
    "IM0 acknowledge bytes no waits": (
        "z180_mame.cpp", "    t -= (m_inject.n - 1) * memory_wait_states();", "", ["im0_call"]),
    "IM0 acknowledge is an M1": (
        "z180_mame.cpp", "    m_R++;                                // the acknowledge cycle is an M1 cycle", "",
        ["im0_rst_nowait", "im0_nop_nowait", "im0_prefixed", "im0_undefined"]),
    "IM0 transfer by instruction": (
        "z180_mame.cpp", "        if (!m_inject_trapped && !transfer)",
        "        if (!m_inject_trapped && ((_PCD - m_inject.n + 1) & 0xffff) == m_inject_pc0)",
        # the old address test also missed LDIR, whose repeat moves PC back by 2 (so it was never put back)
        ["bulk_edges", "im0_jpix_collision", "im0_ldir_once", "im0_retn_collision"]),
    "IM0 prefixed PC put back": (
        "z180_mame.cpp", "        if (!m_inject_trapped && !transfer)", "        if (0)",
        ["bulk_edges", "im0_ldir_once", "im0_prefixed", "im0_wrap"]),
    "DD/FD R counted once each": (
        "z180_mame.cpp", "            m_R--;\n", "", ["im0_prefixed"]),
    "TRAP: the read at IX+d": (
        "z180_mame.cpp", "            RM(m_ea);", "", ["trapbus_3rd"]),
    "TRAP: Figure 32's 18 T": (
        "z180_mame.cpp", "3 * 2 + 6 + 6", "3 * 2 + 3 + 6", ["trapbus_2nd"]),
    "TRAP: PCH to SP-1 first": (
        "z180_mame.cpp",
        "    WM((_SPD + 1) & 0xffff, (uint8_t)(stacked >> 8));\n    WM(_SPD, (uint8_t)stacked);",
        "    WM(_SPD, (uint8_t)stacked);\n    WM((_SPD + 1) & 0xffff, (uint8_t)(stacked >> 8));",
        ["trapbus_2nd", "trapbus_3rd"]),
    # MAME's e0deaf3898b, each hunk reverted in the generated machine file (Astra, Reply 92)
    "e0deaf: timer from RLDR": (
        "z180_mame_machine.cpp", "Z180_TCR_TDE0))\n\t\t\t\tm_tmdr_value[0] = m_rldr[0].w;",
        "Z180_TCR_TDE0))\n\t\t\t\tm_tmdr_value[0] = 0;", ["timer_start", "iostop"]),
    "e0deaf: TMDR1H shift": (
        "z180_mame_machine.cpp", "m_tmdr_value[1] = (m_tmdr_value[1] & 0x00ff) | (m_tmdr[1].b.h << 8);",
        "m_tmdr_value[1] = (m_tmdr_value[1] & 0x00ff) | m_tmdr[1].b.h;", ["tmdr1h"]),
    "e0deaf: DMA0 IRQ kept": (
        "z180_mame_machine.cpp", "\t\tif (m_dstat & Z180_DSTAT_DIE0)\n", "\t\tif (m_dstat & Z180_DSTAT_DIE0 && m_IFF1)\n",
        ["dma_done_di", "prt_stale"]),
    "e0deaf: DMA1 edge = DMS1": (
        "z180_mame_machine.cpp", "\tif (m_dcntl & Z180_DCNTL_DMS1)\n", "\tif (m_dcntl & Z180_DCNTL_DIM1)\n",
        ["dma1_level"]),
    "e0deaf: internal IRQ gating": (
        "z180_mame_machine.cpp",
        "\t\tm_int_pending[Z180_INT_ASCI1] = m_asci[1]->check_interrupt();\n\n\t\tfor (int i = 0;",
        "\t\tm_int_pending[Z180_INT_ASCI1] = m_asci[1]->check_interrupt();\n\t}\n\t{\n\t\tfor (int i = 0;",
        ["dma_done_di", "prt_priority"]),
    # the step driver's quick paths (drv_clock, drv_quiet, the ASCI's catch-up), each made wrong: the white-box
    # comparisons with the code they stand for must see it (fast_*), and the contract tests that lean on that path
    "quick timers: a tick every 10 T": (
        "z180_mame.cpp", "        int left = (m_drv_mode == 2 ? 11 : 10) - m_frc_prescale;",
        "        int left = 11 - m_frc_prescale;",
        ["bulk_edges", "bulk_run", "fast_steps", "fast_timers"]),
    "quick timers: PRTs on even FRC": (
        "z180_mame.cpp", "        m_frc--;\n        if ((m_frc & 1) == 0)\n            clock_timers();\n    }\n}",
        "        m_frc--;\n        clock_timers();\n    }\n}",
        ["bulk_edges", "bulk_run", "fast_steps", "fast_timers"]),
    "quiet: latched requests": (
        "z180_mame.cpp", "    if (lo | hi)\n        return false;\n", "",
        ["bulk_run", "dma_done_di", "fast_accept", "fast_steps", "prt_stale"]),
    "quiet: the lines' requests": (
        "z180_mame.cpp", "        if (m_irq_state[1] != CLEAR_LINE && (m_itc & Z180_ITC_ITE1)) return false;\n", "",
        ["bulk_edges", "bulk_run", "fast_accept", "fast_steps"]),
    "quiet: the PRTs' requests": (
        "z180_mame.cpp", "    if ((m_tcr & Z180_TCR_TIE0) && (m_tcr & Z180_TCR_TIF0)) return false;\n", "",
        ["bulk_edges", "bulk_run", "fast_accept", "fast_steps"]),
    "quiet: PRT1's request": (
        "z180_mame.cpp", "    if ((m_tcr & Z180_TCR_TIE1) && (m_tcr & Z180_TCR_TIF1)) return false;\n", "",
        ["bulk_edges", "bulk_run", "fast_accept"]),
    "quiet: the CSI/O's request": (
        "z180_mame.cpp", "    if (m_csio->check_interrupt()) return false;\n", "",
        ["bulk_run", "csio", "fast_accept", "fast_steps"]),
    "quiet: ASCI1's request": (
        "z180_mame.cpp", "    return !m_asci[0]->check_interrupt() && !m_asci[1]->check_interrupt();\n}",
        "    return !m_asci[0]->check_interrupt();\n}",
        ["bulk_edges", "bulk_run", "fast_accept", "fast_steps"]),
    "ASCI: /DCD0 in the request": (
        "z180_asci.hpp", "                     || (m_index == 0 && !m_dcd && !(m_asext & ASEXT_DCD0_DISABLE)));",
        "                     );", ["fast_asci"]),
    "quiet: the ASCI's requests": (
        "z180_mame.cpp", "    return !m_asci[0]->check_interrupt() && !m_asci[1]->check_interrupt();\n}",
        "    return true;\n}",
        ["bulk_edges", "bulk_run", "fast_accept", "fast_steps"]),
    "ASCI: the tick that is due": (
        "z180_asci.cpp", "    uint64_t ticks = ((now - m_next_tick) >> m_sample_shift) + 1;",
        "    uint64_t ticks = (now - m_next_tick) >> m_sample_shift;", ["fast_asci"]),
    "ASCI: the divide by 16": (
        "z180_asci.cpp", "((m_cntlb & CNTLB_DR) ? 6 : 4);", "((m_cntlb & CNTLB_DR) ? 6 : 5);", ["asci_efr", "fast_asci"]),
    # z180_run's SLEEP slots in one piece (bulk_slots): each bound, and each thing the slots leave, made wrong
    "slots: taken in one piece at all": (
        "z180_mame.cpp", "    if (mode == 1 || mode == 8 || !c->bus.idle)\n        return 0;",
        "    return 0;", ["bulk_edges", "bulk_run"]),
    "slots: only asleep, not halted": (
        "z180_mame.cpp", "        bool asleep = c->dev->m_HALT == 2;\n        done += (uint64_t)z180_step(c);\n"
        "        slot = asleep && c->dev->m_HALT == 2;",
        "        bool asleep = c->dev->m_HALT != 0;\n        done += (uint64_t)z180_step(c);\n"
        "        slot = asleep && c->dev->m_HALT != 0;", ["bulk_edges"]),
    "slots: nothing requesting": (
        "z180_mame.cpp", "    if (d.m_nmi_pending || !d.drv_quiet())    // (no EI", "    if (d.m_nmi_pending)    // (no EI",
        ["bulk_edges", "bulk_run"]),
    "slots: no NMI pending": (
        "z180_mame.cpp", "    if (d.m_nmi_pending || !d.drv_quiet())    // (no EI", "    if (!d.drv_quiet())    // (no EI",
        ["bulk_edges", "bulk_run"]),
    "slots: the budget's end": (
        "z180_mame.cpp", "    uint64_t n = (remaining + 2) / 3 + (mode == 4 ? 1 : 0);",
        "    uint64_t n = (remaining + 2) / 3 + 1;", ["bulk_edges", "bulk_run"]),
    "slots: the cycle count's wrap": (
        "z180_mame.cpp", "    if (n == 0 || c->cycles + 3 * n < c->cycles)", "    if (n == 0)", ["bulk_edges"]),
    "slots: the board's consent": (
        "z180_mame.cpp", "    if (consent < n && mode != 7)", "    if (0)", ["bulk_edges", "bulk_run"]),
    "slots: IOSTOP": (
        "z180_mame.cpp", "    bool stopped = (d.m_iocr & Z180_IOCR_IOSTP) != 0;", "    bool stopped = false;",
        ["bulk_edges", "bulk_run"]),
    # two slots more: one more is still exact (the reload would fall in the last slot's F, as a single slot's does)
    "slots: the timers' bound": (
        "z180_mame.cpp", "            uint64_t most = (10 * q + 9 - d.m_frc_prescale) / 3;",
        "            uint64_t most = (10 * q + 9 - d.m_frc_prescale) / 3 + 2;", ["bulk_edges", "bulk_run"]),
    "slots: the FRC's parity in the bound": (
        "z180_mame.cpp", "            uint64_t q = 2 * (uint64_t)v + 1 - (d.m_frc & 1);",
        "            uint64_t q = 2 * (uint64_t)v + 1;", ["bulk_edges", "bulk_run"]),
    "slots: PRT1 in the bound": (
        "z180_mame.cpp",
        "            if ((d.m_tcr & Z180_TCR_TDE1) && d.m_tmdr_value[1] < v) v = d.m_tmdr_value[1];\n", "",
        ["bulk_edges", "bulk_run"]),
    "slots: the ASCI's bound": (
        "z180_asci.hpp", "        return end <= now ? 0 : (end - now - 1) / 3 + 1;",
        "        return end <= now ? 0 : (end - now - 1) / 3 + 2;",
        ["bulk_edges"]),
    "slots: ASCI1 in the bound": (
        "z180_mame.cpp", "        for (int k = 0; k < 2; k++) {\n            uint64_t most = (k ? d.m_asci_1",
        "        for (int k = 0; k < 1; k++) {\n            uint64_t most = (k ? d.m_asci_1",
        ["bulk_edges", "bulk_run"]),
    "slots: /DCD0 at the first catch-up": (
        "z180_mame.cpp", "        if (!d.drv_quiet())\n            n = 1;\n    }\n    if (n > 1) {", "    }\n    if (n > 1) {",
        ["bulk_edges", "bulk_run"]),
    "slots: the ASCI to the last slot's start": (
        "z180_mame.cpp", "            d.m_asci_0.catch_up(c->cycles);\n            d.m_asci_1.catch_up(c->cycles);\n"
        "        }\n    }\n    if (mode == 5",
        "            d.m_asci_0.catch_up(c->cycles + 3);\n            d.m_asci_1.catch_up(c->cycles + 3);\n"
        "        }\n    }\n    if (mode == 5",
        ["bulk_edges", "bulk_run"]),
    "slots: the first sample at its own step": (
        "z180_mame.cpp",
        "    c->steps++;                           // the first slot's D: counted, then caught up at its own time\n"
        "    if (stopped) {                        // (IOSTOP: nothing is sampled and no baud clock runs; held to the last)\n"
        "        d.m_asci_0.hold(c->cycles + 3 * (n - 1));\n        d.m_asci_1.hold(c->cycles + 3 * (n - 1));\n"
        "    } else {\n        d.m_asci_0.catch_up(c->cycles);\n        d.m_asci_1.catch_up(c->cycles);\n"
        "        if (!d.drv_quiet())\n            n = 1;\n    }\n",
        "    if (stopped) {\n"
        "        d.m_asci_0.hold(c->cycles + 3 * (n - 1));\n        d.m_asci_1.hold(c->cycles + 3 * (n - 1));\n"
        "    } else {\n        d.m_asci_0.catch_up(c->cycles);\n        d.m_asci_1.catch_up(c->cycles);\n"
        "        if (!d.drv_quiet())\n            n = 1;\n    }\n    c->steps++;\n",
        ["bulk_edges", "bulk_run"]),
    "slots: the last sample at its own time": (
        "z180_mame.cpp",
        "        c->cycles += 3 * (n - 1);\n        if (!stopped) {\n            d.m_asci_0.catch_up(c->cycles);\n"
        "            d.m_asci_1.catch_up(c->cycles);\n        }\n",
        "        if (!stopped) {\n            d.m_asci_0.catch_up(c->cycles + 3 * (n - 1));\n"
        "            d.m_asci_1.catch_up(c->cycles + 3 * (n - 1));\n        }\n        c->cycles += 3 * (n - 1);\n",
        ["bulk_edges", "bulk_run"]),
    "slots: the timers clocked by them all": (
        "z180_mame.cpp", "        d.drv_clock((int)(3 * n));", "        d.drv_clock((int)(3 * (n - 1)));",
        ["bulk_edges", "bulk_run"]),
    "slots: the steps counted": (
        "z180_mame.cpp", "        c->steps += n - 1;\n        c->cycles += 3 * (n - 1);",
        "        c->steps += n - 2;\n        c->cycles += 3 * (n - 1);", ["bulk_edges", "bulk_run"]),
    "ASCI: hold's tick": (
        "z180_asci.hpp", "            m_next_tick += (((now - m_next_tick) >> m_sample_shift) + 1) << m_sample_shift;",
        "            m_next_tick += ((now - m_next_tick) >> m_sample_shift) << m_sample_shift;", ["fast_asci"]),
}


def build(src_dir, out_exe, env, bindir):
    inc = ["-I" + src_dir, "-I" + os.path.dirname(HERE)]
    objs = []
    for name, cc, flags in (("test_z180_contract.c", "gcc", ["-O2", "-std=gnu89"]),
                            ("z180_mame.cpp", "g++", ["-O2", "-std=c++17", "-fno-exceptions", "-fno-rtti"]),
                            ("z180_asci.cpp", "g++", ["-O2", "-std=c++17", "-fno-exceptions", "-fno-rtti"])):
        o = os.path.join(src_dir, name + ".o")
        subprocess.run([os.path.join(bindir, cc)] + flags + inc + ["-c", os.path.join(src_dir, name), "-o", o],
                       env=env, check=True)
        objs.append(o)
    subprocess.run([os.path.join(bindir, "g++"), "-o", out_exe] + objs, env=env, check=True)
    # the white-box tests include the core themselves
    subprocess.run([os.path.join(bindir, "g++"), "-O2", "-std=c++17", "-fno-exceptions", "-fno-rtti"] + inc
                   + ["-o", out_exe + "_wb", os.path.join(src_dir, "test_z180_whitebox.cpp"),
                      os.path.join(src_dir, "z180_asci.cpp")], env=env, check=True)


class RunError(Exception):
    """A test program that did not complete as a test program must: crashed, timed out, printed no summary, lost
    tests from the inventory, or exited with a code that does not match its report."""


def run_tests(exe, inventory=None, suffixes=("", "_wb")):
    """The test programs (exe + each suffix: here the contract and the white-box tests); returns (every test's result
    {name: ok}, the failing names).  The guard (after Astra, Reply 93, whose child exiting 42 without output passed
    the old stdout-only check): each program must end with its summary line ("all passed" / "FAILED"), exit 0 with
    "all passed" and 1 with "FAILED", and nothing else; and, given the baseline's inventory, report exactly those
    tests, each once.  i8085_controls.py uses it too."""
    results = {}
    for e in [exe + s for s in suffixes]:
        try:
            p = subprocess.run([e], capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            raise RunError("%s timed out" % os.path.basename(e))
        lines = p.stdout.splitlines()
        summary = lines[-1].strip() if lines else ""
        if summary not in ("all passed", "FAILED"):
            raise RunError("%s: no summary line (exit %d, stderr %r)" % (os.path.basename(e), p.returncode,
                                                                       p.stderr[-200:]))
        if p.returncode != (0 if summary == "all passed" else 1):
            raise RunError("%s: exit %d with summary %r" % (os.path.basename(e), p.returncode, summary))
        mine = {}
        for ln in lines[:-1]:
            parts = ln.split()
            if len(parts) >= 2 and parts[0] in ("ok", "FAIL"):
                if parts[1] in results or parts[1] in mine:
                    raise RunError("%s: test %s reported twice" % (os.path.basename(e), parts[1]))
                mine[parts[1]] = parts[0] == "ok"
        results.update(mine)
        if not mine or (summary == "all passed") != all(mine.values()):
            raise RunError("%s: the summary %r contradicts the tests' lines" % (os.path.basename(e), summary))
    if inventory is not None and set(results) != set(inventory):
        raise RunError("the tests reported differ from the baseline's: missing %s, extra %s" % (
            sorted(set(inventory) - set(results)), sorted(set(results) - set(inventory))))
    return results, sorted(n for n, ok in results.items() if not ok)


def variant(job):
    """One rule undone in its own copy, built and run: (the rule, as expected?, its report line)."""
    k, rule, fname, old, new, tests, tmp, env, bindir, inventory = job
    d = os.path.join(tmp, "v%d" % k)
    shutil.copytree(HERE, d)
    p = os.path.join(d, fname)
    t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write(t.replace(old, new))
    exe = os.path.join(d, "tc")
    build(d, exe, env, bindir)
    try:
        _results, f = run_tests(exe, inventory)
    except RunError as e:
        return False, "BAD  undone: %-26s -> the run itself failed: %s" % (rule, e)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    ok = f == sorted(tests)
    return ok, "%-4s undone: %-26s -> failing: %s" % ("ok" if ok else "BAD", rule, ", ".join(f) or "none")


def main():
    bindir = repo_paths.bin_dir("W64DEVKIT") if os.name == "nt" else "/usr/bin"
    env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"])
    jobs = int(os.environ.get("SSI263_TEST_JOBS") or max(1, (os.cpu_count() or 2) // 4))
    bad = 0
    for rule, (fname, old, _new, _tests) in VARIANTS.items():      # before any build: every rule's code is there once
        t = open(os.path.join(HERE, fname), encoding="utf-8").read()
        assert t.count(old) == 1, "the rule's code moved: %s" % rule
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "base")
        shutil.copytree(HERE, base)
        exe = os.path.join(base, "tc")
        build(base, exe, env, bindir)
        try:
            results, f = run_tests(exe)
        except RunError as e:
            print("BAD  the core as it is: %s" % e)
            sys.exit(1)
        inventory = sorted(results)
        print("%-4s the core as it is -> %d tests, failing: %s" % ("ok" if not f else "BAD", len(inventory),
                                                                   ", ".join(f) or "none"), flush=True)
        bad += bool(f)
        work = [(k, rule, fname, old, new, tests, tmp, env, bindir, inventory)
                for k, (rule, (fname, old, new, tests)) in enumerate(VARIANTS.items())]
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:   # each is a build and a run of its own
            for ok, line in pool.map(variant, work):
                bad += not ok
                print(line, flush=True)
    print("controls: %s" % ("all as expected" if not bad else "%d NOT as expected" % bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
