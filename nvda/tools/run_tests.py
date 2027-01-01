"""Every add-on check at once, across all cores, in under 3 minutes (Tomi: a test run takes 3 minutes at most, 5 is
pushing it).  Each check is its own process with a hard time limit; one line per check, then the total.

    python run_tests.py ["C:\\Program Files\\NVDA"]           # full: every check and every control
    python run_tests.py --quick ["C:\\Program Files\\NVDA"]   # every check, no control

A control check must FAIL: complete_fuzz with 0.5.0's cancel put back proves the fuzz can still see a cut-off
utterance (a fix claimed without a test that fails on the bug is how 0.6.0 shipped one).

--quick is the everyday run: the controls are more than half the suite's work (2663 of 5214 s, 2026-10-29), and a
control proves its test can see its bug, which changes only when the test or what it guards does.  Run the full suite
then, and before every release.

Nothing of a run is seen or heard: it starts itself again on a desktop of its own (tools/hidden_desktop.py), where
no window can come in front of the person at the machine or take their keyboard, and it listens to every program its
checks start (tools/sound_watch.py): a check that was heard through the sound card fails.  run_tests_quiet.py holds
it to both.  SSI263_TESTS_VISIBLE=1 leaves a run on the desktop it was started from, to watch a check by eye.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

# a check's own output may carry characters the console lacks ("£", U+FFFD): never let the report crash the run
sys.stdout.reconfigure(errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools"))
import hidden_desktop  # noqa: E402  (the desktop nobody sees, and a job for each check)
import sound_watch  # noqa: E402  (what a check's programs play)
SOUND_CARD = sound_watch.card()         # a sound card to play through: the checks of "nothing is heard" need one
QUICK = "--quick" in sys.argv[1:]
NVDA = ([a for a in sys.argv[1:] if not a.startswith("--")] or [r"C:\Program Files\NVDA"])[0]
PY = sys.executable
WIN7 = os.path.join(HERE, "win7")
PY37 = os.path.join(WIN7, "py37", "python.exe")
LIMIT = 240          # seconds, per check
# numpy's OpenBLAS starts a thread for every core in every process and reserves memory for each, used or not: one
# run of unified_driver_equiv.py (its units as child processes) reserved 17 GB of the machine's commit that way on
# 32 cores, and 0.6 GB with one thread.  With that check and its two controls running side by side the machine ran
# out (64 GB, a small page file): MemoryError while importing numpy, and two controls "crashed instead of failing"
# (2026-11-19).  No check here needs a threaded BLAS.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")


def check(name, argv, env=None, cwd=HERE, ok=None, expect_fail=False, fail_marks=(), fail_codes=(1,), alone=False,
          plays=False):
    """A must-fail control (expect_fail) names the failure it must show (after Astra, Reply 97): an exit code from
    fail_codes AND every regex in fail_marks found in its output (the intended diagnostic, and the completed
    inventory where it runs several cases).  A crash, a silent exit, an empty output or a timeout is not that.
    alone: it measures wall-clock time (a response in ms), which the suite's own load would move; it runs after the
    others, one at a time.
    plays: it puts something through the sound card on purpose (the quiet guard's tone of one step, too low to
    hear); every other check that is heard fails (run())."""
    assert not expect_fail or fail_marks, "a must-fail control needs fail_marks: %s" % name
    return dict(name=name, argv=argv, env=env or {}, cwd=cwd, ok=ok, expect_fail=expect_fail,
                fail_marks=tuple(fail_marks), fail_codes=tuple(fail_codes), alone=alone, plays=plays)


CHECKS = []
for w in ("speakout", "blazie", "accent", "accentsa"):
    CHECKS.append(check("driver_sim %s (NVDA 64-bit)" % w, [PY, "-S", "driver_sim.py", w, NVDA, "rt"]))
if os.path.isfile(PY37):
    for app in ("nvda2023app", "nvda2021app"):
        if os.path.isdir(os.path.join(WIN7, app)):
            for w in ("speakout", "blazie", "accent"):
                CHECKS.append(check("driver_sim %s (%s, 32-bit)" % (w, app), [PY37, "run37.py", "../driver_sim.py", w, app, "rt"],
                                    env={"NVDA_APP": app}, cwd=WIN7))
# (early in the list: three ~20 s runs, started first so they overlap the rest)
# am_voice (src/csrc/accentmini: the Accent-mini's SPKEMS.DVC on MAME's 8086, accent.py's host and the NVDA driver's
# front end in C, for speech-dispatcher and Android): the real driver's "mini" voice, byte for byte -- numbers,
# punctuation, a capital, the settings' extremes, every sample rate, a cancel mid-utterance and the next utterance.
# Each control breaks the C side one way and must show exactly that: a cancel one block late, number processing
# flipped.  Built by src/csrc/accentmini/build_am.py (the test refuses a DLL older than its sources).
AM_LIB = os.path.join(os.path.dirname(HERE), "dist", "accentmini-lib", "x64", "accent_mini.dll")
if os.path.isfile(AM_LIB):
    CHECKS.append(check("am_voice = the NVDA driver's Accent-mini, byte for byte", [PY, "am_voice_equiv.py"]))
    CHECKS.append(check("am_voice CONTROL (cancel one block late, must fail)", [PY, "am_voice_equiv.py"],
                        env={"AM_EQUIV_BREAK": "cancel"}, expect_fail=True,
                        fail_marks=[r"^DIFF  cancel ", r"^DIFF  after-cancel ", r"^DIFF  cancel-capital ",
                                    r"^same  hello ", r"^same  numbers ", r"^same  4000 of 4000 random texts",
                                    r"^11 of 15 utterances byte-identical to the NVDA driver$"]))
    CHECKS.append(check("am_voice CONTROL (numbers flipped, must fail)", [PY, "am_voice_equiv.py"],
                        env={"AM_EQUIV_BREAK": "numbers"}, expect_fail=True,
                        fail_marks=[r"^DIFF  numbers ", r"^DIFF  numbers-off ", r"^same  hello ",
                                    r"^DIFF  (?!4000 )\d+ of 4000 random texts give the driver's text$",
                                    r"^2 of 15 utterances byte-identical to the NVDA driver$"]))
# 0.7.5's native Speak-Out and Accent drivers (ssi263speech.dll: no Python host or front end) against 0.7.0's Python
# drivers over this tree's chip (legacy_drivers.py: the old-driver/current-chip integration reference), byte for byte
# with the index and done order: NVDA's sequences (texts with indexes between, pieces, capitals alone, inside a sequence and over an index), numbers, money, punctuation, the settings' extremes,
# every sample rate, both Accents with their variants, inflection and numbers, cancels after a block and at an index.
# Controls: the job re-begun before every text (the voices' one-text API) must fail the multi-text cases and pass the
# first one-text case; the native cancels one block late must fail the block cuts.
NATIVE_EQ_SUM = r"^(?!99 )\d+ of 99 sequences byte-identical to 0\.7\.0's drivers"
# Only when the built add-ons are the native ones (nvda/dist/<addon>-build with ssi263speech.py, built by
# build_speakout.py / build_accent.py once they package ssi263speech.dll).
NATIVE_BUILT = all(os.path.isfile(os.path.join(os.path.dirname(HERE), "dist", "%s-build" % a, "synthDrivers",
                                               "_ssi263_shared", "ssi263speech.py")) for a in ("speakout", "accent"))
if NATIVE_BUILT:
    CHECKS.append(check("native drivers = the old-driver/current-chip reference, byte for byte",
                        [PY, "native_driver_equiv.py"]))
    CHECKS.append(check("native drivers CONTROL (the job re-begun per text, must fail)", [PY, "native_driver_equiv.py"],
                        env={"NATIVE_EQUIV_BREAK": "per-text"}, expect_fail=True,
                        # (speakout indexes reads the same since 0.8's cancel CR: the word context it lost was that)
                    fail_marks=[r"^same  speakout plain ", r"^DIFF  speakout pieces apart ", r"^DIFF  mini indexes ",
                                    r"^DIFF  sa indexes ", r"^DIFF  speakout capital over an index ", NATIVE_EQ_SUM]))
    CHECKS.append(check("native drivers CONTROL (cancel one block late, must fail)", [PY, "native_driver_equiv.py"],
                        env={"NATIVE_EQUIV_BREAK": "cancel"}, expect_fail=True,
                        fail_marks=[r"^same  speakout plain ", r"^DIFF  speakout cancel in a sequence .*cut after",
                                    r"^DIFF  mini cancel in a sequence .*cut after",
                                    r"^DIFF  sa cancel in a sequence .*cut after", NATIVE_EQ_SUM]))
    # Issue #8: the Accent-PC called a text done in the firmware's quiet between two clauses ("Rate:" | "slider 55
    # alt+r"), and the rest came out with the next speech.  as_voice now waits while the 8085 still runs its rules.
    # test_as_complete.py: the library every front end shares (the job API and asv_speak), the host run on after each
    # done -- no phoneme may come, and a text that never paused keeps its audio and its done's chip time; blocks shifted
    # 0-27 ms; a cancel or new text while blocks are held; the cap reported, never a plain done (Astra, Reply 152);
    # dialog_stall.py: the built add-on's driver tabbed through NVDA's voice settings dialog.  Controls: the settle off
    # (0.7.5's done); a render budget no text can finish in (an exhausted loop is not a completion); a wait kept across
    # a cancel or new text; the cap as a plain done -- each must fail its own check and only that.
    AS_COMPLETE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "accentpc", "test_as_complete.py")
    AS_CHECKS = r"^checks: done %s, complete %s, audio ok, latency ok, phase %s, replace %s, limit %s$"
    CHECKS.append(check("Accent-PC: a text done only when said (issue #8)", [PY, AS_COMPLETE]))
    CHECKS.append(check("Accent-PC completion CONTROL (the settle off, must fail)", [PY, AS_COMPLETE],
                        env={"AS_COMPLETE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^EARLY  rate +60 job +'Pitch: slider 50 alt\+p'",
                                    r"^EARLY  rate +75 say +'Rate: slider 75 alt\+r'",
                                    AS_CHECKS % ("ok", r"\d+ FAILED", r"\d+ FAILED", "ok", "ok"),
                                    r"^accent pc completion: FAILED$"]))
    CHECKS.append(check("Accent-PC completion CONTROL (never done, must fail)", [PY, AS_COMPLETE],
                        env={"AS_COMPLETE_BREAK": "never"}, expect_fail=True,
                        fail_marks=[r"^NOT DONE after 3 render calls  rate +50 job +'Rate: slider 50 alt\+r'",
                                    AS_CHECKS % (r"\d+ FAILED", "ok", "ok", "ok", "ok"),
                                    r"^accent pc completion: FAILED$"]))
    CHECKS.append(check("Accent-PC completion CONTROL (a wait kept across a cancel, must fail)", [PY, AS_COMPLETE],
                        env={"AS_COMPLETE_BREAK": "held"}, expect_fail=True,
                        fail_marks=[r"^HELD   rate +60 job +'Pitch: slider 50 alt\+p', cancel while held",
                                    r"^HELD   rate +60 say +'Pitch: slider 50 alt\+p', new text while held",
                                    AS_CHECKS % ("ok", "ok", "ok", r"\d+ FAILED", "ok"),
                                    r"^accent pc completion: FAILED$"]))
    CHECKS.append(check("Accent-PC completion CONTROL (the cap as a plain done, must fail)", [PY, AS_COMPLETE],
                        env={"AS_COMPLETE_BREAK": "limit"}, expect_fail=True,
                        fail_marks=[r"^SILENT LIMIT  rate +60 job +'Pitch: slider 50 alt\+p': done with \d+ of its \d+ "
                                    r"samples, and no limit reported",
                                    r"^RECOVERY  rate +60 job +'Pitch: slider 50 alt\+p': the next text after the limit "
                                    r"had \d+ phonemes \(\d+ alone\)",
                                    AS_CHECKS % ("ok", "ok", "ok", "ok", r"\d+ FAILED"),
                                    r"^accent pc completion: FAILED$"]))
    CHECKS.append(check("dialog_stall accentsa (issue #8, the NVDA driver)", [PY, "dialog_stall.py", "accentsa", "2"],
                        env={"SIM_SPEED": "4"}))
    CHECKS.append(check("dialog_stall accentsa CONTROL (the settle off, must fail)",
                        [PY, "dialog_stall.py", "accentsa", "2"], env={"SIM_SPEED": "4", "DIALOG_STALL_BREAK": "1"},
                        expect_fail=True,
                        fail_marks=[r"^rate +50: +0 of +8 ", r"^rate +100: +[1-8] of +8 announcements complete too early",
                                    r"more still in the unit", r"^accent: [1-9]\d* of 40 announcements complete too "
                                    r"early -- STALL$"]))
    CHECKS.append(check("dialog_stall accent (the Accent-mini)", [PY, "dialog_stall.py", "accent", "2"],
                        env={"SIM_SPEED": "4"}))
    CHECKS.append(check("dialog_stall speakout", [PY, "dialog_stall.py", "speakout", "2"], env={"SIM_SPEED": "4"}))
for seed in (1, 2, 3, 4):
    CHECKS.append(check("complete_fuzz seed %d" % seed, [PY, "complete_fuzz.py", "150", str(seed)], env={"SIM_SPEED": "10"}))
for synth in ("speakout", "accent"):
    CHECKS.append(check("complete_fuzz %s" % synth, [PY, "complete_fuzz.py", "150", "1"],
                        env={"SIM_SPEED": "10", "COMPLETE_FUZZ_SYNTH": synth}))
# The 0.8 add-on's driver (synthDrivers/ssi263.py: every unit in one, by firmware type) against each unit's own driver
# (the 0.7-style builds, the Mockingboard's own), byte for byte, with the notifications the same and every one naming
# the 0.8 driver (NVDA drops the others).  Controls: the units reporting as themselves must fail every case on the
# synth; the variant not forwarded must fail the tone cases and pass the first.  Built by nvda/build_ssi263.py.
UNIFIED_SUM = r"^(?!(\d+) of \1 )\d+ of \d+ sequences byte-identical to the units' own drivers"
if os.path.isdir(os.path.join(os.path.dirname(HERE), "dist", "ssi263-build", "synthDrivers")):
    # a configuration save runs the 0.8 driver's own save, not its unit drivers' stock ones (#72: a KeyError logged, or
    # the 0.7 add-on's section overwritten, at every save); the control leaves them registered
    CHECKS.append(check("0.8 driver: a config save runs no unit driver's own save (#72)", [PY, "config_save.py"]))
    CHECKS.append(check("0.8 driver: config save CONTROL (the units' saves left on, must fail)", [PY, "config_save.py"],
                        env={"CONFIG_SAVE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL inner +the unified driver started .*: a save ran blazie$",
                                    r"^ok   stopped ", r"^config save: 2 FAILED$"]))
    # ... and once stopped, the 0.8 driver's own save is off NVDA's list as NVDA's stock terminate leaves it
    CHECKS.append(check("0.8 driver: config save CONTROL (its own save left on after terminate, must fail)",
                        [PY, "config_save.py"], env={"CONFIG_SAVE_BREAK": "terminate"}, expect_fail=True,
                        fail_marks=[r"^ok   inner +the unified driver started ",
                                    r"^FAIL stopped +.*: 1 while it ran, 1 after terminate\(\)",
                                    r"^config save: 1 FAILED$"]))
    CHECKS.append(check("0.8 driver = each unit's own driver, byte for byte", [PY, "unified_driver_equiv.py"],
                        ok=lambda out: bool(re.search(r"^(\d+) of \1 sequences byte-identical", out, re.M))))
    CHECKS.append(check("0.8 driver CONTROL (units report as themselves, must fail)", [PY, "unified_driver_equiv.py"],
                        env={"UNIFIED_EQUIV_BREAK": "notify"}, expect_fail=True,
                        fail_marks=[r"^DIFF  speakout plain +a notification NOT from the wrapper",
                                    r"^DIFF  braillelite2000 plain +a notification NOT from the wrapper",
                                    r"^0 of \d+ sequences byte-identical"]))
    CHECKS.append(check("0.8 driver CONTROL (the variant not forwarded, must fail)", [PY, "unified_driver_equiv.py"],
                        env={"UNIFIED_EQUIV_BREAK": "memory"}, expect_fail=True,
                        fail_marks=[r"^same  speakout plain ", r"^DIFF  speakout tone a +PCM differs",
                                    r"^DIFF  braillelite2000 tone 0 +PCM differs", UNIFIED_SUM]))
    # its settings under NVDA's own load and save order, profiles and Cancel (unified_settings_test.py): each type's
    # values only in its own keys (Reply 163, 1-2), the firmware type loaded first, a unit taken only once booted
    # (Reply 163, 4); one control per rule
    CHECKS.append(check("0.8 driver settings: memory, order, Cancel, profiles, boot", [PY, "unified_settings_test.py"],
                        ok=lambda out: bool(re.search(r"^unified settings: all passed$", out, re.M))))
    for brk, marks in (("plain", [r"^FAIL ring_type_only ", r"^ok   profile_one_key ", r"^unified settings: 1 FAILED$"]),
                       # (seven: old_switch, a same-type value saved and loaded, fails with them since 0.9.8)
                       ("sametype", [r"^FAIL profile_one_key ", r"^FAIL old_switch ", r"^ok   memory ",
                                     r"^unified settings: 7 FAILED$"]),
                       ("cancel", [r"^FAIL cancel ", r"^ok   order ", r"^unified settings: 2 FAILED$"]),
                       ("ready", [r"^FAIL worker_boot ", r"^ok   boot_failure ", r"^unified settings: 1 FAILED$"]),
                       ("announce", [r"^FAIL ring_return ", r"^FAIL ring_startup ", r"^ok   ring_first_use ",
                                     r"^unified settings: 3 FAILED$"]),
                       # 0.8.5: 0.8's Braille 'n Speak 2000 type forgotten -- the Slovak user not moved
                       ("moved", [r"^FAIL moved ", r"^ok   missing ", r"^unified settings: 1 FAILED$"]),
                       # 0.9.8: "Lift line starts" became a list, and this driver had no list of its choices for
                       # NVDA's settings panel to read (an AttributeError there, and no panel: Tomi's traceback)
                       ("choices", [r"^FAIL choices .*braillelite2000's availableLinelifts", r"^ok   old_switch ",
                                    r"^unified settings: 1 FAILED$"])):
        CHECKS.append(check("0.8 driver settings CONTROL (%s, must fail)" % brk, [PY, "unified_settings_test.py"],
                            env={"UNIFIED_SETTINGS_BREAK": brk}, expect_fail=True, fail_marks=marks))
    # the units' drivers are made from shared base classes (nvda/shared/ssi263_unit.py), and NVDA makes a setting's
    # property only from the accessors in a class's own body: a driver that overrides one of an inherited pair, or
    # accessors in a class that is not NVDA's, leave a control that does nothing, with no error.  Every setting of
    # every unit written as NVDA writes it and read back from the driver's own getter (unit_settings.py).  The property
    # itself is looked at for every unit staged; a value is written where the unit's firmware is here (the Braille
    # Lite, Speak-Out and Accent always, in this build).  One control per mistake: each driver given a subclass with
    # a lone _get_rate (the rate fails, the pitch beside it does not), and the volume's accessors left with no
    # property, as in a class that is not NVDA's (the volume fails, the rate does not).
    CHECKS.append(check("unit drivers: every setting reaches its driver (NVDA's property rule)",
                        [PY, "unit_settings.py"],
                        ok=lambda out: bool(re.search(r"^ok   units made: \d+ of the 7 .*; kept: [3-7] of them "
                                                      r"\(blazie, speakout, accentmini", out, re.M)
                                            and re.search(r"^0 failure\(s\)$", out, re.M))))
    CHECKS.append(check("unit drivers settings CONTROL (a lone getter over an inherited pair, must fail)",
                        [PY, "unit_settings.py"], env={"UNIT_SETTINGS_BREAK": "getter"}, expect_fail=True,
                        fail_marks=[r"^FAIL made  speakout rate: a read-only getter",
                                    r"^FAIL kept  speakout rate: ", r"^FAIL kept  blazie rate: ",
                                    r"^ok   kept  speakout pitch: ", r"^ok   rule "]))
    CHECKS.append(check("unit drivers settings CONTROL (accessors with no property, must fail)",
                        [PY, "unit_settings.py"], env={"UNIT_SETTINGS_BREAK": "mixin"}, expect_fail=True,
                        fail_marks=[r"^FAIL made  speakout volume: no property at all",
                                    r"^FAIL kept  speakout volume: .*hiding the property$",
                                    r"^FAIL kept  blazie volume: ", r"^ok   kept  speakout rate: ", r"^ok   rule "]))
    # the release archive's own check (build_ssi263.py verify_archive): clean as built, and a changed DLL, a missing
    # Mockingboard file, a changed driver and an added disk image each caught by name (addon_archive_test.py)
    CHECKS.append(check("0.8 archive check sees a changed, missing or added file", [PY, "addon_archive_test.py"],
                        ok=lambda out: bool(re.search(r"^addon archive: all passed$", out, re.M))))
    # one library for every unit (0.9.8, shared_library_test.py): the add-on's folder has it once, in the shared
    # folder, and units of different kinds alive together in it say what each says alone.  The controls put a unit's
    # own copy back (0.9.6's layout), and land one unit's cancel on another
    CHECKS.append(check("one library for every unit: held once, units alive together speak as alone",
                        [PY, "shared_library_test.py"],
                        ok=lambda out: bool(re.search(r"^shared library: all passed$", out, re.M))))
    CHECKS.append(check("one library CONTROL (a unit's folder has its own copy again, must fail)",
                        [PY, "shared_library_test.py"], env={"SHARED_LIBRARY_BREAK": "copy"}, expect_fail=True,
                        fail_marks=[r"^FAIL one ", r"_ssi263_speakout/bin/", r"^ok   apart ",
                                    r"^shared library: 1 FAILED$"]))
    CHECKS.append(check("one library CONTROL (one unit's cancel lands on another, must fail)",
                        [PY, "shared_library_test.py"], env={"SHARED_LIBRARY_BREAK": "crosstalk"}, expect_fail=True,
                        fail_marks=[r"^control: the cancel for \S+ landed on \S+ in turn 5$", r"^ok   one ",
                                    r"^FAIL apart +\S+:\S+ +\d+ samples beside the others, \d+ alone$",
                                    r"^shared library: 1 FAILED$"]))
    # the Super Voice's program, fetched or imported by hand into NVDA's configuration folder (userdata_test.py,
    # nvda/shared/ssi263_userfw.py): no network, the pinned sources swapped for a disk made here; one control per rule
    # (all of it needs SUPERTOK.BIN: without it the test skips and its controls -- which must fail -- would be counted
    # failures, ten in a full run: the 0.9.5 audit)
    if os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "speech-systems-super-voice",
                                   "SUPERTOK.BIN")):
        CHECKS.append(check("0.8 user firmware: the Super Voice's download and import", [PY, "userdata_test.py"],
                            ok=lambda out: bool(re.search(r"^user data: all passed$", out, re.M))))
        for brk, cases in (("appdata", ["portable"]), ("hash", ["pinned"]), ("nomirror", ["mirror"]),
                           ("noverify", ["download", "verified"]),
                           ("zipall", ["zipbad"])):
            CHECKS.append(check("0.8 user firmware CONTROL (%s, must fail)" % brk, [PY, "userdata_test.py"],
                                env={"SSI263_USERDATA_BREAK": brk}, expect_fail=True,
                                fail_marks=[r"^FAIL  %s " % c for c in cases]
                                + [r"^ok    same ", r"^user data: %d FAILED$" % len(cases)]))
        # ... and its appdata control never reaches a person's real %APPDATA%: up to 0.9.5's draft it deleted the
        # SUPERTOK.BIN a person had downloaded.  A sentinel where theirs would be must survive; its control leaves
        # %APPDATA% as it was, and the sentinel is deleted
        CHECKS.append(check("0.8 user firmware: the appdata control leaves the real %APPDATA% alone",
                            [PY, "userdata_test.py", "--sentinel"],
                            ok=lambda out: bool(re.search(r"^user data sentinel: all passed$", out, re.M))))
        CHECKS.append(check("0.8 user firmware CONTROL (%APPDATA% as it was, must fail)", [PY, "userdata_test.py", "--sentinel"],
                            env={"USERDATA_APPDATA_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL  sentinel .* DELETED or changed$", r"^user data sentinel: 1 FAILED$"]))
    # every C function the binding calls has its signature declared (binding_sigs.py): amv_end_dropped had none, and a
    # 64-bit handle above 2^31 raised ArgumentError on every cancelled Accent-mini utterance; its control takes it back
    CHECKS.append(check("binding: every C function called has its signature declared", [PY, "binding_sigs.py"],
                        ok=lambda out: bool(re.search(r"^binding signatures: all declared$", out, re.M))))
    CHECKS.append(check("binding CONTROL (amv_end_dropped undeclared, must fail)", [PY, "binding_sigs.py"],
                        env={"BINDING_SIGS_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  amv_end_dropped: called with no signature declared$",
                                    r"^binding signatures: 1 FAILED$"]))
    # its global plugin (unified_plugin_test.py): the manual update check and its SHA256SUMS check, the 0.7 add-ons'
    # settings migrated profile by profile, the Voice panel refreshed after a firmware change; one control per rule
    CHECKS.append(check("0.8 plugin: updates, migration, panel refresh", [PY, "unified_plugin_test.py"],
                        ok=lambda out: bool(re.search(r"^unified plugin: all passed$", out, re.M))))
    for brk, case, n in (("hash", "wrong_hash", 1), ("fill", "kept_existing", 1), ("ledger", "second_run", 1),
                         ("options", "stale_choices", 1), ("revert", "switch_failed", 2),
                         ("inherit", "inherited_accent", 1), ("rollback", "save_retry", 2), ("pending", "start_retry", 1),
                         ("ready", "manual_removal", 4), ("ringkey", "ring_key", 1),
                         ("version", "preview_ledger", 1), ("context", "late_profile", 1), ("active", "other_synth", 2),
                         ("menu", "menu_2021", 1)):
        CHECKS.append(check("0.8 plugin CONTROL (%s, must fail)" % brk, [PY, "unified_plugin_test.py"],
                            env={"UNIFIED_PLUGIN_BREAK": brk}, expect_fail=True,
                            fail_marks=[r"^FAIL %s " % case, r"^ok   newer ", r"^unified plugin: %d FAILED$" % n]))
    # the downloaded update handed to NVDA's own install, or opened and its failure said (#64: os.startfile, unguarded,
    # did nothing on a portable NVDA); the control is the plugin's own switch back to os.startfile
    CHECKS.append(check("0.8 plugin CONTROL (the update opened with os.startfile, unguarded, must fail)",
                        [PY, "unified_plugin_test.py"], env={"SSI263_UPDATE_BREAK": "startfile"}, expect_fail=True,
                        fail_marks=[r"^FAIL install_nvda ", r"^FAIL install_open ", r"^ok   newer ",
                                    r"^unified plugin: 2 FAILED$"]))
# its must-fail control: 0.5.0's cancel put back on four seeds in parallel; it passes when a seed catches it (one seed
# alone missed it under this suite's load about 1 run in 6)
CHECKS.append(check("complete_fuzz CONTROL (0.5.0 cancel, must be caught)", [PY, "complete_fuzz_control.py", "150"]))
# the control's own guard: fake children that crash, mis-summarise, under-cover or hang must never count as a catch
CHECKS.append(check("complete_fuzz CONTROL guard", [PY, "complete_fuzz_control_guard.py"]))
# complete_fuzz's completion is owned (Astra, Reply 104): an utterance is complete at ITS OWN index and the done after
# it, never at the previous utterance's done.  Each control breaks that one way and must end as that error (exit 2),
# neither a pass nor an incomplete count; utterance 7 is past the five references, 0 is the first reference.  stale
# done = the old rule put back, with a done forged after each speak (a previous utterance's, landing late); timeout =
# the worker stuck inside the unit.
for what, env, marks in (
        ("stale done", {"COMPLETE_FUZZ_STALE": "1"},
         [r"^reference #0 'Yes, it works\.': CompletionError: STALE DONE accepted for index 900000: the done at "
          r"notification \d+ follows no owned index$", r"^complete_fuzz: COMPLETION NOT IDENTIFIED at reference #0 "]),
        ("missing index", {"COMPLETE_FUZZ_NO_INDEX": "7"},
         [r"CompletionError: MISSING INDEX: index 9000\d\d never reached, though \d+ done\(s\) came",
          r"^complete_fuzz: COMPLETION NOT IDENTIFIED at step \d+, #\d+ .*\(MISSING INDEX\)"]),
        ("missing done", {"COMPLETE_FUZZ_NO_DONE": "7"},
         [r"CompletionError: MISSING DONE: index 9000\d\d reached, no done after it",
          r"^complete_fuzz: COMPLETION NOT IDENTIFIED at step \d+, #\d+ .*\(MISSING DONE\)"]),
        ("reference: missing done", {"COMPLETE_FUZZ_NO_DONE": "0"},
         [r"^reference #0 'Yes, it works\.': CompletionError: MISSING DONE: index 900000 reached",
          r"^complete_fuzz: COMPLETION NOT IDENTIFIED at reference #0 "]),
        ("timeout", {"COMPLETE_FUZZ_HANG": "7"},
         [r"CompletionError: TIMEOUT: neither index 9000\d\d nor any done in 5\.0 s",
          r"^complete_fuzz: COMPLETION NOT IDENTIFIED at step \d+, #\d+ .*\(TIMEOUT\)"]),
        ("worker death", {"COMPLETE_FUZZ_KILL_WORKER": "7"},
         [r"CompletionError: WORKER DIED: the driver's worker thread",
          r"^complete_fuzz: COMPLETION NOT IDENTIFIED at step \d+.*\(WORKER DIED\)"])):
    CHECKS.append(check("complete_fuzz CONTROL (%s, must error)" % what, [PY, "complete_fuzz.py", "150", "1"],
                        env=dict({"SIM_SPEED": "10", "COMPLETE_FUZZ_WAIT_S": "5"}, **env), expect_fail=True,
                        fail_marks=marks, fail_codes=(2,)))
# the late check, apart from the phonemes at completion: the unit told idle at once from utterance 5, the Braille
# Lite's open channel speaks the rest after the done -- it must be counted late (exit 1), not pass as complete
CHECKS.append(check("complete_fuzz CONTROL (early done, must count late)", [PY, "complete_fuzz.py", "150", "1"],
                    env={"SIM_SPEED": "10", "COMPLETE_FUZZ_EARLY_DONE": "5"}, expect_fail=True,
                    fail_marks=[r"^#\d+ '.*': LATE, \d+ phonemes loaded after its completion: ",
                                r"^\d+ finished utterances checked, \d+ incomplete, [1-9]\d* late$"]))
# ... and the positive half: the same forged dones under the owned rule change nothing
CHECKS.append(check("complete_fuzz, forged dones (owned rule)", [PY, "complete_fuzz.py", "150", "1"],
                    env={"SIM_SPEED": "10", "COMPLETE_FUZZ_FORGE_DONE": "1"}))
# driver_sim.py's own copy of the rule, the same way: the old rule and forged dones put back must fail (every scenario
# then ends at once, with no audio), not pass
CHECKS.append(check("driver_sim CONTROL (stale done, must fail)", [PY, "-S", "driver_sim.py", "speakout", NVDA, "rt"],
                    env={"DRIVER_SIM_STALE": "1"}, expect_fail=True,
                    fail_marks=[r"^sample rate: .*11025 0\.00 s rms 0.*: FAILED$", r"^speakout rt: .*all ok False"]))
# the Accent-mini on MAME's 8086 core (its default since 0.7, named here explicitly; not gated before Reply 104
# because the old rule failed it on seed 3)
PC86_FUZZ = os.path.join(os.path.dirname(HERE), "dist", "blazie-lib", "x64", "pc86.dll")
if os.path.isfile(PC86_FUZZ):
    CHECKS.append(check("complete_fuzz accent on the MAME 8086 core", [PY, "complete_fuzz.py", "150", "3"],
                        env={"SIM_SPEED": "10", "COMPLETE_FUZZ_SYNTH": "accent", "SSI263_ACCENT_CORE": "mame",
                             "SSI263_PC86_DLL": PC86_FUZZ}))
# the premature completion replayed (complete_fuzz seed 4's miscount; on MAME the seed-4 record no longer makes it, so
# the replay is golden/premature_history_mame.jsonl, the same miscount found on MAME: premature_record.py): the cut
# line must be spoken whole on both hosts; with 0.6.0's busy() put back it must end at its comma again
CHECKS.append(check("premature completion replay", [PY, "premature_replay.py"]))
# (with the kept-line release off: since 0.9.5 the native host's lockstep cancel releases a kept line, and the miscount
# this replay recorded no longer arises there -- the control is about the old busy())
CHECKS.append(check("premature completion replay CONTROL (0.6.0 busy, must be cut)", [PY, "premature_replay.py"],
                    env={"PREMATURE_REPLAY_OLD": "1", "BL_KEPT_LINE_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL +native +30 ms blocks +CUT 3 of 13 phonemes at done, 8 MORE after: W UH1 N$",
                                r"^FAIL +pipe +30 ms blocks +CUT 3 of 13 phonemes at done, 8 MORE after: W UH1 N$",
                                r"^premature replay: 2 FAILED$"]))
# ... and a busy() that is never false must fail every case, not pass on the phonemes it collected (Astra, Reply 100)
CHECKS.append(check("premature completion replay CONTROL (never done, must fail)", [PY, "premature_replay.py"],
                    env={"PREMATURE_REPLAY_NEVER": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL +native +30 ms blocks +NEVER DONE", r"^FAIL +pipe +0.5 ms polling +NEVER DONE",
                                r"^premature replay: 6 FAILED$"]))
# ... and clean runs that never complete must not feed the latency comparison or the two-line reference (Astra, 101)
CHECKS.append(check("premature completion replay CONTROL (clean never done, must fail)", [PY, "premature_replay.py"],
                    env={"PREMATURE_REPLAY_NEVER": "clean"}, expect_fail=True,
                    fail_marks=[r"^FAIL +native +a clean utterance NEVER DONE",
                                r"^FAIL +pipe +the two-line reference NEVER DONE", r"^premature replay: 4 FAILED$"]))
# and this runner's own must-fail judgement: silent exits, native crashes, tracebacks, missing marks never count
CHECKS.append(check("run_tests control judgement", [PY, "run_tests_guard.py"]))
# ... and --quick's choice: keeping the controls, or losing a check, must each fail it
CHECKS.append(check("run_tests --quick CONTROL (the controls kept, must fail)", [PY, "run_tests_guard.py"],
                    env={"RUN_TESTS_QUICK_BREAK": "keep"}, expect_fail=True,
                    fail_marks=[r"^ok +quick mode runs every check", r"^FAIL quick mode runs no control: not so for",
                                r"^control judgement: 1 FAILED$"]))
CHECKS.append(check("run_tests --quick CONTROL (a check lost, must fail)", [PY, "run_tests_guard.py"],
                    env={"RUN_TESTS_QUICK_BREAK": "drop"}, expect_fail=True,
                    fail_marks=[r"^FAIL quick mode runs every check: not so for 1,", r"^ok +quick mode runs no control",
                                r"^control judgement: 1 FAILED$"]))
# ... and the run itself is neither seen nor heard, and leaves nothing running (run_tests_quiet.py: a small run
# through the real main(), started as a person starts one, from the desktop on the screen).  Its tone of one step,
# 88 dB down, is played on purpose (plays): the meter reads it and nobody hears it.  The controls: the run left on
# the desktop it was started from; what a check played never asked about; a check ended alone, in no job of its own;
CHECKS.append(check("run_tests: a run is neither seen nor heard, nothing left running", [PY, "run_tests_quiet.py"],
                    plays=True))
CHECKS.append(check("run_tests quiet CONTROL (the run on the desktop it was started from, must fail)",
                    [PY, "run_tests_quiet.py"], env={"RUN_TESTS_QUIET_BREAK": "desk"}, expect_fail=True, plays=True,
                    # (box too: no box is put up in front of a person)
                    fail_marks=[r"^FAIL desk .* ran on 'Default'$", r"^ok +tree ", r"^FAIL box ", r"^ok +left ",
                                r"^ok +errors ", r"^quiet: 2 FAILED$"]))
if SOUND_CARD:                      # (without one nothing can be played, and the test says so)
    CHECKS.append(check("run_tests quiet CONTROL (what a check played never asked about, must fail)",
                        [PY, "run_tests_quiet.py"], env={"RUN_TESTS_QUIET_BREAK": "heard"}, expect_fail=True,
                        plays=True, fail_marks=[r"^ok +desk ", r"^FAIL heard .*PASSED, unheard$", r"^ok +allowed ",
                                                r"^ok +tree ", r"^quiet: 1 FAILED$"]))
CHECKS.append(check("run_tests quiet CONTROL (a check ended alone, in no job of its own, must fail)",
                    [PY, "run_tests_quiet.py"], env={"RUN_TESTS_QUIET_BREAK": "tree"}, expect_fail=True, plays=True,
                    # (with a sound card heard and listened too: a check's programs are known by its job)
                    fail_marks=[r"^ok +desk ", r"^FAIL tree .*STILL RUNNING$", r"^ok +box ", r"^FAIL left .*NOT named",
                                r"^quiet: [24] FAILED$"]))
# ... a check that stands still never asked what box it has up; Windows' own boxes (a program that cannot start, a
# crash) left on for the checks
CHECKS.append(check("run_tests quiet CONTROL (a check out of time never asked what it waits at, must fail)",
                    [PY, "run_tests_quiet.py"], env={"RUN_TESTS_QUIET_BREAK": "box"}, expect_fail=True, plays=True,
                    fail_marks=[r"^ok +desk ", r"^ok +tree ", r"^FAIL box .*NOT said", r"^ok +errors ",
                                r"^quiet: 1 FAILED$"]))
if SOUND_CARD:                      # ... and the listening never started: a run not listened to has not passed
    CHECKS.append(check("run_tests quiet CONTROL (the run never listened to, must fail)",
                        [PY, "run_tests_quiet.py"], env={"RUN_TESTS_QUIET_BREAK": "deaf"}, expect_fail=True,
                        plays=True, fail_marks=[r"^ok +desk ", r"^FAIL heard .*PASSED, unheard$", r"^ok +tree ",
                                                r"^FAIL listened .*NOT listened to: the run fails for it$",
                                                r"^quiet: 2 FAILED$"]))
CHECKS.append(check("run_tests quiet CONTROL (Windows' own boxes left on, must fail)",
                    [PY, "run_tests_quiet.py"], env={"RUN_TESTS_QUIET_BREAK": "errors"}, expect_fail=True, plays=True,
                    fail_marks=[r"^ok +desk ", r"^ok +box ", r"^FAIL errors .* are ON$", r"^quiet: 1 FAILED$"]))
CHECKS.append(check("slider_fuzz", [PY, "slider_fuzz.py", "150", "7"], env={"SIM_SPEED": "10"}))
CHECKS.append(check("cut_test", [PY, "cut_test.py"], env={"CUTS": "0.1", "CUT_REPS": "2"},
                    ok=lambda out: re.search(r"tail bug in 0 of", out) is not None))
# Every voice on every platform (Tomi: a green suite that hides a broken integration is worse than a red one -- 0.7.0
# passed while Linux and Android lacked three voices): voices.c's voices, by id, on NVDA (the built add-ons' drivers),
# SAPI (the stage's voices.txt and ssi263speech.dll), Linux (sd_voices.c and build_linux.sh's engines; the binary on
# Linux, tools/linux_tests.sh) and Android (SsiEngine.kt through ssa_engine.c and build_android.sh's engines), and the
# Braille Lite's run ahead and number words on each.  Every platform is required here: the add-ons and the SAPI stage
# are built for this suite, the Linux and Android sides read from their sources.  Each control drops one cell from one
# platform's discovered list and must fail naming exactly that cell.
# #37: the emulator apps save a unit's state whole or not at all -- none calls emu_save() itself, only
# emu_save_whole(); the control reads the Windows app's first save as it was
_EMU_SAVES = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_emu_saves.py")]
CHECKS.append(check("emulator apps: every save of a unit's state whole or not at all (#37)", _EMU_SAVES))
CHECKS.append(check("emulator apps: saves CONTROL (the Windows app's first save as it was, must fail)", _EMU_SAVES,
                    env={"EMU_SAVES_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL main_win\.c +saves in place with emu_save\(\) at line \d+$",
                                r"^ok +main_linux\.c ", r"^ok +main_gtk\.c ", r"^emulator saves: 1 FAILED$"]))
UNIFORM = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_uniform.py"),
           "--require", "nvda,sapi,linux,android"]
CHECKS.append(check("uniform: every voice on every platform", UNIFORM))
CHECKS.append(check("uniform CONTROL (Android lacks the Speak-Out, must fail)", UNIFORM,
                    env={"SSI263_UNIFORM_DROP": "android:speakout:speakout"}, expect_fail=True,
                    fail_marks=[r"^Speak-Out +yes +yes +yes +NO +$",
                                r"^MISSING  Speak-Out \[speakout:speakout\] on Android$",
                                # (NVDA ok, whole or with a port listed in check_uniform.py's PENDING)
                                r"^ok +NVDA: \d+ of \d+ voices", r"^gap +Android: (\d+) of (?!\1)\d+ voices",
                                r"^uniform: 1 gap$"]))
CHECKS.append(check("uniform CONTROL (Linux lacks the Spanish number words, must fail)", UNIFORM,
                    env={"SSI263_UNIFORM_DROP": "linux:blazie:blazie_es:numbers"}, expect_fail=True,
                    fail_marks=[r"^  number words: Braille Lite 2000 \(Spanish\) +yes +yes +NO +yes +$",
                                r"^MISSING  number words for Braille Lite 2000 \(Spanish\) \[blazie:blazie_es\] on "
                                r"Linux: dropped by SSI263_UNIFORM_DROP$", r"^uniform: 1 gap$"]))
# ... and the order: the Sounding Board right under the Speak-Out in each platform's list (Tomi, 2026-10-25)
CHECKS.append(check("uniform CONTROL (SAPI lists the Sounding Board last, must fail)", UNIFORM,
                    env={"SSI263_UNIFORM_ORDER_BREAK": "sapi"}, expect_fail=True,
                    fail_marks=[r"^ORDER  speakout:soundingboard is not listed right after speakout:speakout on SAPI "
                                r"\(after it: accentmini:mini\)$", r"^ok +Android: ", r"^uniform: 1 gap$"]))
CHECKS.append(check("uniform CONTROL (Android lists the Sounding Board last, must fail)", UNIFORM,
                    env={"SSI263_UNIFORM_ORDER_BREAK": "android"}, expect_fail=True,
                    fail_marks=[r"^ORDER  speakout:soundingboard is not listed right after speakout:speakout on "
                                r"Android \(after it: mockingboard:mockingboard\)$", r"^ok +SAPI: ", r"^uniform: 1 gap$"]))
SAPI_SERVE_TEST = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_serve.py")
CHECKS.append(check("SAPI pipe server", [PY, SAPI_SERVE_TEST]))
# The three SAPI tests' reference server runs 0.7.0's Python drivers over this tree's chip (legacy_drivers.py: the
# old-driver/current-chip integration reference), not nvda/dist's, which since
# 0.7.5 are the native ones (Astra, Reply 141); each test checks that first (sapi/reference_drivers.py).  Pointed at
# nvda/dist, each must fail there, on the modules and the native library it then loads.
REF_MARK = r"^FAIL reference: NOT 0\.7\.0's Python drivers: .*modules not from the legacy folder.*ssi263speech\.dll"
CHECKS.append(check("SAPI pipe server CONTROL (on nvda/dist's native drivers, must fail)",
                    [PY, SAPI_SERVE_TEST, "--run-ahead-only"], env={"SSI263_SAPI_REF_BREAK": "dist"}, expect_fail=True,
                    fail_marks=[REF_MARK, r"^serve: 1 FAILED$"]))
# its run-ahead checks (the dialog's "Run the unit ahead"): the setting dropped on its way to the driver must fail the
# "reaches the unit" and "changes the audio" checks; the unit never cancelled must fail the cancel checks (the
# cancelled text runs on into the next line)
if os.path.isdir(os.path.join(os.path.dirname(HERE), "dist", "blazie-build")):
    CHECKS.append(check("SAPI pipe server run ahead CONTROL (the setting dropped, must fail)",
                        [PY, SAPI_SERVE_TEST, "--run-ahead-only"], env={"SSI263_SAPI_IGNORE_RUN_AHEAD": "1"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL run ahead reaches the Braille Lite unit: run_ahead 0 at its says",
                                    r"^FAIL blazie:blazie +run ahead changes the audio",
                                    r"^FAIL blazie:blazie_es +run ahead changes the audio",
                                    r"^serve \(run ahead only\): 3 FAILED$"]))
    CHECKS.append(check("SAPI pipe server run ahead CONTROL (the unit never cancelled, must fail)",
                        [PY, SAPI_SERVE_TEST, "--run-ahead-only"], env={"SSI263_SAPI_NO_UNIT_CANCEL": "1"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL blazie:blazie +run ahead, cancel .* its phonemes NOT its own",
                                    r"^FAIL blazie:blazie_es +run ahead, cancel .* its phonemes NOT its own",
                                    # 2 or more: how much of the cancelled line runs on depends on the load, so its
                                    # phonemes with and without run ahead can differ too
                                    r"^serve \(run ahead only\): \d+ FAILED$"]))
# The SAPI engine's native voices (0.7.5: no Python): ssi263speech.dll (src/csrc/voices.h) through the native serve
# host, which maps settings with the SAPI DLL's own code (sapi/ssi_native.c), against the pipe server above -- the
# 0.7.0 engine -- byte for byte over the same wire, 64- and 32-bit: texts with numbers and money, SAPI's rates and
# pitches, the voices in turn, the dialog's settings, every sample rate, a cancel and the utterance after it, the
# Braille Lite's number words with no value, on and off; the Mockingboard, which 0.7.0 never had, held to itself (both
# widths byte-identical, voiced, its rates, pitches, cancel and sample rates, the dialog leaving it alone).  Its
# controls: the dialog's settings dropped, English and Spanish swapped, the drivers' number words off, the Braille
# Lite's number-words setting ignored, the Mockingboard's firmware missing.
SAPI_NATIVE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_native.py")
if os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "build", "win", "x86", "ssi263_serve.exe")):
    CHECKS.append(check("SAPI native voices = the Python server, byte for byte", [PY, SAPI_NATIVE]))
    # a voice no package carries (the Super Voice): its token's DataPath spoken from, a token whose program is gone
    # refused (test_sapi_datapath.py, the -Dev stage's harness); and the settings program's data folders, Panthera's
    # system (test_sapi_data.py: the root's order and two passes, the move's plans, the program read from a file,
    # a disk, a zip and a download).  One control per rule
    SAPI_DP = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_sapi_datapath.py")
    SAPI_DATA = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_sapi_data.py")
    # (the DataPath cases and the program's extraction need SUPERTOK.BIN: without it they skip, and their controls --
    # which must fail -- would pass and be counted failures: gated on the file, as the Android and Super Voice ones are)
    _sv_bin = os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware",
                                          "speech-systems-super-voice", "SUPERTOK.BIN"))
    if os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "nvda", "dist", "sapi-dev", "x64",
                                   "sapi_harness.exe")):
        CHECKS.append(check("SAPI data folders: order, two passes, moves, the program read", [PY, SAPI_DATA]))
        for brk, cases in ((("onepass", ["twopass"]), ("movenvda", ["plans"]))
                           + ((("nozip", ["extract", "zipbad"]), ("zipall", ["zipbad"]), ("hash", ["download"]))
                              if _sv_bin else ())):
            CHECKS.append(check("SAPI data folders CONTROL (%s, must fail)" % brk, [PY, SAPI_DATA],
                                env={"SSI263_SAPI_DATA_BREAK": brk}, expect_fail=True,
                                fail_marks=[r"^FAIL  %s " % c for c in cases]
                                + [r"^ok    order ", r"^sapi data: %d FAILED$" % len(cases)]))
        # "Move voices for all users": register.ps1's real -MigrateData block on temporary folders (test_sapi_move.py)
        SAPI_MOVE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_sapi_move.py")
        CHECKS.append(check("SAPI move: into an empty folder, nothing moved refused, links refused", [PY, SAPI_MOVE],
                            ok=lambda out: bool(re.search(r"^sapi move: all passed$", out, re.M))))
        for brk, cases in (("move-skip", ["empty", "nothing"]), ("move-links", ["links"])):
            CHECKS.append(check("SAPI move CONTROL (%s, must fail)" % brk, [PY, SAPI_MOVE],
                                env={"SSI263_SAPI_REGISTER_BREAK": brk}, expect_fail=True,
                                fail_marks=[r"^FAIL  %s " % c for c in cases]
                                + [r"^ok    plain ", r"^sapi move: %d FAILED$" % len(cases)]))
        CHECKS.append(check("SAPI data folders CONTROL (the bare -Register it was, must fail)", [PY, SAPI_DATA],
                            env={"SSI263_SAPI_SETTINGS_BREAK": "register-root"}, expect_fail=True,
                            fail_marks=[r"^FAIL  register ", r"^ok    order ", r"^sapi data: 1 FAILED$"]))
        if _sv_bin:
            CHECKS.append(check("SAPI: a voice no package carries, spoken from its token's DataPath", [PY, SAPI_DP]))
            CHECKS.append(check("SAPI DataPath CONTROL (a token without its program taken, must fail)",
                                [PY, SAPI_DP, "--control"], expect_fail=True,
                                fail_marks=[r"^FAIL  x64: refused without its program",
                                            r"^ok    x64: speaks from its DataPath", r"^sapi datapath: 2 FAILED$"]))
            # ... a program there that is not the known one refused at the token; no other unit speaking for it
            for flag, case, what in (("--control-sha", "wrong program refused", "the file's presence alone"),
                                     ("--control-fallback", "no other unit speaks for it", "another unit taken")):
                CHECKS.append(check("SAPI DataPath CONTROL (%s, must fail)" % what, [PY, SAPI_DP, flag],
                                    expect_fail=True,
                                    fail_marks=[r"^FAIL  x64: %s" % case, r"^FAIL  x86: %s" % case,
                                                r"^ok    x64: speaks from its DataPath", r"^sapi datapath: 2 FAILED$"]))
    # the stage's firmware list never names a file no package carries (the Super Voice's); its control lists it
    SAPI_STAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_stage_files.py")
    CHECKS.append(check("SAPI stage: no never-shipped firmware listed", [PY, SAPI_STAGE]))
    CHECKS.append(check("SAPI stage CONTROL (the Super Voice's file listed, must fail)", [PY, SAPI_STAGE],
                        env={"SSI263_SERVE_BREAK": "userdata"}, expect_fail=True,
                        fail_marks=[r"^FAIL  never staged: the Super Voice's file +speech-systems-super-voice/",
                                    r"^ok    the shipped voices' files listed", r"^stage files: 1 FAILED$"]))
    CHECKS.append(check("SAPI native voices CONTROL (the reference on nvda/dist's native drivers, must fail)",
                        [PY, SAPI_NATIVE, "--only", "rate11", "--arch", "x64"], env={"SSI263_SAPI_REF_BREAK": "dist"},
                        expect_fail=True, fail_marks=[REF_MARK, r"^native: 1 FAILED$"]))
    CHECKS.append(check("SAPI native voices CONTROL (the dialog's settings dropped, must fail)",
                        [PY, SAPI_NATIVE, "--only", "dialog", "--arch", "x64"], env={"SSI263_SERVE_BREAK": "setting"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF dialog  x64 blazie:blazie text 0 ", r"^DIFF dialog  x64 blazie:blazie_es text 0 ",
                                    r"^DIFF dialog  x64 accentmini:sa text 0 ", r"^native: \d+ FAILED$"]))
    # ... and on the native-only voices: the German, Italian and Slovak units' own inflection dropped with them (the
    # Mockingboards, with nothing in the dialog, stay right)
    CHECKS.append(check("SAPI native-only voices CONTROL (the dialog's settings dropped, must fail)",
                        [PY, SAPI_NATIVE, "--only", "own", "--arch", "x64"], env={"SSI263_SERVE_BREAK": "setting"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL own x64 blazie:blazie_de dialog settings, default: the SAME",
                                    r"^FAIL own x64 blazie:blazie_it dialog settings, default: the SAME",
                                    r"^FAIL own x64 blazie:blazie_sk dialog settings, default: the SAME",
                                    r"^native only mockingboard:mockingboard: (\d+) of \1 checks right",
                                    r"^native: \d+ FAILED$"]))
    CHECKS.append(check("SAPI native voices CONTROL (English and Spanish swapped, must fail)",
                        [PY, SAPI_NATIVE, "--only", "default", "--arch", "x64"], env={"SSI263_SERVE_BREAK": "voice"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF default x64 blazie:blazie text 0 ", r"^DIFF default x64 blazie:blazie_es text 0 ",
                                    r"^native: \d+ FAILED$"]))
    CHECKS.append(check("SAPI native voices CONTROL (the number words off, must fail)",
                        [PY, SAPI_NATIVE, "--only", "default", "--arch", "x64"], env={"SSI263_SERVE_BREAK": "numbers"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF default x64 blazie:blazie text 1 ", r"^DIFF default x64 blazie:blazie_es text 1 ",
                                    r"^DIFF default x64 accentmini:sa text 1 ", r"^native: \d+ FAILED$"]))
    # the dialog's "Read numbers as words" (BrailleLiteNumbers 0, --bl-numbers 0) ignored by the native host: both
    # Braille Lite voices keep their number words and differ from the reference with them off; the Accent stays the same
    CHECKS.append(check("SAPI native voices CONTROL (BrailleLiteNumbers ignored, must fail)",
                        [PY, SAPI_NATIVE, "--only", "blnum0", "--arch", "x64"], env={"SSI263_SERVE_BREAK": "bl-numbers"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF blnum0  x64 blazie:blazie text 4 ", r"^DIFF blnum0  x64 blazie:blazie_es text 2 ",
                                    r"^native: 1 of 3 utterances byte-identical", r"^native: 2 FAILED$"]))
    # every voice listed on both widths, the Mockingboard (no Python reference: held to itself, test_native's "own")
    # among them: its firmware left out of a copy of the folder, the listing must fail naming it on each width -- a
    # request for it would otherwise quietly speak the first voice there
    CHECKS.append(check("SAPI native voices CONTROL (the Mockingboard's firmware missing, must fail)",
                        [PY, SAPI_NATIVE, "--only", "own"], env={"SSI263_NATIVE_WITHOUT": "mockingboard:mockingboard"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL listing x64: mockingboard:mockingboard is not offered ",
                                    r"^FAIL listing x86: mockingboard:mockingboard is not offered ",
                                    r"; native only: mockingboard:early, blazie:blazie_de, blazie:blazie_it, blazie:blazie_sk, smartalk:smartalk, synphonix:vest$", r"^native: 2 FAILED$"]))
    # ... and the early one's (disk 1's text-to-speech, mockingboard-tts-early.bin): named alone, 1.1 still checked
    CHECKS.append(check("SAPI native voices CONTROL (the early Mockingboard's firmware missing, must fail)",
                        [PY, SAPI_NATIVE, "--only", "own"], env={"SSI263_NATIVE_WITHOUT": "mockingboard:early"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL listing x64: mockingboard:early is not offered ",
                                    r"^FAIL listing x86: mockingboard:early is not offered ",
                                    r"; native only: mockingboard:mockingboard, blazie:blazie_de, blazie:blazie_it, blazie:blazie_sk, smartalk:smartalk, synphonix:vest$",
                                    r"^native only mockingboard:mockingboard: (\d+) of \1 checks right",
                                    r"^native: 2 FAILED$"]))
    # the number words alone, on random texts: the driver's _numbers against bl_numbers (English, and Spain's Spanish)
    CHECKS.append(check("bl_voice number words = the driver's, 5000 random texts",
                        [PY, "voice_text_equiv.py", "5000", "1", "--numbers"]))
    CHECKS.append(check("bl_voice number words CONTROL (the driver's _numbers skipped, must fail)",
                        [PY, "voice_text_equiv.py", "2000", "1", "--numbers"], env={"VOICE_TEXT_BREAK": "numbers"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF ", r"^(?!2000 )\d+ of 2000 texts give the unit the same bytes"]))
    # a folding unit's numbers past twelve digits (bl_languages.txt's trillions = fold), on random texts: the
    # driver's _trillions against bl_trillions, and the driver's _folds read from its bl.dll (Hungarian folds,
    # Russian not)
    # a unit whose own reader repeats digits around commas (bl_languages.txt's commas = repeat: the Spanish one): the
    # driver's _commas against bl_voice.c's guard on random texts, the number words on and off, and the driver's
    # _commas_fault read from its bl.dll
    CHECKS.append(check("bl_voice comma guard = the driver's, 5000 random texts",
                        [PY, "voice_text_equiv.py", "5000", "1", "--commas"]))
    CHECKS.append(check("bl_voice comma guard CONTROL (the driver's _commas skipped, must fail)",
                        [PY, "voice_text_equiv.py", "2000", "1", "--commas"], env={"VOICE_TEXT_BREAK": "commas"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF ", r"^(?!2000 )\d+ of 2000 texts give the unit the same bytes"]))
    # a unit that names symbols with punctuation none (bl_languages.txt's symbols: the Spanish and Portuguese ones,
    # #68): the driver's _symbols against bl_voice.c's guard on random texts, and the driver's _named_symbols read
    # from its bl.dll
    CHECKS.append(check("bl_voice symbol guard = the driver's, 5000 random texts",
                        [PY, "voice_text_equiv.py", "5000", "1", "--symbols"]))
    CHECKS.append(check("bl_voice symbol guard CONTROL (the driver's _symbols skipped, must fail)",
                        [PY, "voice_text_equiv.py", "2000", "1", "--symbols"], env={"VOICE_TEXT_BREAK": "symbols"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF ", r"^(?!2000 )\d+ of 2000 texts give the unit the same bytes"]))
    CHECKS.append(check("bl_voice trillions = the driver's, 5000 random texts",
                        [PY, "voice_text_equiv.py", "5000", "1", "--trillions"]))
    CHECKS.append(check("bl_voice trillions CONTROL (the driver's _trillions skipped, must fail)",
                        [PY, "voice_text_equiv.py", "2000", "1", "--trillions"], env={"VOICE_TEXT_BREAK": "trillions"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF ", r"^(?!2000 )\d+ of 2000 texts give the unit the same bytes"]))
    # the Arabic (UAE) unit's text (BLV_CP864AR, the driver's blazie_text_18) on random texts: Arabic letters and
    # forms, vowel marks, tatweel, hamza, digits -- the driver against bl_voice; the control keeps the marks
    CHECKS.append(check("bl_voice Arabic text = the driver's, 5000 random texts",
                        [PY, "voice_text_equiv.py", "5000", "1", "--arabic"]))
    CHECKS.append(check("bl_voice Arabic text CONTROL (the driver keeps the vowel marks, must fail)",
                        [PY, "voice_text_equiv.py", "2000", "1", "--arabic"], env={"VOICE_TEXT_BREAK": "arabic"},
                        expect_fail=True,
                        fail_marks=[r"^DIFF ", r"^(?!2000 )\d+ of 2000 texts give the unit the same bytes"]))
# ... and the SAPI engine DLL itself, driven through SAPI's own interface (ISpTTSEngine, an engine site of the test's)
# with nothing registered (sapi\build.ps1 -Dev's harness): every case byte-identical to the Python server, the
# declared rate, bookmarks, SAPI's abort, BrailleLiteNumbers with no value, 1 and 0 (the Mockingboard against the
# native host instead); its controls (English and Spanish swapped, the Mockingboard spoken by the Braille Lite, the
# dialog's settings dropped, BrailleLiteNumbers 0 ignored) run in the same check and must be caught
SAPI_ENGINE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_sapi_engine.py")
if os.path.isfile(os.path.join(os.path.dirname(HERE), "dist", "sapi-dev", "x86", "sapi_harness.exe")):
    CHECKS.append(check("SAPI engine DLL = the Python server, through SAPI's interface", [PY, SAPI_ENGINE]))
    # a bookmark on a voice whose unit takes its own index mark: with every voice's marks estimated (voices.c's
    # SSV_MARKS_ESTIMATE) those voices speak the joined text's very bytes, and their cases must fail
    CHECKS.append(check("SAPI engine DLL CONTROL (a bookmark: every voice's marks estimated, must fail)",
                        [PY, SAPI_ENGINE, "--bookmarks", "--arch", "x64"], env={"SSV_MARKS_ESTIMATE": "1"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL x64 blazie:blazie bookmark .*the SAME bytes: no mark reached the unit",
                                    r"^FAIL x64 speakout:speakout bookmark .*the SAME bytes",
                                    r"^FAIL x64 accentmini:sa bookmark .*the SAME bytes",
                                    r"^FAIL x64 accentmini:mini bookmark .*the SAME bytes"]))
    CHECKS.append(check("SAPI engine DLL CONTROL (the reference on nvda/dist's native drivers, must fail)",
                        [PY, SAPI_ENGINE, "--arch", "x64"], env={"SSI263_SAPI_REF_BREAK": "dist"},
                        expect_fail=True, fail_marks=[REF_MARK, r"^sapi engine: 1 FAILED$"]))
    # ... and what SAPI asks beyond plain text (sapi/test_sapi_requests.py): a site that takes part of a Write or
    # none (Windows 7), the program's volume, a fragment's rate, volume and pitch, <spell>, a skip request, and when
    # each bookmark's event arrives; the engine held to itself.  One control per fix: the bug put back in every
    # request (the development DLL's SSI263_SAPI_TEST_BREAK)
    SAPI_REQUESTS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_sapi_requests.py")
    CHECKS.append(check("SAPI engine DLL: partial writes, markup, spell, skip, bookmarks", [PY, SAPI_REQUESTS]))
    # ... and "Lift line starts" on SAPI: Off, Predictive or Always (sapi/line_lift.h).  The rule on runs measured
    # under NVDA's SAPI 5 driver, and the engine through the harness -- two of its cases timed to the millisecond
    # (a request made 175 ms after the end of the last one's sound), so it runs alone.  The controls: one request in
    # the band is reading on already; a request SAPI had queued is not looked for; the voice is never told
    SAPI_LIFT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_sapi_lift.py")
    CHECKS.append(check("SAPI engine DLL: lift line starts, Off, Predictive or Always", [PY, SAPI_LIFT], alone=True))
    for brk, what, marks in (
            ("lift-one", "one request just after the end is reading on already",
             [r"^FAIL x64 rule: a read of twelve lines, the first two lifted: L-----------",
              r"^FAIL x64 rule: one move in the band is still lifted",
              r"^FAIL x64 timed: one request just after the end is still Always's", r"^sapi lift: 9 FAILED$"]),
            ("lift-queued", "a request SAPI had queued is not looked for",
             [r"^FAIL x64 rule: a request SAPI had queued is flat at once: LLL",
              r"^FAIL x64 a request queued behind the first: Predictive's is flat", r"^sapi lift: 2 FAILED$"]),
            ("lift-untold", "the voice never told of a lifted request",
             [r"^FAIL x64 a request queued behind the first: Predictive's is flat",
              r"^FAIL x64 timed: the second in a row just after the end is flat", r"^sapi lift: 2 FAILED$"])):
        CHECKS.append(check("SAPI engine DLL lift CONTROL (%s, must fail)" % what, [PY, SAPI_LIFT, "--arch", "x64"],
                            env={"SSI263_SAPI_LIFT_BREAK": brk}, expect_fail=True, alone=True, fail_marks=marks))
    # every voice spoken from an install folder named in another script on a volume without 8.3 names (Panthera's
    # audit, P27: no ANSI form, every voice silent); skipped where no volume here has them off.  The control passes
    # the ANSI form alone, as it was
    SAPI_FOLDER = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_install_folder.py")
    for _arch in ("x64", "x86"):                # one check each: every voice, from two folder names, in 240 s
        CHECKS.append(check("SAPI engine DLL: an install folder named outside the code page (%s)" % _arch,
                            [PY, SAPI_FOLDER, "--arch", _arch]))
    CHECKS.append(check("SAPI engine DLL: install folder CONTROL (the ANSI form alone, must fail)",
                        [PY, SAPI_FOLDER, "--arch", "x64"], env={"SSI263_SAPI_PATH_BREAK": "ansi"}, expect_fail=True,
                        fail_marks=[r"^FAIL x64 blazie:blazie +from a folder", r"^install folder: \d+ FAILED$"],
                        ok=None))
    # a folder named in the code page whose ANSI bytes are also UTF-8 ("Ã©" on Windows-1252): bl_fopen.h read them
    # as UTF-8 and opened another name (a review of P27's fix); the control hands on the ANSI form wherever it is
    CHECKS.append(check("SAPI engine DLL: install folder CONTROL (the ANSI form wherever there is one, must fail)",
                        [PY, SAPI_FOLDER, "--arch", "x64"], env={"SSI263_SAPI_PATH_BREAK": "ansi-first"},
                        expect_fail=True,
                        fail_marks=[r"^ok +x64 blazie:blazie +from a folder named '\\u0416",
                                    r"^FAIL x64 blazie:blazie +from a folder named '(?!\\u0416)",
                                    r"^install folder: \d+ FAILED$"], ok=None))
    for brk, what, marks in (
            ("partial-write", "each block written once, what SAPI took not looked at",
             [r"^FAIL x64 writes: at most 1000 bytes of each Write taken", r"^FAIL x64 writes: each block refused twice",
              r"^sapi requests: 2 FAILED$"]),
            ("count-trusted", "a count Write never filled in read as nothing taken (System.Speech, 0.9.2 to 0.9.6)",
             [r"^FAIL x64 writes: everything taken, the count never filled in", r"^sapi requests: 1 FAILED$"]),
            ("deadline-wall", "the deadline counts the time SAPI takes",
             [r"^FAIL x64 the deadline does not count time SAPI takes", r"^sapi requests: 1 FAILED$"]),
            ("markup", "no fragment's rate, volume or pitch looked at, nor the program's volume",
             [r"^FAIL x64 rate: a fragment's \+4 is the program's \+4", r"^FAIL x64 volume: the program's 50 halves",
              # (four: it was five while a bookmark inside an utterance came after it -- with no pitch looked at,
              # "bookmark between two unit utterances" has no two utterances, and that bookmark is now in place)
              r"^FAIL x64 pitch: a change inside a request", r"^sapi requests: 4 FAILED$"]),
            ("spell", "a <spell> spoken as the word",
             [r"^FAIL x64 spell \(English\)", r"^FAIL x64 spell \(Spanish\)", r"^FAIL x64 spell: not the word",
              r"^sapi requests: 3 FAILED$"]),
            ("skip", "a skip request never looked at",
             [r"^FAIL x64 skip \+1: answered 1", r"^FAIL x64 skip -1: answered -1", r"^FAIL x64 skip \(5 asked",
              r"^sapi requests: 7 FAILED$"]),
            ("marks-end", "every bookmark sent after all the audio",
             [r"^FAIL x64 bookmark before the text: before any audio", r"^FAIL x64 bookmark between two unit utterances",
              r"^FAIL x64 JAWS: each bookmark arrives at its place", r"^sapi requests: 3 FAILED$"]),
            ("marks-late", "a bookmark inside a unit utterance sent after the utterance's audio",
             [r"^FAIL x64 JAWS: each bookmark arrives at its place .*late by [1-9]", r"^sapi requests: 1 FAILED$"]),
            ("silence", "a <silence> dropped (#42)",
             [r"^FAIL x64 silence: <silence msec=1000/> between two texts", r"^FAIL x64 silence: one before the text",
              r"^sapi requests: 2 FAILED$"]),
            ("silence-noabort", "an abort not looked at in a <silence>",
             [r"^FAIL x64 silence: an abort in a 3 s silence ends it: 3\.00 s", r"^sapi requests: 1 FAILED$"])):
        CHECKS.append(check("SAPI engine DLL requests CONTROL (%s, must fail)" % what,
                            [PY, SAPI_REQUESTS, "--arch", "x64"], env={"SSI263_SAPI_REQUESTS_BREAK": brk},
                            expect_fail=True, fail_marks=marks))
# the SAPI settings' Check for updates (sapi/updates.ps1, the NVDA add-on's rules in PowerShell 2.0's dialect) on
# GitHub's shapes, no network; its controls offer a draft and take any download
SAPI_UPDATES = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_updates.ps1")
PS = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SAPI_UPDATES]
CHECKS.append(check("SAPI settings: Check for updates", PS))
CHECKS.append(check("SAPI settings: Check for updates CONTROL (drafts offered, must fail)", PS,
                    env={"SSI263_UPDATES_BREAK": "drafts"}, expect_fail=True,
                    fail_marks=[r"^FAIL drafts and prereleases are never offered ", r"^ok +the checksum file's entry ",
                                r"^sapi updates: 4 FAILED$"]))
CHECKS.append(check("SAPI settings: Check for updates CONTROL (any download taken, must fail)", PS,
                    env={"SSI263_UPDATES_BREAK": "hash"}, expect_fail=True,
                    fail_marks=[r"^FAIL a download that does not match is refused ", r"^sapi updates: 1 FAILED$"]))
# the SAPI settings dialog's Save-Setting (#39: New-Item -Force on the existing key emptied it, every other setting with
# it), run from settings.ps1 itself on a throwaway key; the control makes the key with -Force every time, as it was
SAPI_SAVE = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_settings_save.ps1")]
# the settings dialog's access keys, each its own (#40: Unregister and Check for updates both had U, and Alt+U from the
# voice list clicked Unregister); the control reads Unregister's as it was
SAPI_KEYS = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_mnemonics.py")]
# each SAPI voice registered in its own language (#41: 17 Braille Lites were US English), register.ps1's Language-Code
# on every language of the built voice list, held to Windows' culture data; the control puts the four-language table back
_SAPI_VOICES = os.path.join(os.path.dirname(HERE), "dist", "sapi", "voices.txt")
if os.path.isfile(_SAPI_VOICES):
    SAPI_LANGS = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                  os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_languages.ps1"), _SAPI_VOICES]
    CHECKS.append(check("SAPI voices: each registered in its own language (#41)", SAPI_LANGS))
    CHECKS.append(check("SAPI voices: languages CONTROL (four known, the rest US English, must fail)", SAPI_LANGS,
                        env={"SSI263_LANG_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  ru +409 +en-US$", r"^ok    es +40A ", r"^sapi languages: 17 of 22 FAILED$"]))
CHECKS.append(check("SAPI settings: every access key its own (#40)", SAPI_KEYS))
# Unregister on 32-bit Windows too (#43: the x86 DLL was taken off only where SysWOW64 exists), register.ps1's own
# Unregister-Plan on made-up 64- and 32-bit Windows folders; the control puts the old plan back
SAPI_UNREG = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
              os.path.join(os.path.dirname(os.path.dirname(HERE)), "sapi", "test_unregister.ps1")]
CHECKS.append(check("SAPI unregister: every registered DLL taken off, 32-bit Windows too (#43)", SAPI_UNREG))
CHECKS.append(check("SAPI unregister CONTROL (the x86 DLL only with SysWOW64, must fail)", SAPI_UNREG,
                    env={"SSI263_UNREG_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^ok    64-bit ", r"^FAIL  32-bit +no SysWOW64, the x86 DLL: nothing unregistered$",
                                r"^sapi unregister: 1 FAILED$"]))
CHECKS.append(check("SAPI settings: access keys CONTROL (Unregister's U as it was, must fail)", SAPI_KEYS,
                    env={"SSI263_MNEMONIC_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL Alt\+U  &Unregister / Check for &updates\.\.\.$", r"^ok   Alt\+V ",
                                r"^settings access keys: U twice$"]))
CHECKS.append(check("SAPI settings: a change keeps every other setting (#39)", SAPI_SAVE))
CHECKS.append(check("SAPI settings: save CONTROL (the key emptied at each change, must fail)", SAPI_SAVE,
                    env={"SSI263_SAVE_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL  two +SampleRate 44100 saved, then LineLift: SampleRate reads 22050",
                                r"^ok    fresh ", r"^settings save: 2 FAILED$"]))
# ... and the dialog's "Lift line starts" shows Off, Predictive or Always for what is stored (its Lift-Index: the
# switch of up to 0.9.6 stored 1, which is Predictive); the control takes the stored value as the place in the list
CHECKS.append(check("SAPI settings: lift CONTROL (the stored value as the place in the list, must fail)", SAPI_SAVE,
                    env={"SSI263_SAVE_BREAK": "lift"}, expect_fail=True,
                    fail_marks=[r"^FAIL  lift +LineLift 0, 1, 2 and 7 are places 0, 1, 2, 2 ", r"^ok    all eight ",
                                r"^settings save: 1 FAILED$"]))
# the golden vectors: every SSI-263 write with its time, the serial output and the audio hash of a fixed scenario, on
# MAME's Z180 (0.7).  Two hosts, two baselines: the in-process host (bl.dll, the add-on's) has the lockstep cancel
# protection on by default (blazie_{en,es}.txt, Astra's Replies 124-128); the pipe host (bns_live.exe / bl_live.exe,
# the fallback) has its own cancel path without it (blazie_{en,es}_pipe.txt, Astra's Reply 123).  The z180emu
# signatures are kept as blazie_{en,es}_legacy.txt, a reference only.
BNS = os.path.join(os.path.dirname(HERE), "dist", "blazie-build", "synthDrivers", "_ssi263_blazie", "bns_live.exe")
for lang in ("en", "es"):
    CHECKS.append(check("golden Braille Lite, pipe host (%s)" % lang, [PY, "bns_equiv.py", BNS,
                        "--against=" + os.path.join(HERE, "golden", "blazie_%s_pipe.txt" % lang)] + (["--es"] if lang == "es" else [])))
# 0.7's library board (src/csrc/blazie): the same golden vectors through bl_live.exe, and two units in one process
LIB = os.path.join(os.path.dirname(HERE), "dist", "blazie-lib")
ENG = os.path.dirname(BNS)
if os.path.isfile(os.path.join(LIB, "bl_live.exe")):
    for lang in ("en", "es"):
        CHECKS.append(check("library board golden, pipe host (%s)" % lang, [PY, "bns_equiv.py", os.path.join(LIB, "bl_live.exe"),
                            "--against=" + os.path.join(HERE, "golden", "blazie_%s_pipe.txt" % lang)] + (["--es"] if lang == "es" else [])))
    # the in-process host (bl.dll + hosts/native_blazie.py): the golden vectors bit for bit, 64-bit and 32-bit
    for arch, py in (("x64", PY), ("x86", PY37)):
        dll = os.path.join(LIB, arch, "bl.dll")
        if os.path.isfile(dll) and os.path.isfile(py):
            for lang in ("en", "es"):
                CHECKS.append(check("in-process host %s golden (%s)" % (arch, lang), [py, "bns_equiv.py", dll, "--native",
                                    "--against=" + os.path.join(HERE, "golden", "blazie_%s.txt" % lang)] + (["--es"] if lang == "es" else [])))
    CHECKS.append(check("library board: two units in one process", [os.path.join(LIB, "test_bl_board.exe"),
                        os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state"),
                        os.path.join(ENG, "BL2SPA.BNS"), os.path.join(ENG, "bl2spa_fresh.state")]))
    # the board's serial input queue (#36): one utterance over 64 KB overwrote its own start (a fixed ring with no
    # check against what the unit had read); test_bl_fifo.exe reads it back as the unit does, up to 300,000 bytes.
    # The control (fifo_control.py) builds the 64 KB ring back into it: "sizes" must fail
    if os.path.isfile(os.path.join(LIB, "test_bl_fifo.exe")):
        CHECKS.append(check("library board: the serial input queue keeps a long utterance whole (#36)",
                            [os.path.join(LIB, "test_bl_fifo.exe"), os.path.join(ENG, "BL2ENG.BNS")]))
        CHECKS.append(check("library board: serial input queue CONTROL (the 64 KB ring, must fail)",
                            [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie",
                                              "fifo_control.py"), os.path.join(ENG, "BL2ENG.BNS")],
                            ok=lambda out: bool(re.search(r"^FAIL sizes +70000 bytes queued", out, re.M))
                            and bool(re.search(r"^fifo control: failed as it must", out, re.M))))
    # CONTRACT.md 3: the legacy path's own exceptions (src/csrc/cpu/test_z180_legacy.c) -- a development reference
    # since 0.7, built only by build_board.py --legacy-tests (with a z180emu checkout): run when it is there
    if os.path.isfile(os.path.join(LIB, "test_z180_legacy.exe")):
        CHECKS.append(check("z180emu legacy path: its exceptions (development reference)",
                            [os.path.join(LIB, "test_z180_legacy.exe")]))
# the line-start lift (bl_voice.h blv_set_line_lift) against the emulated unit's own note-taking mode, and its
# must-fail controls (src/csrc/blazie/lift_controls.py)
if os.path.isfile(os.path.join(ENG, "BL2ENG.BNS")):
    CHECKS.append(check("Blazie line-start lift = note-taking mode, and its controls",
                        [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie",
                                          "lift_controls.py"),
                         os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]))
    # the firmware from a folder named with letters beyond ASCII (#62: blv_release_of found no release, and the
    # commas, trillions and own-marks guards went off unseen; #63: the unit could not boot, and the synthesizer
    # failed to load); the controls open every path with fopen, and encode the boot's path as mbcs, as they did
    _SPEECH_DLL = os.path.join(os.path.dirname(os.path.dirname(HERE)), "build", "win", "x64", "ssi263speech.dll")
    if os.path.isfile(_SPEECH_DLL):
        _UNI = [PY, "unicode_paths.py", _SPEECH_DLL, os.path.join(ENG, "BL2ENG.BNS"),
                os.path.join(ENG, "bl2_2003_warm.state")]
        _BL_DLL = os.path.join(os.path.dirname(HERE), "dist", "blazie-lib", "x64", "bl.dll")
        if os.path.isfile(_BL_DLL):
            _UNI.append(_BL_DLL)
            CHECKS.append(check("Braille Lite from a folder named beyond ASCII CONTROL (the boot's path as mbcs, "
                                "must fail)", _UNI, env={"UNICODE_PATHS_BREAK": "mbcs"}, expect_fail=True,
                                fail_marks=[r"^ok +release ", r"^FAIL boot +from .*UnicodeEncodeError",
                                            r"^unicode paths: 1 FAILED$"]))
        CHECKS.append(check("Braille Lite from a folder named beyond ASCII (#62, #63)", _UNI))
        CHECKS.append(check("Braille Lite from a folder named beyond ASCII CONTROL (fopen as it was, must fail)", _UNI,
                            env={"BL_FOPEN_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL release +from .*: release -1 ", r"^unicode paths: [12] FAILED$"]))
    # the voice at a sample rate below 10 kHz (#81: the board low-pass above Nyquist made full-scale noise, the wheel's
    # --rate 8000); its control keeps the low-pass there, as it was
    if os.path.isfile(_SPEECH_DLL):
        _LOW = [PY, "low_rate.py", _SPEECH_DLL, os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]
        CHECKS.append(check("Braille Lite below 10 kHz: speech, not a full-scale tone (#81)", _LOW))
        CHECKS.append(check("Braille Lite below 10 kHz CONTROL (the low-pass above Nyquist, must fail)", _LOW,
                            env={"LOW_RATE_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^ok +rate 22050 ", r"^FAIL rate +8000 .*100\.0 percent of it at full scale",
                                        r"^low rate: 2 FAILED$"]))
    # ... and through the real driver: lifted after a cancel, into a pause and first, with the unit run ahead too;
    # never queued or off.  The setting's three choices (0.9.8: Off, Predictive, Always, as on Apple, Android and
    # SAPI): on Always a queued line is lifted too, and the switch of up to 0.9.6 -- a boolean, as NVDA hands it back
    # -- is Predictive when on.  The controls: Always taken for Predictive; the old boolean not read
    CHECKS.append(check("Blazie line-start lift through the driver", [PY, "line_lift_driver.py"]))
    CHECKS.append(check("Blazie line-start lift CONTROL (the request never reaches the unit, must fail)",
                        [PY, "line_lift_driver.py"], env={"LINE_LIFT_BREAK": "noarm"}, expect_fail=True,
                        fail_marks=[r"^FAIL first:", r"^FAIL cancel:", r"^FAIL pause:", r"^ok +queued:",
                                    r"^FAIL ahead_pause:", r"^FAIL ahead_idle:", r"^FAIL always_queued:",
                                    r"^line lift: 7 FAILED$"]))
    CHECKS.append(check("Blazie line-start lift CONTROL (Always taken for Predictive, must fail)",
                        [PY, "line_lift_driver.py"], env={"LINE_LIFT_BREAK": "noalways"}, expect_fail=True,
                        fail_marks=[r"^FAIL stored 'always' is predictive", r"^FAIL always_queued:",
                                    r"^ok +queued:", r"^line lift: 2 FAILED$"]))
    CHECKS.append(check("Blazie line-start lift CONTROL (the old switch's boolean not read, must fail)",
                        [PY, "line_lift_driver.py"], env={"LINE_LIFT_BREAK": "nobool"}, expect_fail=True,
                        fail_marks=[r"^FAIL stored True is off", r"^FAIL stored 'True' is off", r"^FAIL first:",
                                    r"^ok +always_queued:", r"^line lift: 8 FAILED$"]))
# Say all's lines (nvda/shared/ssi263_flow.py; a listener, 2026-11-19: "it pauses after every line"): texts with only
# indexes between them go to the unit as ONE line and every index is reported near its place -- each driver through
# NVDA's BreakCommand honoured: a second's break before "Hello." makes it a second longer, the second silent (#71:
# every driver dropped it); each driver from the 0.8 add-on's folder, the control on two
_BREAK_UNITS = os.path.join(os.path.dirname(HERE), "dist", "ssi263-build", "synthDrivers", "_ssi263_unified")
if os.path.isdir(_BREAK_UNITS):
    for _w in ("blazie", "speakout", "accent", "mockingboard", "smartalk"):
        if os.path.isfile(os.path.join(_BREAK_UNITS, {"accent": "accentmini"}.get(_w, _w) + ".py")):
            CHECKS.append(check("NVDA's pause (BreakCommand): %s (#71)" % _w, [PY, "break_pause.py", _w],
                                env={"SSI263_SYNTH_DRIVERS": _BREAK_UNITS}))
    # "no more" is 0.00 s give or take one 10-ms block: since the chip's zero-volume prime is silent (0.9.6), the
    # Braille Lite's break-dropped run ends a block sooner (-0.01 s) -- still no pause, which is what the control shows
    for _w in ("blazie", "accent"):
        CHECKS.append(check("NVDA's pause CONTROL (%s: the break dropped, must fail)" % _w, [PY, "break_pause.py", _w],
                            env={"SSI263_SYNTH_DRIVERS": _BREAK_UNITS, "BREAK_PAUSE_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL pause +%s: .*\(-?0\.0[01] s more\)" % _w, r"^FAIL mid +%s: " % _w,
                                        r"^break pause: 2 FAILED$"]))
    # ... and the pause stopped by a cancel (a move on to the next letter): its control feeds it to its end
    CHECKS.append(check("NVDA's pause CONTROL (accent: fed through a cancel, must fail)", [PY, "break_pause.py", "accent"],
                        env={"SSI263_SYNTH_DRIVERS": _BREAK_UNITS, "BREAK_PAUSE_BREAK": "nocancel"}, expect_fail=True,
                        fail_marks=[r"^ok +pause ", r"^ok +mid ", r"^FAIL cancel +accent: .* [1-9]\.\d\d s fed after",
                                    r"^break pause: 1 FAILED$"]))
# the stand-in NVDA (say_all_flow.py), the units of the 0.8 add-on from its own folder.  The control takes the
# drivers' FLOW away: each text a sentence of its own again, "flows" must fail.
_UNITS = os.path.join(os.path.dirname(HERE), "dist", "ssi263-build", "synthDrivers", "_ssi263_unified")
for _which, _voice, _name in (("blazie", None, "Braille Lite"), ("blazie", "blazie_es", "Braille Lite (Spanish)"),
                              ("blazie", "blazie_de", "Braille Lite (German)"), ("speakout", None, "Speak-Out"),
                              ("speakout", "soundingboard", "Sounding Board"), ("accent", "mini", "Accent-mini"),
                              ("accent", "sa", "Accent-PC"), ("mockingboard", None, "Mockingboard"),
                              ("smartalk", None, "SmarTalk")):
    _file = {"accent": "accentmini"}.get(_which, _which) + ".py"
    if not os.path.isfile(os.path.join(_UNITS, _file)) or not os.path.isfile(
            os.path.join(_UNITS, "_ssi263_shared", "ssi263_flow.py")):
        continue
    if _voice == "soundingboard" and not os.path.isfile(os.path.join(_UNITS, "_ssi263_speakout", "SBLOAD.COM")):
        continue                           # (the card's drivers are not in this build)
    _argv = [PY, "say_all_flow.py", _which] + ([_voice] if _voice else [])
    CHECKS.append(check("say all's lines flow: %s" % _name, _argv, env={"SSI263_SYNTH_DRIVERS": _UNITS},
                        ok=lambda out: bool(re.search(r"^say all flow: all ok$", out, re.M))))
    if _name in ("Braille Lite", "Speak-Out", "Sounding Board", "Accent-PC", "Accent-mini", "SmarTalk"):   # its indexes are the unit's own
        # marks: estimated
        # instead, "own" must fail
        CHECKS.append(check("say all's lines CONTROL (%s: its own index marks unused, must fail)" % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "SAY_ALL_FLOW_BREAK": "estimate"},
                            expect_fail=True, fail_marks=[r"^FAIL own ", r"^ok +flows ", r"^ok +indexes ",
                                                          r"^say all flow: 1 FAILED$"]))
    if _voice in ("blazie_es", "blazie_de"):
        if not os.path.isfile(os.path.join(_UNITS, "_ssi263_blazie", *{
                "blazie_es": ("BL2SPA.BNS",), "blazie_de": ("Lite2000_de.BNS",)}[_voice])):
            CHECKS.pop()                    # (the unit's files are not in this build: the check would only skip)
            continue
        # a release not measured for its own index marks: the driver told they are usable, "gated" must fail
        CHECKS.append(check("say all's lines CONTROL (%s: its own index marks used unmeasured, must fail)" % _name,
                            _argv, env={"SSI263_SYNTH_DRIVERS": _UNITS, "SAY_ALL_FLOW_BREAK": "gate"},
                            expect_fail=True, fail_marks=[r"^FAIL gated .*1 Ctrl-F sent for the index",
                                                          r"^say all flow: \d FAILED$"]))
    if _name in ("Braille Lite", "Sounding Board"):
        CHECKS.append(check("say all's lines CONTROL (%s: each text its own line again, must fail)" % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "SAY_ALL_FLOW_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL flows ", r"^ok +indexes ", r"^ok +alone ",
                                        r"^say all flow: \d FAILED$"]))
# An utterance's first feed (nvda/shared/ssi263_feed.py; a listener, 2026-11-20: "every so often, there's a pop at the
# beginning"): a driver's first block of a word was its lead-in and what was left of the 30 ms block the sound began
# in, often 0 to 3 ms; NVDA 2025 and later trim leading silence themselves, the stream started on that sliver and ran
# dry until the next block -- a blip, a gap, the word.  first_feed.py, each driver through the stand-in NVDA: the first
# feed with sound in it holds a block of it, after a cancel too, and a one-letter utterance still comes out whole.
# The control takes the hold away: "starts" must fail.
for _which, _voice, _name in (("blazie", None, "Braille Lite"), ("speakout", None, "Speak-Out"),
                              ("speakout", "soundingboard", "Sounding Board"), ("accent", "mini", "Accent-mini"),
                              ("accent", "sa", "Accent-PC"), ("mockingboard", None, "Mockingboard"),
                              ("smartalk", None, "SmarTalk")):
    _file = {"accent": "accentmini"}.get(_which, _which) + ".py"
    if not os.path.isfile(os.path.join(_UNITS, _file)) or not os.path.isfile(
            os.path.join(_UNITS, "_ssi263_shared", "ssi263_feed.py")):
        continue
    if _voice == "soundingboard" and not os.path.isfile(os.path.join(_UNITS, "_ssi263_speakout", "SBLOAD.COM")):
        continue
    _argv = [PY, "first_feed.py", _which] + ([_voice] if _voice else [])
    CHECKS.append(check("an utterance's first feed is never a sliver: %s" % _name, _argv,
                        env={"SSI263_SYNTH_DRIVERS": _UNITS},
                        ok=lambda out: len(re.findall(r"^ok +(starts|after cut|short|paced) ", out, re.M)) == 4
                        and bool(re.search(r"^first feed: all ok$", out, re.M))))
    if _name in ("Braille Lite", "Sounding Board"):
        CHECKS.append(check("first feed CONTROL (%s: the hold off, must fail)" % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "FIRST_FEED_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL starts +24 utterances: .* under 25 ms: [1-9]", r"^ok +short ",
                                        r"^first feed: \d FAILED$"]))
    if _name == "Braille Lite":                  # pace set through the driver's player reaches the stand-in
        CHECKS.append(check("first feed CONTROL (Braille Lite: pace set on the wrapper alone, must fail)", _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "FIRST_FEED_BREAK": "set"}, expect_fail=True,
                            fail_marks=[r"^ok +starts ", r"^FAIL paced +a [\d.]+ s sentence cancelled 0\.3 s in, "
                                        r"paced: [\d.]+ s of it fed", r"^first feed: 1 FAILED$"]))
# After a cancel, the next utterance through each NVDA driver is only itself (nvda_cancel_head.py; the voice table's
# check_cancel_head.py as NVDA drives the units): a long text cut at four points, then "Down arrow." no longer than
# after a natural end plus 300 ms, on every voice of every driver -- a new driver or voice is checked the day it is
# added.  The Braille Lite's 22 voices in three parallel groups.  Its control: the unit never told to cancel (the
# Braille Lite: 9-12 s of the cut text leak).  The Speak-Out's driver drops a cancelled utterance's audio itself, so
# that control cannot fail there; the Braille Lite is where it proves the measurement
_BL_GROUPS = ("blazie,blazie_es,blazie_de,blazie_it,blazie_sk,blazie_ar,blazie_ar_ae,blazie_pt_br",
              "blazie_pt,blazie_hr,blazie_cs,blazie_da,blazie_fr,blazie_el,blazie_he",
              "blazie_hu,blazie_ko,blazie_no,blazie_pl,blazie_sv,blazie_tr,blazie_ru")
for _which, _voices, _name in ([("blazie", g, "Braille Lite %d" % (k + 1)) for k, g in enumerate(_BL_GROUPS)]
                               + [("speakout", "speakout,soundingboard", "Speak-Out, Sounding Board"),
                                  ("accent", "mini,sa", "Accents"), ("mockingboard", None, "Mockingboards"),
                                  ("smartalk", None, "SmarTalk"), ("synphonix", None, "SynPhonix"),
                                  ("supervoice", None, "Super Voice")]):
    if not os.path.isfile(os.path.join(_UNITS, {"accent": "accentmini"}.get(_which, _which) + ".py")):
        continue
    _argv = [PY, "nvda_cancel_head.py", _which] + ([_voices] if _voices else [])
    CHECKS.append(check("NVDA: after a cancel the next utterance is only itself: %s" % _name, _argv,
                        env={"SSI263_SYNTH_DRIVERS": _UNITS},
                        ok=lambda out: bool(re.search(r"^nvda cancel head \w+: all [1-9]\d* voices ok$", out, re.M))
                        or bool(re.search(r"^skip ", out, re.M))))
if os.path.isfile(os.path.join(_UNITS, "blazie.py")):
    CHECKS.append(check("NVDA cancel CONTROL (the Braille Lite's unit never cancelled, must fail)",
                        [PY, "nvda_cancel_head.py", "blazie", "blazie"],
                        env={"SSI263_SYNTH_DRIVERS": _UNITS, "NVDA_CANCEL_HEAD_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  blazie +ms of 'Down arrow\.' after a cut at .* LEAK",
                                    r"^nvda cancel head blazie: 1 FAILED$"]))
# An utterance that makes no sound (issue #32): NVDA's WASAPI player calls an onDone only while its stream plays, and
# after a stop or NVDA's idle check nothing started it -- the indexes of text NVDA left as spaces, or of an index alone,
# were never called, and NVDA said nothing more until a key press.  silent_indexes.py, each driver through the stand-in
# NVDA on the WASAPI stand-in (FAKE_PLAYER=wasapi): after a cancel and after the idle check, such utterances report
# their indexes and complete.  The control takes ssi263_feed.py's start of a silent stream away.
for _which, _voice, _name in (("blazie", None, "Braille Lite"), ("speakout", None, "Speak-Out"),
                              ("speakout", "soundingboard", "Sounding Board"), ("accent", "mini", "Accent-mini"),
                              ("accent", "sa", "Accent-PC"), ("mockingboard", None, "Mockingboard"),
                              ("smartalk", None, "SmarTalk")):
    _file = {"accent": "accentmini"}.get(_which, _which) + ".py"
    if not os.path.isfile(os.path.join(_UNITS, _file)) or not os.path.isfile(
            os.path.join(_UNITS, "_ssi263_shared", "ssi263_feed.py")):
        continue
    if _voice == "soundingboard" and not os.path.isfile(os.path.join(_UNITS, "_ssi263_speakout", "SBLOAD.COM")):
        continue
    _argv = [PY, "silent_indexes.py", _which] + ([_voice] if _voice else [])
    CHECKS.append(check("an utterance that makes no sound still reports its indexes (#32): %s" % _name, _argv,
                        env={"SSI263_SYNTH_DRIVERS": _UNITS},
                        ok=lambda out: len(re.findall(r"^ok +(sound|spaces|index only|after idle|then sound) ", out,
                                                      re.M)) == 5
                        and bool(re.search(r"^silent indexes: all ok$", out, re.M))))
    if _name in ("Braille Lite", "Sounding Board"):
        CHECKS.append(check("silent indexes CONTROL (%s: a silent stream not started, must fail)" % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "SILENT_INDEXES_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL spaces +.*MISSING INDEX", r"^FAIL index only ", r"^FAIL after idle ",
                                        r"^ok +sound ", r"^ok +then sound ", r"^silent indexes: 3 FAILED$"]))
# A unit that faults mid-utterance (issue #33): the driver rebooted it and said done, but never reported the indexes
# after the fault -- NVDA's last one among them -- nor let its player go idle, so NVDA went quiet until a key press.
# fault_indexes.py, each driver on the WASAPI stand-in, the unit's say() made to raise once: the utterance still
# completes with every index, and the next one is spoken on the rebooted unit.  The control takes the report away.
for _which, _voice, _name in (("blazie", None, "Braille Lite"), ("speakout", None, "Speak-Out"),
                              ("speakout", "soundingboard", "Sounding Board"), ("accent", "mini", "Accent-mini"),
                              ("accent", "sa", "Accent-PC"), ("mockingboard", None, "Mockingboard"),
                              ("smartalk", None, "SmarTalk")):
    _file = {"accent": "accentmini"}.get(_which, _which) + ".py"
    if not os.path.isfile(os.path.join(_UNITS, _file)) or not os.path.isfile(
            os.path.join(_UNITS, "_ssi263_shared", "ssi263_feed.py")):
        continue
    if _voice == "soundingboard" and not os.path.isfile(os.path.join(_UNITS, "_ssi263_speakout", "SBLOAD.COM")):
        continue
    _argv = [PY, "fault_indexes.py", _which] + ([_voice] if _voice else [])
    CHECKS.append(check("a unit's fault mid-utterance leaves NVDA no index owed (#33): %s" % _name, _argv,
                        env={"SSI263_SYNTH_DRIVERS": _UNITS},
                        ok=lambda out: len(re.findall(r"^ok +(fault|recovers|cancelled) ", out, re.M)) == 3
                        and bool(re.search(r"^fault indexes: all ok$", out, re.M))))
    if _name in ("Braille Lite", "Sounding Board"):
        CHECKS.append(check("fault indexes CONTROL (%s: the owed indexes not reported, must fail)" % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "FAULT_INDEXES_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL fault +.*MISSING INDEX", r"^ok +recovers ",
                                        r"^fault indexes: 1 FAILED$"]))
        # a cancel while the recovery waits in idle(): the cancel not looked at again after it (a review)
        CHECKS.append(check("fault indexes CONTROL (%s: a cancel in the recovery's wait not looked at, must fail)"
                            % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "FAULT_INDEXES_BREAK": "cancel"}, expect_fail=True,
                            fail_marks=[r"^ok +fault ", r"^ok +recovers ",
                                        r"^FAIL cancelled +.*reported after the cancel: \[", r"^fault indexes: 1 FAILED$"]))
# A cancel right after an utterance was handed over (issue #34): cancel() stopped the player before it emptied the queue,
# and the stop, a call into NVDA's C library, let the worker take the utterance and clear the flag -- say all read one
# more chunk after the key that should have silenced it.  cancel_race.py, each driver, the player's stop given 150 ms
# that other threads run in: an utterance handed over and cancelled at once is never spoken.  The control puts the
# old order back (no generations).
for _which, _voice, _name in (("blazie", None, "Braille Lite"), ("speakout", None, "Speak-Out"),
                              ("speakout", "soundingboard", "Sounding Board"), ("accent", "mini", "Accent-mini"),
                              ("accent", "sa", "Accent-PC"), ("mockingboard", None, "Mockingboard"),
                              ("smartalk", None, "SmarTalk")):
    _file = {"accent": "accentmini"}.get(_which, _which) + ".py"
    if not os.path.isfile(os.path.join(_UNITS, _file)):
        continue
    if _voice == "soundingboard" and not os.path.isfile(os.path.join(_UNITS, "_ssi263_speakout", "SBLOAD.COM")):
        continue
    _argv = [PY, "cancel_race.py", _which] + ([_voice] if _voice else [])
    CHECKS.append(check("a cancel right after an utterance was handed over cancels it (#34): %s" % _name, _argv,
                        env={"SSI263_SYNTH_DRIVERS": _UNITS},
                        ok=lambda out: len(re.findall(r"^ok +(cancelled|then sound) ", out, re.M)) == 2
                        and bool(re.search(r"^cancel race: all ok$", out, re.M))))
    if _name in ("Braille Lite", "Sounding Board"):
        CHECKS.append(check("cancel race CONTROL (%s: the old order, must fail)" % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "CANCEL_RACE_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL cancelled +5 utterances handed over and cancelled at once: [1-5] spoken",
                                        r"^ok +then sound ", r"^cancel race: 1 FAILED$"]))
# A setting changed just before a cancel (issue #35): the Speak-Out's and the Accent-PC's voices recorded the settings
# as sent when they queued them, and a cancel before the unit had run a block to read them dropped them, so NVDA showed
# the new rate and the unit kept the old.  cancel_settings.py, each voice: a phrase's length at a slow and a fast rate,
# then the rate moved and the next utterance cancelled the moment its text was handed over -- the phrase after it
# takes the fast time.  The control keeps the record (SSV_SETTINGS_BREAK, read by the C voices): the two voices fail.
for _which, _voice, _name in (("blazie", None, "Braille Lite"), ("speakout", None, "Speak-Out"),
                              ("speakout", "soundingboard", "Sounding Board"), ("accent", "mini", "Accent-mini"),
                              ("accent", "sa", "Accent-PC"), ("mockingboard", None, "Mockingboard"),
                              ("smartalk", None, "SmarTalk")):
    _file = {"accent": "accentmini"}.get(_which, _which) + ".py"
    if not os.path.isfile(os.path.join(_UNITS, _file)):
        continue
    if _voice == "soundingboard" and not os.path.isfile(os.path.join(_UNITS, "_ssi263_speakout", "SBLOAD.COM")):
        continue
    _argv = [PY, "cancel_settings.py", _which] + ([_voice] if _voice else [])
    CHECKS.append(check("a setting changed just before a cancel reaches the unit (#35): %s" % _name, _argv,
                        env={"SSI263_SYNTH_DRIVERS": _UNITS},
                        ok=lambda out: len(re.findall(r"^ok +(baseline|after cancel) ", out, re.M)) == 2
                        and bool(re.search(r"^cancel settings: all ok$", out, re.M))))
    if _name in ("Speak-Out", "Accent-PC"):
        CHECKS.append(check("cancel settings CONTROL (%s: the record kept, must fail)" % _name, _argv,
                            env={"SSI263_SYNTH_DRIVERS": _UNITS, "SSV_SETTINGS_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^ok +baseline ", r"^FAIL after cancel ", r"^cancel settings: 1 FAILED$"]))
# the Blazie emulator app (src/apps/blazie): its chord logic, and the unit headless (boot greeting heard, a chord
# answered against the no-chord control, faster than real time)
EMU = os.path.join(os.path.dirname(HERE), "dist", "blazie-emu")
if os.path.isfile(os.path.join(EMU, "test_emu_unit.exe")):
    CHECKS.append(check("Blazie emulator: chords", [os.path.join(EMU, "test_chords.exe")]))
    # the Windows app's braille keys from its window messages (win_keys.c): a key up with Alt held is an up (#84: it
    # stayed down and every chord after it was swallowed); the control leaves that up to Windows, as it was
    if os.path.isfile(os.path.join(EMU, "test_win_keys.exe")):
        CHECKS.append(check("Blazie emulator: the Windows app's braille keys (#84)", [os.path.join(EMU, "test_win_keys.exe")]))
        CHECKS.append(check("Blazie emulator: braille keys CONTROL (the up with Alt left to Windows, must fail)",
                            [os.path.join(EMU, "test_win_keys.exe")], env={"WIN_KEYS_BREAK": "sysup"},
                            expect_fail=True, fail_marks=[r"^FAIL alt_up +space up with Alt held: keys held after it 40",
                                                          r"^win keys: 1 FAILED$"]))
        # ... and the advance bars held apart from the chord, the dots sent under them (#85); its control puts them back
        CHECKS.append(check("Blazie emulator: braille keys CONTROL (the bars in the chord, must fail)",
                            [os.path.join(EMU, "test_win_keys.exe")], env={"WIN_KEYS_BREAK": "bars"},
                            expect_fail=True, fail_marks=[r"^ok +alt_up ", r"^FAIL bar_chord .*the bar up: chord 081",
                                                          r"^win keys: 1 FAILED$"]))
    # the braille display field (src/apps/blazie/brl_win.c): its keys go to the window, the cells as Unicode braille;
    # the control keeps the keys in the field and must fail on exactly those
    if os.path.isfile(os.path.join(EMU, "test_brl_win.exe")):
        CHECKS.append(check("Blazie emulator: the braille display field", [os.path.join(EMU, "test_brl_win.exe")]))
        CHECKS.append(check("Blazie emulator: the braille display field CONTROL (keys kept, must fail)",
                            [os.path.join(EMU, "test_brl_win_break.exe")], expect_fail=True,
                            fail_marks=[r"^FAIL  a character goes to the window",
                                        r"^FAIL  Alt keys go to the window"]))
        # 0.8's first preview: the screen reader never told of a change (NVDA's braille stayed on the old cells), the
        # caption the field's name (23 of 40 cells before the unit's) -- must fail on exactly those
        CHECKS.append(check("Blazie emulator: the braille display field CONTROL (never told, named, must fail)",
                            [os.path.join(EMU, "test_brl_win_stale.exe")], expect_fail=True,
                            fail_marks=[r"^FAIL  the change told to the screen reader",
                                        r"^FAIL  no name for a screen reader"]))
    # #38: after a unit failed to start, Back to the factory state erased the unit before (the English one at start),
    # named none, and left the failed one; the title said "Starting".  test_win_factory.py drives a private copy of the
    # program (its own ini and APPDATA) by window messages; the control keeps the unit before as the app's own
    if os.path.isfile(os.path.join(EMU, "blazie_emu.exe")) and os.path.isfile(os.path.join(ENG, "BL2SPA.BNS")):
        _FACTORY = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "apps", "blazie",
                                     "test_win_factory.py"), os.path.join(EMU, "blazie_emu.exe"), ENG]
        CHECKS.append(check("Blazie emulator: Back to the factory state after a failed start (#38)", _FACTORY, alone=True))
        CHECKS.append(check("Blazie emulator: factory CONTROL (the unit before kept, must fail)", _FACTORY,
                            env={"EMU_FACTORY_BREAK": "1"}, expect_fail=True, alone=True,
                            fail_marks=[r"^FAIL question .*Braille Lite 2000 \(English\)", r"^FAIL kept +.*CHANGED",
                                        r"^FAIL reset ", r"^factory after a failed start: 3 FAILED$"]))
        # the program is neither seen nor heard in its tests (main_win.c's BLAZIE_EMU_TESTS: its messages written to
        # a file in place of boxes, which ding, and silence to the sound card): a message nobody expected fails
        # the test, and so does anything of the unit's sound reaching the card -- the second control's is one step
        # either way, 88 dB down, played on purpose (plays)
        CHECKS.append(check("Blazie emulator: factory CONTROL (a message nobody expected, must fail)", _FACTORY,
                            env={"BLAZIE_EMU_TESTS_BREAK": "box"}, expect_fail=True, alone=True,
                            fail_marks=[r"^ok +question ", r"^ok +reset ",
                                        r"^FAIL messages .*A message nobody expects",
                                        r"^factory after a failed start: 1 FAILED$"]))
        if SOUND_CARD:
            CHECKS.append(check("Blazie emulator: factory CONTROL (the unit's sound to the card, must fail)",
                                _FACTORY, env={"BLAZIE_EMU_TESTS_BREAK": "sound"}, expect_fail=True, alone=True,
                                plays=True, fail_marks=[r"^ok +reset ", r"^ok +messages ",
                                                        r"^FAIL unheard .*: HEARD$",
                                                        r"^factory after a failed start: 1 FAILED$"]))
    # #87: the program, its firmware and its APPDATA in folders named beyond the code page: the unit starts and is saved
    # (the manifest's UTF-8 code page); the control runs blazie_emu_ansi.exe, the program without it
    if os.path.isfile(os.path.join(EMU, "blazie_emu_ansi.exe")):
        _UNI_EMU = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "apps", "blazie",
                                     "test_win_unicode.py"), os.path.join(EMU, "blazie_emu.exe"), ENG]
        CHECKS.append(check("Blazie emulator: folders named beyond the code page (#87)", _UNI_EMU, alone=True))
        CHECKS.append(check("Blazie emulator: folders beyond the code page CONTROL (no manifest, must fail)", _UNI_EMU,
                            env={"TEST_WIN_UNICODE_BREAK": "1"}, expect_fail=True, alone=True,
                            fail_marks=[r"^FAIL started .*Could not start", r"^FAIL saved +closed: NOTHING saved",
                                        r"^folders beyond the code page: 2 FAILED$"]))
    # its sound queue (src/apps/blazie/audio_pace.c; Tomi: the emulator's speech stutters, the add-on's doesn't)
    # against a simulated sound card calibrated on this desktop's waveOut: a busy machine and a remote card heard
    # without gaps once the automatic queue has grown, a slow save without gaps; the control puts the 0.7.0 draft's
    # queue back (four blocks of 10 ms, the save on the window's thread) and must fail on exactly those -- for the
    # Windows shell's sound thread and for the Linux shells' (audio_linux.c, asking the card how much is queued)
    if os.path.isfile(os.path.join(EMU, "test_audio.exe")):
        CHECKS.append(check("Blazie emulator: the sound queue", [os.path.join(EMU, "test_audio.exe")]))
        CHECKS.append(check("Blazie emulator: the sound queue CONTROL (the 0.7.0 draft's, must fail)",
                            [os.path.join(EMU, "test_audio.exe"), "--old"], expect_fail=True,
                            fail_marks=[r"^FAIL busy machine: no gap after 10 s +\d{2,} gaps after 10 s",
                                        r"^FAIL remote card: no gap after 10 s +\d{2,} gaps after 10 s",
                                        r"^FAIL autosave: no gap +\d+ saves of 50 ms: [1-9]\d* gaps",
                                        r"^ok +steady card: no gap after the first second",
                                        r"^FAIL linux: busy machine: no gap after 10 s +\d{2,} gaps after 10 s",
                                        r"^FAIL linux: autosave: no gap +\d+ saves of 50 ms: [1-9]\d* gaps",
                                        r"^ok +linux: steady card: no gap after the first second",
                                        r"^ok +card: the played position from the delay",
                                        r"^audio: 14 FAILED$"]))
    CHECKS.append(check("Blazie emulator: the unit, headless", [os.path.join(EMU, "test_emu_unit.exe"), "bl",
                        os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]))
    # a bar tapped by the hand (emu_keys_down), as the Windows app sends it since #85, pans the display as the
    # terminal's does; the control leaves the held bars up
    CHECKS.append(check("Blazie emulator: bars tapped by the hand CONTROL (held bars left up, must fail)",
                        [os.path.join(EMU, "test_emu_unit.exe"), "bl", os.path.join(ENG, "BL2ENG.BNS"),
                         os.path.join(ENG, "bl2_2003_warm.state")], env={"TEST_EMU_HELD_BARS_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^ok +back bar ", r"^FAIL bars tapped +advance, advance, back "
                                                      r"tapped: the display changed no, no, no", r"^FAILED$"]))
    # #37: a save is whole or not at all (emu_save_whole): the control saves straight to the file, as the Windows
    # app did, and a save that cannot finish then changes the last state
    CHECKS.append(check("Blazie emulator: a save whole or not at all CONTROL (saved in place, must fail)",
                        [os.path.join(EMU, "test_emu_unit.exe"), "bl", os.path.join(ENG, "BL2ENG.BNS"),
                         os.path.join(ENG, "bl2_2003_warm.state")], env={"EMU_SAVE_WHOLE_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^FAIL save whole +cut short: returned 1, the last state CHANGED",
                                                      r"^ok +save time ", r"^ok +switched off and on ", r"^FAILED$"]))
    # #78: the unit's clock keeps the chip's time with quick key response on (test_emu_unit's "clock keeps time"); the
    # control counts the fast cycles as clock time again (bh_clock_hurry_break; emu_unit.c for the Type 'n Speak)
    CHECKS.append(check("Blazie emulator: the clock with quick key response CONTROL (the fast cycles counted, must fail)",
                        [os.path.join(EMU, "test_emu_unit.exe"), "bl", os.path.join(ENG, "BL2ENG.BNS"),
                         os.path.join(ENG, "bl2_2003_warm.state")], env={"EMU_QUICK_CLOCK_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^FAIL clock keeps time +twelve keys with quick key response: "
                                                      r"the clock [2-9] s off", r"^ok +quick key response ", r"^FAILED$"]))
    # #86: an hour's sleep of the computer under a running unit moves its clock that hour (test_emu_unit's "clock over
    # a sleep"); the control loses it, as the shells did
    CHECKS.append(check("Blazie emulator: the clock over a sleep CONTROL (the sleep lost, must fail)",
                        [os.path.join(EMU, "test_emu_unit.exe"), "bl", os.path.join(ENG, "BL2ENG.BNS"),
                         os.path.join(ENG, "bl2_2003_warm.state")], env={"EMU_SLEEP_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^FAIL clock over a sleep +an hour's sleep of the computer: the "
                                                      r"clock moved 0 s", r"^ok +clock keeps time ", r"^FAILED$"]))
    CHECKS.append(check("Blazie emulator: the Spanish unit, headless", [os.path.join(EMU, "test_emu_unit.exe"), "bl",
                        os.path.join(ENG, "BL2SPA.BNS"), os.path.join(ENG, "bl2spa_fresh.state")]))
    # the German and Italian Braille Lite 2000 in the emulator (its Firmware menu, 0.8), from the firmware folder; the
    # German unit's key-to-sound is its own (~399 ms against English's 320 bound, its rules slower, as the Slovak's)
    for lang, folder, state, bound in (("German", "german", "lite2000_de_fresh.state", ["450"]),
                                       ("Italian", "italian", "lite2000_it_fresh.state", [])):
        fw_dir = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", folder)
        if os.path.isfile(os.path.join(fw_dir, "Lite2000.BNS")):
            CHECKS.append(check("Blazie emulator: the %s unit, headless" % lang,
                                [os.path.join(EMU, "test_emu_unit.exe"), "bl", os.path.join(fw_dir, "Lite2000.BNS"),
                                 os.path.join(fw_dir, state)] + bound))
    # MIT since 0.7 (Tomi: the emulator MIT): the program, its tests and their objects on MAME's Z180, no z180emu;
    # the audit's must-fail control is the no-GPL audit CONTROL below (and a z180emu build of this folder fails it)
    CHECKS.append(check("Blazie emulator: no z180emu, no GPL (tools/check_no_gpl.py)",
                        [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_no_gpl.py"), EMU],
                        ok=lambda out: bool(re.search(r"^ok +blazie-emu: no z180emu or Unicorn engine, no GPL notice "
                                                      r"\((\d{2,}) files searched\)$", out, re.M))))
    # its idle channel against Tomi's unit (src/csrc/blazie/bl_idle.c, src/hosts/blazie_idle.py): the noise's level at
    # every volume, keep open off/until/always, the pop after a click-off and none before, the click, the 10 Hz tick;
    # each control puts one bug back and must fail on exactly the checks that see it
    IDLE = [os.path.join(EMU, "test_idle.exe"), os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]
    CHECKS.append(check("Blazie emulator: the idle channel against the unit", IDLE))
    for brk, marks in (
            ("old-level", [r"^FAIL hiss level at volume 6 +-6\d\.\d dB", r"^idle sounds: 3 FAILED$"]),
            ("follow-volume", [r"^FAIL hiss the same at volume 1 and 15 ", r"^ok +hiss level at volume 6 ",
                               r"^idle sounds: 1 FAILED$"]),
            ("until", [r"^FAIL always: open 12 s after speech ", r"^FAIL off: silent after speech ",
                       r"^idle sounds: 2 FAILED$"]),
            ("no-pop", [r"^FAIL pop on reopening after the click-off ", r"^FAIL click at the click-off ",
                        r"^idle sounds: 2 FAILED$"]),
            ("pop-every-line", [r"^FAIL no pop on reopening before the click-off ", r"^idle sounds: 1 FAILED$"]),
            ("no-tick", [r"^FAIL the 10 Hz tick while open, none after +folded at 99\.98 ms: 0\.0 x",
                         r"^idle sounds: 1 FAILED$"]),
            ("tick-after-off", [r"^FAIL the 10 Hz tick while open, none after .*after the click-off -\d",
                                r"^idle sounds: 1 FAILED$"])):
        CHECKS.append(check("Blazie emulator: idle channel CONTROL (%s, must fail)" % brk, IDLE + ["--break=" + brk],
                            expect_fail=True, fail_marks=marks))
    # the Type 'n Speak from cold (firmware/blazie/tns/, when the builder has it): its cold reset's first question
    # heard, y answered; from its factory setup (its seven questions answered) a key's latency and the options menu;
    # its memory kept
    TNS_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", "tns")
    for name in ("TNSENG.TNS", "TNSSPA.TNS"):
        if os.path.isfile(os.path.join(TNS_DIR, name)):
            CHECKS.append(check("Blazie emulator: Type 'n Speak %s, headless" % name[3:6],
                                [os.path.join(EMU, "test_emu_unit.exe"), "tns", os.path.join(TNS_DIR, name), "-"]))
    if os.path.isfile(os.path.join(TNS_DIR, "TNSENG.TNS")):
        CHECKS.append(check("Blazie emulator: Type 'n Speak clock with quick key response CONTROL (the fast cycles "
                            "counted, must fail)", [os.path.join(EMU, "test_emu_unit.exe"), "tns",
                                                    os.path.join(TNS_DIR, "TNSENG.TNS"), "-"],
                            env={"EMU_QUICK_CLOCK_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL clock keeps time +twelve keys with quick key response: the clock [2-9] s off",
                                        r"^FAILED$"]))
# the Braille Lite's clock in the host itself: 5 s of the chip's time with the CPU 8 times fast moves it 5 s (#78)
QUICK_CLOCK = [PY, "quick_clock.py"]
if os.path.isfile(os.path.join(os.path.dirname(HERE), "dist", "blazie-lib", "x64", "bl.dll")):
    CHECKS.append(check("Braille Lite: the clock keeps real time while the CPU runs fast (#78)", QUICK_CLOCK))
    CHECKS.append(check("Braille Lite: the clock with a fast CPU CONTROL (the fast cycles counted, must fail)",
                        QUICK_CLOCK, env={"QUICK_CLOCK_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^ok +plain ", r"^FAIL hurried .*the clock moved 40 s", r"^quick clock: 1 FAILED$"]))
# the units' clock controller (src/csrc/blazie/bl_clock.c; Jayson: the clock asked to be reset, did not move, lost
# the year) and keys held while the unit starts (Jayson: i-chord held through p-chord l's restart): the controller
# alone; the English Braille Lite and Type 'n Speak setting, reading and keeping time through their own commands; and
# the controls, each with one bug put back (a clock that never moves, year fields dropped, the clock left out of the
# saved state; keys never reported held, a chord read at the start sent again)
CLOCK = os.path.join(EMU, "test_clock.exe")
if os.path.isfile(CLOCK):
    BL_ENG = [os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]
    CHECKS.append(check("Blazie emulator: clock controller", [CLOCK, "unit"]))
    CHECKS.append(check("Blazie emulator: clock and held keys, Braille Lite ENG", [CLOCK, "bl"] + BL_ENG))
    CHECKS.append(check("Blazie emulator: clock, Braille Lite SPA", [CLOCK, "bl", os.path.join(ENG, "BL2SPA.BNS"),
                                                                     os.path.join(ENG, "bl2spa_fresh.state"), "start"]))
    TNS_ENG = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", "tns", "TNSENG.TNS")
    if os.path.isfile(TNS_ENG):
        CHECKS.append(check("Blazie emulator: clock, Type 'n Speak ENG", [CLOCK, "tns", TNS_ENG]))
    for brk, marks in (("1", [r"^FAIL the clock goes on +a minute on: 12:34:00", r"^FAIL switched off and on "]),
                       ("2", [r"^FAIL set through the unit's commands +the clock holds 2012-09-30",
                              r"^FAIL the year read back ", r"^ok +the clock goes on "]),
                       ("3", [r"^ok +the clock goes on ", r"^FAIL switched off and on .*12:37: no$"])):
        CHECKS.append(check("Blazie emulator: clock CONTROL (break %s, must fail)" % brk, [CLOCK, "bl"] + BL_ENG
                            + ["clock"], env={"TEST_CLOCK_BREAK": brk}, expect_fail=True, fail_marks=marks))
    CHECKS.append(check("Blazie emulator: held keys CONTROL (never held, must fail)", [CLOCK, "bl"] + BL_ENG
                        + ["restart"], env={"TEST_CLOCK_HOLD_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL i-chord held through the restart "]))
    CHECKS.append(check("Blazie emulator: held keys CONTROL (sent again, must fail)", [CLOCK, "bl"] + BL_ENG
                        + ["restart"], env={"TEST_CLOCK_HOLD_BREAK": "2"}, expect_fail=True,
                        fail_marks=[r"^ok +i-chord held through the restart ", r"^FAIL the held chord is not sent again "]))
    CHECKS.append(check("Blazie emulator: held keys CONTROL (quick response through the restart, must fail)",
                        [CLOCK, "bl"] + BL_ENG + ["restart"], env={"TEST_CLOCK_HOLD_BREAK": "3"}, expect_fail=True,
                        fail_marks=[r"^ok +i-chord held through the restart ",
                                    r"^FAIL held through the restart, quick "]))
    # one-handed mode (Leo; the manuals: dot 6 held as the unit is switched on, dot 3 leaves it), every shell's
    # emu_hold_at_start: on, kept through a save, off; the control lets the keys up at once
    CHECKS.append(check("Blazie emulator: one-handed mode CONTROL (keys let up at once, must fail)",
                        [CLOCK, "bl"] + BL_ENG + ["onehand"], env={"TEST_CLOCK_HOLD_BREAK": "4"}, expect_fail=True,
                        fail_marks=[r"^ok +switched on, no key held: two-handed ",
                                    r"^FAIL switched on with dot 6 held: one-handed ",
                                    r"^FAIL saved one-handed, switched on again: still one-handed ", r"^FAILED$"]))
    CHECKS.append(check("Blazie emulator: clock controller CONTROL (never moves, must fail)", [CLOCK, "unit"],
                        env={"TEST_CLOCK_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL time passes \(a leap day\) ", r"^ok +set and read over its bytes "]))
    # Jayson's issue #3: the year 28 back, so the controller's own New Years keep the host's calendar; units saved on
    # 0.7.0-0.7.5's year moved.  The control puts that mapping back (2026 -> 2015): 1 March 2027 is 29 February 2016
    CHECKS.append(check("Blazie emulator: clock year CONTROL (0.7.5's mapping, must fail)", [CLOCK, "unit"],
                        env={"TEST_CLOCK_BREAK": "4"}, expect_fail=True,
                        fail_marks=[r"^FAIL the weekday after New Year +2016-02-29",
                                    r"^FAIL a unit saved on the old year ", r"^ok +a new year "]))
    CHECKS.append(check("Blazie emulator: clock year CONTROL, Braille Lite ENG (0.7.5's mapping, must fail)",
                        [CLOCK, "bl"] + BL_ENG + ["year"], env={"TEST_CLOCK_BREAK": "4"}, expect_fail=True,
                        fail_marks=[r"^FAIL switched off on New Year's Eve 2026 ",
                                    r"^FAIL saved by 0.7.5 in September 2026 "]))
    # ... and a migrated unit's dated alarm moves with its clock (Astra, Reply 155); the control leaves it on 2015
    CHECKS.append(check("Blazie emulator: clock alarm CONTROL (a dated alarm left on the old year, must fail)",
                        [CLOCK, "unit"], env={"TEST_CLOCK_BREAK": "5"}, expect_fail=True,
                        fail_marks=[r"^FAIL a migrated unit's alarm +dated alarm \(Astra's case\): 2015-10-03, silent",
                                    r"^ok +a unit saved on the old year "]))
    # the Braille Lite's battery gauge (src/csrc/blazie/bl_gauge.c, a bq2010 on one wire): the status menu's % says
    # what the host gives it, steadily, and with the double-speed upgrade on.  The controls send the reply's bits the
    # wrong way round, and wait for the data sheet's full 3 ms break, which the firmware's falls short of at double speed
    BATTERY = os.path.join(EMU, "test_battery.exe")
    if os.path.isfile(BATTERY):
        CHECKS.append(check("Blazie emulator: battery gauge", [BATTERY, "unit"]))
        CHECKS.append(check("Blazie emulator: battery gauge, Braille Lite ENG", [BATTERY, "bl"] + BL_ENG))
        CHECKS.append(check("Blazie emulator: battery gauge CONTROL (bits reversed, must fail)", [BATTERY, "unit"],
                            env={"BL_GAUGE_BREAK": "msb"}, expect_fail=True,
                            fail_marks=[r"^FAIL unit: a read \(the sheet's Figure 3\) +read A6h",
                                        r"^ok +unit: no gauge, no reply", r"^FAILED$"]))
        CHECKS.append(check("Blazie emulator: battery gauge CONTROL, Braille Lite ENG (bits reversed, must fail)",
                            [BATTERY, "bl"] + BL_ENG, env={"BL_GAUGE_BREAK": "msb"}, expect_fail=True,
                            fail_marks=[r"^FAIL percentages, charging or not +12 of 14 wrong",
                                        r"^FAIL a steady reading stays steady +6 of 6 wrong",
                                        r"^ok +a new unit: 100 percent", r"^FAILED$"]))
        CHECKS.append(check("Blazie emulator: battery gauge CONTROL (the 3 ms break, double speed, must fail)",
                            [BATTERY, "unit"], env={"BL_GAUGE_BREAK": "tb"}, expect_fail=True,
                            fail_marks=[r"^FAIL unit: the double-speed upgrade's break +no reply",
                                        r"^ok +unit: a read ", r"^FAILED$"]))
        CHECKS.append(check("Blazie emulator: battery gauge CONTROL, Braille Lite ENG (the 3 ms break, must fail)",
                            [BATTERY, "bl"] + BL_ENG, env={"BL_GAUGE_BREAK": "tb"}, expect_fail=True,
                            fail_marks=[r"^FAIL with the double-speed upgrade on ",
                                        r"^ok +percentages, charging or not", r"^FAILED$"]))
        # the Braille 'n Speak 2000 has the same gauge routines and no display: its words are read from its RAM
        BNS_ENG = [os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", "bns2000", f)
                   for f in ("BS03ENG.BNS", "bs03eng_fresh.state")]
        if all(os.path.isfile(f) for f in BNS_ENG):
            CHECKS.append(check("Blazie emulator: battery gauge, Braille 'n Speak 2000 ENG",
                                [BATTERY, "bns"] + BNS_ENG))
            CHECKS.append(check("Blazie emulator: battery gauge CONTROL, Braille 'n Speak 2000 ENG (bits reversed, "
                                "must fail)", [BATTERY, "bns"] + BNS_ENG, env={"BL_GAUGE_BREAK": "msb"},
                                expect_fail=True,
                                fail_marks=[r"^FAIL percentages, charging or not +12 of 14 wrong",
                                            r"^ok +its words not in RAM before the first %", r"^FAILED$"]))
            CHECKS.append(check("Blazie emulator: battery gauge CONTROL, Braille 'n Speak 2000 ENG (the 3 ms break, "
                                "must fail)", [BATTERY, "bns"] + BNS_ENG, env={"BL_GAUGE_BREAK": "tb"},
                                expect_fail=True,
                                fail_marks=[r"^FAIL with the double-speed upgrade on ",
                                            r"^ok +percentages, charging or not", r"^FAILED$"]))
        # the Type 'n Speak has no gauge, only a low-battery line: low, it says "battery low." five times from a start
        # (English and Spanish: the test finds each firmware's count of warnings from its code)
        for name in ("TNSENG.TNS", "TNSSPA.TNS"):
            tfw = os.path.join(os.path.dirname(TNS_ENG), name)
            if not os.path.isfile(tfw):
                continue
            CHECKS.append(check("Blazie emulator: low-battery line, Type 'n Speak %s" % name, [BATTERY, "tns", tfw]))
            CHECKS.append(check("Blazie emulator: low-battery line CONTROL, Type 'n Speak %s (the line left high, "
                                "must fail)" % name, [BATTERY, "tns", tfw], env={"TNS_BATTERY_BREAK": "1"},
                                expect_fail=True,
                                fail_marks=[r"^FAIL 10 percent: five warnings, no more +0 warnings",
                                            r"^ok +50 percent: none", r"^FAILED$"]))
        # the Braille 'n Speak 640's low-battery line, bit 7 of its keyboard's byte: low, a key brings "battery low."
        for build, fw, st in (("june2003", "BSPENG.BNS", "bspeng_fresh.state"),
                              ("issue15", "BSPENG.BNS", "bspeng_2000_fresh.state"),
                              ("issue15", "bsppla.bns", "bsppla_fresh.state")):
            B640 = [os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", "bns640", build, f)
                    for f in (fw, st)]
            if all(os.path.isfile(f) for f in B640):
                CHECKS.append(check("Blazie emulator: low-battery line, Braille 'n Speak 640 %s/%s" % (build, fw),
                                    [BATTERY, "bns640"] + B640))
                CHECKS.append(check("Blazie emulator: low-battery line CONTROL, Braille 'n Speak 640 %s/%s (the "
                                    "line left clear, must fail)" % (build, fw), [BATTERY, "bns640"] + B640,
                                    env={"BL_BATTERY_LOW_BREAK": "1"}, expect_fail=True,
                                    fail_marks=[r"^FAIL 10 percent: a key, then a warning +0 warnings",
                                                r"^ok +50 percent: none", r"^FAILED$"]))
    # the file flash (src/apps/blazie/test_flash.c; Jayson, Timothy): the Type 'n Speak's ID check passes and its flash
    # is initialised, the erase takes a 29F016's 32 s plus its 14.4 s preprogramming (every byte to 00h first) with the
    # firmware's chirps through the chip, the initialised flash
    # kept across a save and restart; the Braille Lite's reset erases with the same chirps, and a file moved to flash
    # lands in the 2 MB chip the firmware manages and survives a restart.  Controls: each must fail on its checks.
    FLASH = os.path.join(EMU, "test_flash.exe")
    if os.path.isfile(FLASH):
        BL_FLASH = ["bl", os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]
        CHECKS.append(check("Blazie emulator: file flash, Braille Lite", [FLASH] + BL_FLASH))
        CHECKS.append(check("Blazie emulator: file flash CONTROL (Braille Lite, erase at once, must fail)",
                            [FLASH] + BL_FLASH + ["--break=instant"], expect_fail=True,
                            fail_marks=[r"^FAIL Braille Lite reset: erase and chirps .* ran 0\.0 s.* 0 chirps",
                                        r"^ok +a flash file in the fourth 512 KB", r"^FAILED$"]))
        CHECKS.append(check("Blazie emulator: file flash CONTROL (Braille Lite, banks on 512 KB, must fail)",
                            [os.path.join(EMU, "test_flash_break.exe")] + BL_FLASH, expect_fail=True,
                            fail_marks=[r"^ok +Braille Lite reset: erase and chirps",
                                        r"^FAIL a flash file in the fourth 512 KB +top of the 2 MB: FF FF",
                                        r"^FAIL the flash file kept across a restart +saved 786432 bytes", r"^FAILED$"]))
        # the erase without its embedded preprogramming (flash29.c FLASH29_NO_PREPROGRAM: 32 s and 18 chirps, as
        # before; users: the flash initialization beeps)
        CHECKS.append(check("Blazie emulator: file flash CONTROL (Braille Lite, erase without preprogramming, must fail)",
                            [os.path.join(EMU, "test_flash_old.exe")] + BL_FLASH, expect_fail=True,
                            fail_marks=[r"^FAIL Braille Lite reset: erase and chirps .* ran 3[12]\.\d s.* 18 chirps",
                                        r"^ok +a flash file in the fourth 512 KB", r"^FAILED$"]))
        for name in ("TNSENG.TNS", "TNSSPA.TNS"):
            if os.path.isfile(os.path.join(TNS_DIR, name)):
                CHECKS.append(check("Blazie emulator: file flash, Type 'n Speak %s" % name[3:6],
                                    [FLASH, "tns", os.path.join(TNS_DIR, name)]))
        TNS_FLASH = ["tns", os.path.join(TNS_DIR, "TNSENG.TNS")]
        if os.path.isfile(TNS_FLASH[1]):
            CHECKS.append(check("Blazie emulator: file flash CONTROL (Type 'n Speak, erase at once, must fail)",
                                [FLASH] + TNS_FLASH + ["--break=instant"], expect_fail=True,
                                fail_marks=[r"^ok +flash ID accepted", r"^FAIL erase takes the chip's time +the erase ran 0\.0",
                                            r"^FAIL erase chirps +0 sounds", r"^FAILED$"]))
            CHECKS.append(check("Blazie emulator: file flash CONTROL (Type 'n Speak, saved before initialising, must fail)",
                                [FLASH] + TNS_FLASH + ["--break=persist"], expect_fail=True,
                                fail_marks=[r"^ok +erase chirps", r"^FAIL flash kept across save and restart .* 1 chip erases",
                                            r"^FAILED$"]))
            CHECKS.append(check("Blazie emulator: file flash CONTROL (Type 'n Speak, a 29F040's ID, must fail)",
                                [os.path.join(EMU, "test_flash_break.exe")] + TNS_FLASH, expect_fail=True,
                                fail_marks=[r"^FAIL flash ID accepted, flash initialised +0 chip erase", r"^FAILED$"]))
            CHECKS.append(check("Blazie emulator: file flash CONTROL (Type 'n Speak, erase without preprogramming, "
                                "must fail)", [os.path.join(EMU, "test_flash_old.exe")] + TNS_FLASH, expect_fail=True,
                                fail_marks=[r"^ok +flash ID accepted", r"^FAIL erase takes the chip's time +the erase ran "
                                            r"3[12]\.\d s", r"^ok +flash kept across save and restart", r"^FAILED$"]))
# the firmware update (src/apps/blazie/test_update.c; Fireborn, Tomi: "it rapidly beeps after starting the update"):
# the German update program run on the English unit into the program flash's second bank -- it ends on its steady
# tone, bank a stays English and bank b is the German image byte for byte, and after a power-on p-chord l starts the
# unit in German; and the emulator keeps that bank beside its state (emu_save's STATE.program) and puts it back.
# Controls: the program flash's writes dropped (as before 0.8), the bank not kept, and a sector erase taking no more
# sectors, each failing where it must.
UPDATE = os.path.join(EMU, "test_update.exe")
UPD_DE = [os.path.join(ENG, n) for n in ("Lite2000_de.BNS", "lite2000_de_fresh.state")]
if os.path.isfile(UPDATE) and all(os.path.isfile(p) for p in UPD_DE):
    UPD_ARGS = [os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")] + UPD_DE
    CHECKS.append(check("Blazie emulator: the firmware update into bank b, then p-chord l", [UPDATE] + UPD_ARGS))
    CHECKS.append(check("Blazie emulator: firmware update CONTROL (program flash writes dropped, must fail)",
                        [os.path.join(EMU, "test_update_break.exe")] + UPD_ARGS, expect_fail=True,
                        fail_marks=[r"^FAIL the update ends on its tone .*; 0 program flash writes$",
                                    r"^ok +bank a: the English unit, untouched",
                                    r"^FAIL p-chord l starts the updated bank .*AS the English one's$",
                                    r"^update: FAILED$"]))
    CHECKS.append(check("Blazie emulator: firmware update CONTROL (an updated bank not kept, must fail)",
                        [os.path.join(EMU, "test_update_nokeep.exe")] + UPD_ARGS, expect_fail=True,
                        fail_marks=[r"^ok +bank b: the update's image ", r"^FAIL kept beside the state ",
                                    r"^FAIL put back on the next start +bank b is NOT the updated one",
                                    r"^update: FAILED$"]))
    CHECKS.append(check("Blazie emulator: firmware update CONTROL (one sector per erase, must fail)",
                        [os.path.join(EMU, "test_update_single.exe")] + UPD_ARGS, expect_fail=True,
                        fail_marks=[r"^ +first difference at 10000h: ",
                                    r"^FAIL bank b: the update's image ",
                                    r"^ok +bank a: the English unit, untouched", r"^update: FAILED$"]))
# Blazie's name brander (src/apps/blazie/test_brand.c), when firmware/blazie/ has BSNAME.BNS (never in the repo):
# run on the English unit as Blazie's guide says, it programs the owner's name at the program flash's 00090h and
# nothing else; p-chord th then says "owner is" and the name; and the emulator keeps the name beside its state
# (STATE.program) and puts it back, as a real unit keeps it through cold resets.  Controls: the name not kept (as
# before), and the program flash's writes dropped, each failing where it must.
BRAND = os.path.join(EMU, "test_brand.exe")
BRAND_FW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie")
BRAND_ARGS = [os.path.join(BRAND_FW, n) for n in ("BL2ENG.BNS", "bl2_2003_warm.state", "BSNAME.BNS")]
if os.path.isfile(BRAND) and all(os.path.isfile(p) for p in BRAND_ARGS):
    CHECKS.append(check("Blazie emulator: the name brander, its name said and kept", [BRAND] + BRAND_ARGS))
    CHECKS.append(check("Blazie emulator: name brander CONTROL (the name not kept, must fail)",
                        [os.path.join(EMU, "test_brand_nokeep.exe")] + BRAND_ARGS, expect_fail=True,
                        fail_marks=[r"^ok +the brander writes the name ", r"^ok +p-chord th says the owner ",
                                    r"^FAIL the name put back on the next start +00090h FF FF",
                                    r"^FAIL removed when the name is blanked ", r"^brand: FAILED$"]))
    CHECKS.append(check("Blazie emulator: name brander CONTROL (program flash writes dropped, must fail)",
                        [os.path.join(EMU, "test_brand_break.exe")] + BRAND_ARGS, expect_fail=True,
                        fail_marks=[r"^FAIL the brander writes the name +00090h FF FF .*, 0 writes;",
                                    r"^FAIL p-chord th says the owner ", r"^brand: FAILED$"]))
# files in and out of the units without the serial cable (src/apps/blazie/test_files.c, src/csrc/blazie/bl_files.c;
# Tomi, for Jage and Jayson): files the firmware made with its own commands exported exactly (the open file with the
# text typed since it was opened); an image imported (RAM, flash, a new folder, PC line ends, a file before the open
# one dropped) and then listed with sizes, typed into and moved RAM<->flash by the unit's own commands, byte for
# byte, its flash allocator agreeing with our free space; export-import-export the same image, on the unit and on a
# fresh one.  Every unit (English and Spanish).  Controls, each one bug put back: 1 the open file's live pointers
# ignored, 2 new flash blocks not marked used, 3 a RAM file's end of text one short, 4 dates dropped, 5 the open
# file's number not followed when an earlier file goes, 6 a binary file's line ends converted (issue #16: a compiled
# BASIC program's 0Ah bytes made 0Dh, so it stopped after its first statement).
FILES = os.path.join(EMU, "test_files.exe")
FW_BLAZIE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie")
if os.path.isfile(FILES):
    FILES_BL = [FILES, "bl", os.path.join(FW_BLAZIE, "BL2ENG.BNS"), os.path.join(FW_BLAZIE, "bl2_2003_warm.state")]
    CHECKS.append(check("Blazie emulator: files in and out, Braille Lite ENG", FILES_BL))
    CHECKS.append(check("Blazie emulator: files in and out, Braille Lite SPA",
                        [FILES, "bl", os.path.join(FW_BLAZIE, "spanish", "BL2SPA.BNS"),
                         os.path.join(FW_BLAZIE, "spanish", "bl2spa_fresh.state")]))
    for name in ("TNSENG.TNS", "TNSSPA.TNS"):
        if os.path.isfile(os.path.join(FW_BLAZIE, "tns", name)):
            CHECKS.append(check("Blazie emulator: files in and out, Type 'n Speak %s" % name[3:6],
                                [FILES, "tns", os.path.join(FW_BLAZIE, "tns", name)]))
    for brk, marks in (
            ("1", [r"^ok +export: a file the unit made", r"^FAIL export: the open file, typed into since opened .*\"abc\"",
                   r"^FAILED$"]),
            ("2", [r"^FAIL import: done, the file system's rules hold .*not marked used", r"^FAILED$"]),
            ("3", [r"^FAIL the unit lists the imported files, with sizes .*imported 23 not listed",
                   r"^FAIL the unit reads an imported RAM file \(moved to flash\)", r"^FAILED$"]),
            ("4", [r"^ok +export, import, export: the same image",
                   r"^FAIL export, import into a fresh unit, export: the same", r"^FAILED$"]),
            ("5", [r"^ok +import: done", r"^FAIL the open file goes on after the import", r"^FAILED$"]),
            ("6", [r"^ok +import: done", r"^FAIL import: a binary file byte for byte .*differs at byte 1: 0D, not 0A",
                   r"^FAILED$"])):
        CHECKS.append(check("Blazie emulator: files CONTROL (break %s, must fail)" % brk, FILES_BL + ["--break=" + brk],
                            expect_fail=True, fail_marks=marks))
    if os.path.isfile(os.path.join(FW_BLAZIE, "tns", "TNSENG.TNS")):   # the Type 'n Speak's open-file number (51 back)
        CHECKS.append(check("Blazie emulator: files CONTROL (Type 'n Speak, break 5, must fail)",
                            [FILES, "tns", os.path.join(FW_BLAZIE, "tns", "TNSENG.TNS"), "--break=5"], expect_fail=True,
                            fail_marks=[r"^FAIL the open file goes on after the import", r"^FAILED$"]))
        # the Type 'n Speak's real cold reset (Timothy, Jayson): the old cold start's keys put back (tns_board.h
        # tns_cold_break) reach only the warm reset -- no file system, no folders: the first file loses its first
        # character and the unit cannot move it to flash
        CHECKS.append(check("Blazie emulator: files CONTROL (Type 'n Speak, the old cold start, must fail)",
                            [FILES, "tns", os.path.join(FW_BLAZIE, "tns", "TNSENG.TNS"), "--break=cold"],
                            expect_fail=True,
                            fail_marks=[r"^FAIL the factory start set the unit up +RAM file system NOT set up, flash "
                                        r"set up, folders NOT set up",
                                        r"^FAIL the unit's first file, moved to flash, whole +notes \"\?ello world"
                                        r"\\rline two\" in RAM", r"^FAILED$"]))
        # ... and a unit the previews saved that way (src/apps/blazie/tns_rescue.c): told apart, set up anew with its
        # RAM files, the flash file it lost named; its control leaves the old cold start on through the rescue
        RESCUE = [os.path.join(EMU, "test_rescue.exe"), os.path.join(FW_BLAZIE, "tns", "TNSENG.TNS")]
        if os.path.isfile(RESCUE[0]):
            CHECKS.append(check("Blazie emulator: a Type 'n Speak never set up, rescued", RESCUE))
            CHECKS.append(check("Blazie emulator: rescue CONTROL (the old cold start left on, must fail)", RESCUE,
                                env={"TEST_RESCUE_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^ok +the old unit told apart, its files found",
                                            r"^FAIL rescued: set up anew, its files carried +the unit's own setup did "
                                            r"not complete", r"^FAILED$"]))
    # ... and the images in another program: 7-Zip (when this machine has it) extracts a packed image and a unit's
    # export exactly; its control writes the long names with a wrong checksum (7-Zip then shows 8.3 aliases)
    SEVEN = shutil.which("7z") or os.path.join(os.environ.get("ProgramFiles", ""), "7-Zip", "7z.exe")
    if os.path.isfile(SEVEN) and os.path.isfile(os.path.join(EMU, "blazie_files.exe")):
        Z7 = [PY, "files_7zip.py", os.path.join(EMU, "blazie_files.exe"),
              os.path.join(FW_BLAZIE, "bl2_2003_warm.state"), SEVEN]
        CHECKS.append(check("Blazie emulator: disk images in 7-Zip", Z7))
        CHECKS.append(check("Blazie emulator: disk images in 7-Zip CONTROL (long names broken, must fail)", Z7,
                            env={"TEST_FILES_FAT_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL 7-Zip extracts a packed image exactly .*extra .*~1",
                                        r"^FAIL 7-Zip reads a unit's export as the unit holds it", r"^FAILED$"]))
# Firmware > "Load programs into flash" (people's ask: games without an image or a cable), as blazie_files add: one
# batch into flash startup, all or nothing -- names the unit has refused unless --replace, a dry run, a batch too
# big for the flash, two PC files of one unit name.  Control: a new flash file's entry in folder 0 (bl_files.h
# blf_break 7, the previews' lost files) -- the files missing and the batch breaking the file system's rules
if os.path.isfile(os.path.join(EMU, "blazie_files.exe")):
    ADD = [PY, "files_add.py", os.path.join(EMU, "blazie_files.exe"), os.path.join(FW_BLAZIE, "bl2_2003_warm.state")]
    CHECKS.append(check("Blazie emulator: programs into flash (blazie_files add)", ADD))
    CHECKS.append(check("Blazie emulator: programs into flash CONTROL (entries in folder 0, must fail)", ADD,
                        env={"TEST_FILES_BREAK": "7"}, expect_fail=True,
                        fail_marks=[r"^FAIL 1\. the batch added .*marked used but no file's",
                                    r"^FAIL 1\. the program in flash startup, byte for byte +no file",
                                    r"^ok +4\. too big for the flash", r"^FAILED$"]))
    # blazie_files import --keep-exact (the idea of PR #19): an LF and a CR LF text file kept byte for byte, made CR
    # without it, the options in either order.  Control: blf_break 8, the option ignored
    KEEP = [PY, "files_keep.py", os.path.join(EMU, "blazie_files.exe"), os.path.join(FW_BLAZIE, "bl2_2003_warm.state")]
    CHECKS.append(check("Blazie emulator: an import keeping line ends (blazie_files import --keep-exact)", KEEP))
    CHECKS.append(check("Blazie emulator: an import keeping line ends CONTROL (the option ignored, must fail)", KEEP,
                        env={"TEST_FILES_BREAK": "8"}, expect_fail=True,
                        fail_marks=[r"^FAIL 1\. --keep-exact: the LF file .*first line\\r",
                                    r"^ok +2\. without it: the CR LF file", r"^ok +3\. --keep-exact --dry-run",
                                    r"^FAILED$"]))
# the Braille 'n Speak 2000 (Tomi: the Slovak firmware, a Braille 'n Speak 2000), when firmware/blazie/bns2000/ has
# its English and Slovak firmware and their factory states (src/apps/blazie/make_state.c): the Braille Lite's board
# with no braille display (bl_board.h bl_model).  The units told apart, the voice's import still refusing it; its
# words through the chip's register writes (Slovak at power-on and o-chord t, read in Slovak), with the control (the
# Slovak words asked of the English unit, must fail); the factory states remade by the recipe, byte for byte; and
# the emulator's own checks on both: boot and a chord answered, the clock and keys held through a restart, files in
# and out, the file flash's 2 MB, the serial port.  Model control: the two units swapped must fail.
BNS_DIR = os.path.join(FW_BLAZIE, "bns2000")
BNS_UNITS = (("English", "BS03ENG.BNS", "bs03eng_fresh.state", "en"),
             ("Slovak", "BS2SLL.BNS", "bs2sll_fresh.state", "sk"))
TEST_BNS = os.path.join(EMU, "test_bns.exe")
if os.path.isfile(TEST_BNS) and all(os.path.isfile(os.path.join(BNS_DIR, fw)) and
                                    os.path.isfile(os.path.join(BNS_DIR, st)) for _, fw, st, _ in BNS_UNITS):
    BL_FW =os.path.join(FW_BLAZIE, "BL2ENG.BNS")
    BNS_FWS = [os.path.join(BNS_DIR, fw) for fw in ("BS03ENG.BNS", "BS2SLL.BNS", "BS2ENG.BNS", "BS2ENG99.BNS")
               if os.path.isfile(os.path.join(BNS_DIR, fw))]
    OTHER = [p for p in (os.path.join(FW_BLAZIE, "tns", "TNSENG.TNS"),) if os.path.isfile(p)]
    CHECKS.append(check("Braille 'n Speak 2000: the units told apart", [TEST_BNS, "models", BL_FW] + BNS_FWS
                        + ["--"] + OTHER))
    CHECKS.append(check("Braille 'n Speak 2000: the units told apart CONTROL (swapped, must fail)",
                        [TEST_BNS, "models", BNS_FWS[0], BL_FW], expect_fail=True,
                        fail_marks=[r"^FAIL a Braille Lite 2000 +.*BS03ENG\.BNS: Braille 'n Speak 2000$",
                                    r"^FAIL a Braille 'n Speak 2000 +.*BL2ENG\.BNS: Braille Lite 2000$", r"^FAILED$"]))
    for label, fw, st, lang in BNS_UNITS:
        FW, ST = os.path.join(BNS_DIR, fw), os.path.join(BNS_DIR, st)
        CHECKS.append(check("Braille 'n Speak 2000 %s: its words through the chip" % label,
                            [TEST_BNS, "speech", FW, ST, lang]))
        with open(ST, "rb") as f:
            want = hashlib.sha256(f.read()).hexdigest()
        CHECKS.append(check("Braille 'n Speak 2000 %s: the factory state is the recipe's" % label,
                            [os.path.join(EMU, "make_state.exe"), FW, "english",
                             os.path.join(HERE, "out", "bns_recipe_%s.state" % lang)],
                            ok=lambda out, want=want: (" sha256 %s" % want) in out))
        # the Slovak unit's key-to-sound is its own (~443 ms: its letter-to-sound rules are slower)
        CHECKS.append(check("Braille 'n Speak 2000 %s: the unit, headless" % label,
                            [os.path.join(EMU, "test_emu_unit.exe"), "bl", FW, ST] + (["480"] if lang == "sk" else [])))
        # the Slovak unit takes the date in its own order (the English digits set another date) and says it in
        # Slovak: only the clock read at the start, as for the Spanish Braille Lite
        CHECKS.append(check("Braille 'n Speak 2000 %s: clock%s" % (label, " and held keys" if lang == "en" else ""),
                            [CLOCK, "bl", FW, ST] + (["start"] if lang == "sk" else [])))
        CHECKS.append(check("Braille 'n Speak 2000 %s: files in and out" % label, [FILES, "bl", FW, ST]))
        CHECKS.append(check("Braille 'n Speak 2000 %s: serial port" % label,
                            [os.path.join(EMU, "test_serial.exe"), "bl", FW, ST]))
    CHECKS.append(check("Braille 'n Speak 2000: the Slovak words CONTROL (asked of the English unit, must fail)",
                        [TEST_BNS, "speech", os.path.join(BNS_DIR, "BS03ENG.BNS"),
                         os.path.join(BNS_DIR, "bs03eng_fresh.state"), "sk"], expect_fail=True,
                        fail_marks=[r"^ok +the unit +Braille 'n Speak 2000$",
                                    r"^FAIL Slovak words at power-on +\[B R A E L EH N S P E K T U U TH",
                                    r"^FAIL o-chord t answered in Slovak +\[AH P SCH UH2 N R E S EH T", r"^FAILED$"]))
    # the Slovak unit's names are code page 852 (its "fles subory" folder): put back as 850, they must fail
    CHECKS.append(check("Braille 'n Speak 2000: Slovak names CONTROL (code page 850, must fail)",
                        [FILES, "bl", os.path.join(BNS_DIR, "BS2SLL.BNS"), os.path.join(BNS_DIR, "bs2sll_fresh.state"),
                         "--break=cp"], expect_fail=True,
                        fail_marks=[r"^ok +export: a file the unit made",
                                    r"^FAIL export: the Slovak unit's folder names +.*: no$", r"^FAILED$"]))
    CHECKS.append(check("Braille 'n Speak 2000 English: file flash", [os.path.join(EMU, "test_flash.exe"), "bl",
                        os.path.join(BNS_DIR, "BS03ENG.BNS"), os.path.join(BNS_DIR, "bs03eng_fresh.state")]))
# The Braille 'n Speak 640 (the board with the OKI M6242B clock, src/csrc/blazie/bl_rtc6242.c), when
# firmware/blazie/bns640/ has its images and their factory states (never in the repo; make_state ... english, the
# Polish yes=t): the chip on its own from its data sheet (the leap year, HOLD's carry, the time off, each with its
# control), then each unit headless (boot, keys, latency -- the Polish rules answer slower, as the Slovak 2000's --,
# saved and switched on again, no display) and its serial port; the June 2003 English's clock started from the PC,
# set by its own commands, read back, going on and kept while off (control: the chip left out of the saved state).
# The 640 says 2027 as 2027 (its firmware's own century), so the Braille Lite's year checks are not its.
RTC_TEST = os.path.join(LIB, "test_rtc6242.exe")
if os.path.isfile(RTC_TEST):
    CHECKS.append(check("Braille 'n Speak 640: the OKI clock chip", [RTC_TEST]))
    for arg, mark in (("1", r"^FAIL leap year "), ("2", r"^FAIL HOLD's carry given after "),
                      ("4", r"^FAIL kept time while off ")):
        CHECKS.append(check("Braille 'n Speak 640: the OKI clock chip CONTROL %s (must fail)" % arg, [RTC_TEST, arg],
                            expect_fail=True, fail_marks=[mark, r"^rtc6242: FAILED$"]))
BNS640_DIR = os.path.join(FW_BLAZIE, "bns640")
BNS640_UNITS = (("English", os.path.join("june2003", "BSPENG.BNS"), os.path.join("june2003", "bspeng_fresh.state"), []),
                ("English September 2000", os.path.join("issue15", "BSPENG.BNS"),
                 os.path.join("issue15", "bspeng_2000_fresh.state"), []),
                ("Polish", os.path.join("issue15", "bsppla.bns"), os.path.join("issue15", "bsppla_fresh.state"), ["480"]))
if os.path.isfile(os.path.join(EMU, "test_emu_unit.exe")):
    for label, fw, st, extra in BNS640_UNITS:
        FW, ST = os.path.join(BNS640_DIR, fw), os.path.join(BNS640_DIR, st)
        if not (os.path.isfile(FW) and os.path.isfile(ST)):
            continue
        CHECKS.append(check("Braille 'n Speak 640 %s: the unit, headless" % label,
                            [os.path.join(EMU, "test_emu_unit.exe"), "bl", FW, ST] + extra))
        CHECKS.append(check("Braille 'n Speak 640 %s: serial port" % label,
                            [os.path.join(EMU, "test_serial.exe"), "bl", FW, ST]))
        if label == "English":
            CHECKS.append(check("Braille 'n Speak 640 English: clock", [CLOCK, "bl", FW, ST, "clock"]))
            CHECKS.append(check("Braille 'n Speak 640 English: one-handed mode", [CLOCK, "bl", FW, ST, "onehand"]))
            CHECKS.append(check("Braille 'n Speak 640 English: clock CONTROL (the chip not saved, must fail)",
                                [CLOCK, "bl", FW, ST, "clock"], env={"TEST_RTC_BREAK": "3"}, expect_fail=True,
                                fail_marks=[r"^ok +the clock goes on ", r"^FAIL switched off and on +off 120 s",
                                            r"^FAILED$"]))
# Blazie's games from their disks (src/apps/blazie/test_games.c; RetroBunn, PR #9: Simon locked the unit up at its
# first tone), when firmware/blazie/games/ has them (simon.bns, hangman.bns: never in the repo; absent, no check):
# run from the unit's files with its own command on every unit here.  Simon's first tone and its time-out; Hangman a
# guess answered; the same samples with the bus answered FFh wherever the game does not read it.  Controls: the bus
# answered FFh again (bl_board.h bl_bus_break): Simon silent from its start key, the unit locked up
GAMES = os.path.join(FW_BLAZIE, "games")
# the units a firmware folder can run, one list for every shell (emu_catalog.c): the eight old units unchanged (users'
# saved-state names and settings values), a release unit only when its firmware is there, and a release unit's first
# state its release's own; the control lists a release unit without its firmware and must fail
TEST_CATALOG = os.path.join(EMU, "test_catalog.exe")
if os.path.isfile(TEST_CATALOG):
    CHECKS.append(check("emulator: the units a firmware folder can run (the catalog)", [TEST_CATALOG, FW_BLAZIE]))
    CHECKS.append(check("emulator: the catalog CONTROL (a unit without its firmware, must fail)",
                        [TEST_CATALOG, FW_BLAZIE], env={"CATALOG_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL a folder with two release files", r"^catalog: 2 FAILED$"]))
TEST_GAMES = os.path.join(EMU, "test_games.exe")
if os.path.isfile(TEST_GAMES):
    GAME_UNITS = [("Braille Lite ENG", ["bl", os.path.join(FW_BLAZIE, "BL2ENG.BNS"),
                                        os.path.join(FW_BLAZIE, "bl2_2003_warm.state")])]
    if all(os.path.isfile(os.path.join(BNS_DIR, f)) for f in ("BS03ENG.BNS", "bs03eng_fresh.state")):
        GAME_UNITS.append(("Braille 'n Speak 2000 English", ["bl", os.path.join(BNS_DIR, "BS03ENG.BNS"),
                                                             os.path.join(BNS_DIR, "bs03eng_fresh.state")]))
    if os.path.isfile(os.path.join(FW_BLAZIE, "tns", "TNSENG.TNS")):
        GAME_UNITS.append(("Type 'n Speak ENG", ["tns", os.path.join(FW_BLAZIE, "tns", "TNSENG.TNS"), "-"]))
    for game in ("simon", "hangman"):
        GAME = os.path.join(GAMES, game + ".bns")
        if not os.path.isfile(GAME):
            continue
        for label, unit in GAME_UNITS:
            CHECKS.append(check("Blazie games: %s, %s" % (game.capitalize(), label), [TEST_GAMES, game] + unit + [GAME]))
            if game == "simon" and label != "Braille 'n Speak 2000 English":
                CHECKS.append(check("Blazie games: Simon CONTROL (%s, the bus answered FFh, must fail)" % label,
                                    [TEST_GAMES, game] + unit + [GAME], env={"TEST_GAMES_BREAK": "1"},
                                    expect_fail=True,
                                    fail_marks=[r"^ok +the game runs: its welcome and prompt",
                                                r"^ok +to the start key, the same with the bus FFh",
                                                r"^FAIL the first tone after the start key +none in 2 s",
                                                r"^FAIL the game goes on: its time-out answered", r"^FAILED$"]))
            # ... and Simon put into the flash startup folder as "Load programs into flash" puts it (with a text
            # file, one batch), run from there; control: its entry in folder 0 -- the unit cannot find the game
            if game == "simon":
                CHECKS.append(check("Blazie games: Simon from flash, %s" % label,
                                    [TEST_GAMES, game] + unit + [GAME, "--flash"]))
            if game == "simon" and label == "Braille Lite ENG":
                CHECKS.append(check("Blazie games: Simon from flash CONTROL (%s, entry in folder 0, must fail)" % label,
                                    [TEST_GAMES, game] + unit + [GAME, "--flash"],
                                    env={"TEST_GAMES_FILES_BREAK": "7"}, expect_fail=True,
                                    fail_marks=[r"^FAIL the game in flash startup, a program +simon\.bns: the unit's "
                                                r"directory has no such file",
                                                r"^FAIL the first tone after the start key +none in 2 s",
                                                r"^FAILED$"]))
# the units' 768 KB of RAM kept in their state (src/apps/blazie/test_ram_full.c; a unit in use lost 37 files the
# firmware had put past 7FFFFh): a flash file the unit moves to RAM across 80000h is whole after a save and after
# switching off and on, and with all 768 KB full it stays in flash with every file whole, on the Braille Lite and the
# Braille 'n Speak 2000.  Control: the RAM's first 256 KB saved only (bl_board.h bl_ram_break), as before the fix
TEST_RAM_FULL = os.path.join(EMU, "test_ram_full.exe")
if os.path.isfile(TEST_RAM_FULL):
    RAM_FULL_UNITS = [("Braille Lite ENG", [os.path.join(FW_BLAZIE, "BL2ENG.BNS"),
                                            os.path.join(FW_BLAZIE, "bl2_2003_warm.state")])]
    if all(os.path.isfile(os.path.join(BNS_DIR, f)) for f in ("BS03ENG.BNS", "bs03eng_fresh.state")):
        RAM_FULL_UNITS.append(("Braille 'n Speak 2000 English", [os.path.join(BNS_DIR, "BS03ENG.BNS"),
                                                                 os.path.join(BNS_DIR, "bs03eng_fresh.state")]))
    for label, unit in RAM_FULL_UNITS:
        CHECKS.append(check("emulator: files past the RAM's first 256 KB kept, %s" % label, [TEST_RAM_FULL] + unit))
    CHECKS.append(check("emulator: RAM kept CONTROL (Braille Lite ENG, the first 256 KB saved only, must fail)",
                        [TEST_RAM_FULL] + RAM_FULL_UNITS[0][1], env={"TEST_RAM_FULL_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL across: the file whole, in RAM +in RAM, 10000 of 10000 bytes, not its text",
                                    r"^ok +full: the file whole, left in flash",
                                    r"^FAIL full: the filler files whole", r"^FAILED$"]))
# the emulator's serial port plugged in (src/apps/blazie/test_serial.c; Tomi: WinDisk to the emulated unit): the
# storage handshake WinDisk and PCDISK answer -- XON ENQ out at 19200 8N1, ACK answered with 'C' and NAK not, input
# paced at the baud rate, the directory command out -- on every unit; the Windows COM side (serial_win.c) end to end
# through a named pipe; and the controls, built with the receive path cut: "ACK answered" must FAIL
if os.path.isfile(os.path.join(EMU, "test_serial.exe")):
    SERIAL = os.path.join(EMU, "test_serial.exe")
    for label, fw, state in (("Braille Lite ENG", "BL2ENG.BNS", "bl2_2003_warm.state"),
                             ("Braille Lite SPA", "BL2SPA.BNS", "bl2spa_fresh.state")):
        CHECKS.append(check("Blazie emulator: serial port, %s" % label, [SERIAL, "bl", os.path.join(ENG, fw),
                                                                         os.path.join(ENG, state)]))
    for name in ("TNSENG.TNS", "TNSSPA.TNS"):
        TNS_FW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", "tns", name)
        if os.path.isfile(TNS_FW):
            CHECKS.append(check("Blazie emulator: serial port, Type 'n Speak %s" % name[3:6],
                                [SERIAL, "tns", TNS_FW, "-"]))
    BL_UNIT = [os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]
    CHECKS.append(check("Blazie emulator: serial port through Windows (a named pipe)",
                        [os.path.join(EMU, "test_serial_win.exe")] + BL_UNIT))
    CHECKS.append(check("Blazie emulator: serial port, receive path cut (control)",
                        [os.path.join(EMU, "test_serial_cut.exe"), "bl"] + BL_UNIT, expect_fail=True,
                        fail_marks=[r"^ok +storage: XON ENQ out +sent \[11 05\]$",
                                    r"^FAIL ACK answered +ACK -> nothing back$",
                                    r"^ok +NAK not answered \(control\)"]))
    CHECKS.append(check("Blazie emulator: serial port through Windows, receive path cut (control)",
                        [os.path.join(EMU, "test_serial_win_cut.exe")] + BL_UNIT, expect_fail=True,
                        fail_marks=[r"^ok +XON ENQ reach the far end", r"^FAIL ACK answered +ACK -> nothing back$"]))
# head-of-speech latency (Tomi, 2026-09-30: "it feels like a virtual machine"), in emulated time where it can be: the
# emulator's key-to-sound (inside the headless checks above: "key latency", and "quick key response", the opt-in), with
# its control (quick response never switched on must fail); and the Braille Lite driver's open channel, which must not
# queue the speech still playing as idle audio in front of new speech, with its control (0.6.0's pacing put back)
if os.path.isfile(os.path.join(EMU, "test_emu_unit.exe")):
    CHECKS.append(check("Blazie emulator: quick key response CONTROL (never on, must fail)",
                        [os.path.join(EMU, "test_emu_unit.exe"), "bl", os.path.join(ENG, "BL2ENG.BNS"),
                         os.path.join(ENG, "bl2_2003_warm.state")], env={"TEST_EMU_QUICK_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^ok +key latency ", r"^FAIL quick key response +key to first sound", r"^FAILED$"]))
    # the double-speed upgrade (emu_set_double_speed, the apps' setting): its control never installs it
    CHECKS.append(check("Blazie emulator: double-speed upgrade CONTROL (never installed, must fail)",
                        [os.path.join(EMU, "test_emu_unit.exe"), "bl", os.path.join(ENG, "BL2ENG.BNS"),
                         os.path.join(ENG, "bl2_2003_warm.state")], env={"TEST_EMU_DOUBLE_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^ok +quick key response ", r"^FAIL double speed +after",
                                                      r"^FAILED$"]))
# (all four time speech in wall-clock ms against limits of 60 to 250 ms: alone, after the others -- under the
# suite's load the 0.9.5 suite saw A, a 17 ms case by hand, past its limit and the plain-wait control fail it)
CHECKS.append(check("open channel: new speech not queued behind it", [PY, "tail_latency.py"], alone=True))
CHECKS.append(check("open channel CONTROL (0.6.0 pacing, must fail)", [PY, "tail_latency.py"],
                    env={"TAIL_LATENCY_BREAK": "1"}, expect_fail=True, alone=True,
                    fail_marks=[r"^FAIL A whine on, keep open, no cancel ", r"^ok +B whine off",
                                r"^tail latency: \d FAILED$"]))   # 0.6.0 whole can delay D and E too, under load
# Tomi (0.7 test build): with keep open, a follow-up utterance paused longer -- the idle audio still queued (up to
# IDLE_AHEAD_S and a block) played before it; now dropped once the last speech has played (the player's onDone)
CHECKS.append(check("open channel CONTROL (idle audio left queued, must fail)", [PY, "tail_latency.py"],
                    env={"TAIL_LATENCY_BREAK": "queued"}, expect_fail=True, alone=True,
                    fail_marks=[r"^FAIL A whine on, keep open, no cancel .*B \+ 40 ms", r"^ok +B whine off",
                                r"^tail latency: [12] FAILED$"]))   # D may fail too: the queue delays it as well
# ... and while the last speech's onDone is still due (Astra, Reply 109): NVDA's player calls it only from feed/sync on
# the feeding thread, so the wait must service it (an empty feed) and a cancel must end it; the plain wait put back
# stalled ~0.5 s, even after a cancel -- D and E must fail
CHECKS.append(check("open channel CONTROL (plain wait on the last onDone, must fail)", [PY, "tail_latency.py"],
                    env={"TAIL_LATENCY_BREAK": "plainwait"}, expect_fail=True, alone=True,
                    fail_marks=[r"^ok +A whine on", r"^FAIL D next speech while the last onDone is due",
                                r"^FAIL E cancel inside that wait", r"^tail latency: 2 FAILED$"]))
# ... and the opt-in, EXPERIMENTAL "run ahead" mode (src/csrc/blazie/run_ahead.h; Astra, Reply 107).  Its contract on a
# synthetic board (test_run_ahead.exe: completion, limits, allocation failures, the 5 ms classification), each control
# putting one 0.7-draft behaviour back; then against today's lockstep through bl.dll (run_ahead_equiv.py): values
# whole-phrase identical (cancel-prefix matches counted apart), every say observed done, no audio or speech after done,
# the replay = the capture, head latency; each guard with its control
RA_TEST = os.path.join(LIB, "test_run_ahead.exe")
if os.path.isfile(RA_TEST):
    CHECKS.append(check("run ahead contract (synthetic board)", [RA_TEST]))
    # (Astra, Reply 112) a chip's request is not silence: the final load spoken and held is never complete, its
    # cleanup pause is (old-request: complete at the request, 4410 of 4410 samples still audible after); an error is
    # sticky until reset (old-sticky)
    for arg, marks in (
            ("old-completion", [r"^FAIL last load, no cleanup \(held: not complete\): complete while it sounded 1, "
                                r"ended held 0, audible after its end 4410 of 4410 samples$",
                                r"^FAIL final load never ends: ended as state 5 ",
                                r"^run ahead contract: 4 of 13 FAILED$"]),
            ("old-limit", [r"^FAIL owed, first load at 3\.1 s: ended as state 5 \(limit = 6\)",
                           r"^run ahead contract: 1 of 13 FAILED$"]),
            ("old-alloc", [r"^FAIL allocation fails \(acknowledgements\): ended as state 5 .* after 300 of 300 loads$",
                           r"^FAIL allocation fails \(writes\): ended as state 6 .* after 1024 of 1050 writes$",
                           r"^run ahead contract: 3 of 13 FAILED$"]),
            ("old-reading", [r"^FAIL 5 ms threshold .*first wrong: load 5 answered 0\.0\d\d ms after the request$",
                             r"^FAIL slow service \(50 ms answers in speech\): worst answer off by 49\.9\d\d ms",
                             r"^run ahead contract: 2 of 13 FAILED$"]),
            ("old-settle", [r"^FAIL cancel while capturing: the unit settles first: mid-routine at the stop 1, waits "
                            r"for an interrupt at the cancel 0, 0 of its writes dropped",
                            r"^run ahead contract: 1 of 13 FAILED$"]),
            ("old-request", [r"^FAIL last load, no cleanup \(held: not complete\): complete while it sounded 1, ended "
                             r"held 0, audible after its end 4410 of 4410 samples$",
                             r"^ok +last load, then a cleanup pause \(complete\)",
                             r"^run ahead contract: 1 of 13 FAILED$"]),
            ("old-sticky", [r"^FAIL an error is sticky until reset: ended as state 7 \(error = 7\), a new start over it "
                            r"refused 0", r"^run ahead contract: 1 of 13 FAILED$"])):
        CHECKS.append(check("run ahead contract CONTROL (%s, must fail)" % arg, [RA_TEST, arg], expect_fail=True,
                            fail_marks=marks))
if os.path.isfile(os.path.join(LIB, "x64", "bl.dll")):
    CHECKS.append(check("run ahead = lockstep, English (values; done; after done; head latency)",
                        [PY, "run_ahead_equiv.py"]))
    CHECKS.append(check("run ahead = lockstep, Spanish (values; done; after done; head latency)",
                        [PY, "run_ahead_equiv.py", "--es"]))
    RA_SUM = r"^run ahead vs lockstep \(English\): \d+ utterances, .*, %d FAILED$"
    for what, env, args, marks in (
            ("a value flipped", {"RUN_AHEAD_EQUIV_FLIP": "1"}, ["--quick"],
             [r"^FAIL case 1 block 1: write values DIFFER at write \d+$",
              r"^FAIL 1\.1 Hello\. +REPLAY DIFFERS FROM CAPTURE", RA_SUM % 2]),
            ("left off, the head", {"RUN_AHEAD_EQUIV_OFF": "1"}, ["--quick"],
             # left off, "run ahead" is the lockstep: its head the same, over the 100 ms limit (MAME: 120.8 ms; the
             # z180emu core's was 123.0)
             [r"^FAIL 1\.3 Select synthesizer dialog +head (1\d\d\.\d) -> \1 ms", RA_SUM % 3]),
            ("busy never false", {"RUN_AHEAD_EQUIV_NEVER": "1", "RUN_AHEAD_EQUIV_SAY_LIMIT": "3"}, ["--cases=1"],
             [r"^FAIL 1\.1 Hello\. +NEVER DONE \(run ahead, 3 s\)$", RA_SUM % 3]),
            ("audio silenced", {"RUN_AHEAD_EQUIV_MUTE": "1"}, ["--cases=1"],
             [r"^FAIL 1\.1 Hello\. +NO FIRST AUDIO \(run ahead\)$", RA_SUM % 3]),
            ("last spoken load dropped", {"RUN_AHEAD_EQUIV_DROP_SPOKEN": "1"}, ["--cases=1"],
             [r"^FAIL case 1 block 1: a SPOKEN LOAD \(2B\) in the \d+-write suffix that only the lockstep has$",
              RA_SUM % 2]),
            ("0.7 draft end rule", {"RUN_AHEAD_EQUIV_OLD_SUFFIX": "1"}, ["--selftest"],
             [r"^FAIL the end rule: a missing final spoken load ACCEPTED \(Astra's case\)",
              r"^run ahead vs lockstep \(end rule\): 1 FAILED$"]),
            # (v0.20: with the measured glide law "Hello."'s tail ends before done; the dialog's still runs past it)
            ("0.7 draft completion", {"RUN_AHEAD_EQUIV_BREAK": "completion"}, ["--cases=1"],
             [r"^FAIL 1\.3 Select synthesizer dialog +AUDIO AFTER DONE \(run ahead\): \d+ samples", RA_SUM % 1]),
            ("a spoken load flipped where a setting came mid-line", {"RUN_AHEAD_EQUIV_FLIP": "send_mid"},
             ["--cases=9"], [r"^FAIL case 9 block 1: write values DIFFER at write \d+$", RA_SUM % 2])):
        CHECKS.append(check("run ahead CONTROL (%s, must fail)" % what, [PY, "run_ahead_equiv.py"] + args, env=env,
                            expect_fail=True, fail_marks=marks))
    # at 44.1 kHz: a block's rounding sliver once ran a lockstep slice in the middle of the script, and the unit
    # stalled (found by lane 2); its control puts that back
    CHECKS.append(check("run ahead = lockstep, English at 44.1 kHz", [PY, "run_ahead_equiv.py", "--rate=44100"]))
    CHECKS.append(check("run ahead CONTROL (the 0.7 draft's sliver slice at 44.1 kHz, must fail)",
                        [PY, "run_ahead_equiv.py", "--rate=44100", "--cases=1"],
                        env={"RUN_AHEAD_EQUIV_BREAK": "sliver", "RUN_AHEAD_EQUIV_SAY_LIMIT": "5"}, expect_fail=True,
                        fail_marks=[r"^FAIL 1\.3 Select synthesizer dialog +NEVER DONE \(run ahead, 5 s\)", RA_SUM % 2]))
    # the two lanes (run_ahead_lanes.py): lane 1, the lockstep's own schedule replayed from the capture -- times,
    # values, request boundaries and audio identical; lane 2, the deliberate retiming classified and bounded against
    # a finer and finer lockstep.  Their controls: the schedule shifted a sample, a boundary moved, answers misjudged
    CHECKS.append(check("run ahead lanes 1 and 2, English", [PY, "run_ahead_lanes.py"]))
    # (0.7, after the MAME switch; not user-facing) the TEST-ONLY paced replay (bh_pace, run_ahead.c's `if (r->pace)`)
    # rounds to whole samples and overshoots by one when under half a sample remains.  Spanish lane 1 case 2 hit it at
    # writes 2040-2045, 22.7 us late, and was held as a KNOWN failure; since 0.7.6's hard G (hold_release) the case's
    # "luego" brings everything after its G 0.63 ms earlier, no write lands under half a sample from a pacing step and
    # the case passes.  The rounding is still in run_ahead.c (its fix after the release), so it keeps its own fixture:
    CHECKS.append(check("run ahead lanes 1 and 2, Spanish", [PY, "run_ahead_lanes.py", "--es"]))
    # KNOWN FAILURE, held as a fixture (Astra, Reply 151: a newly passing scenario is not a repaired bug): the same
    # Spanish lanes with the chip's hard G off (--hard-g-off, params hold_release False = 0.7.5's chip, bit for bit)
    # put the writes back at their old times, where the paced replay overshoots by one sample at writes 2040-2045.
    # It must fail in exactly this way; it fails this check if it ever passes or fails anywhere else -- the day
    # run_ahead.c's rounding is fixed, this becomes a plain check
    CHECKS.append(check("run ahead lanes, Spanish, hard G off (KNOWN: test-only pacing rounding, after 0.7)",
                        [PY, "run_ahead_lanes.py", "--es", "--hard-g-off"], expect_fail=True,
                        fail_marks=[r"^ok +lane 1 case 1: ", r"^FAIL lane 1 case 2: TIME differs at write 2044: 7\.316882 -> 7\.316905 s",
                                    r"^ok +lane 1 case 3: ", r"^run ahead lanes \(Spanish\): 1 FAILED$"]))
    LANES_SUM = r"^run ahead lanes \(English\): %d FAILED$"
    for what, brk, args, marks in (
            ("lane 1, schedule a sample late", "pace", ["--lane=1"],
             [r"^FAIL lane 1 case 1: TIME differs at write \d+: .*; AUDIO differs from sample \d+", LANES_SUM % 2]),
            ("lane 1, a boundary moved", "segment", ["--lane=1"],
             [r"^FAIL lane 1 case 1: SEGMENT boundary at write \d+ in the capture only$", LANES_SUM % 2]),
            ("lane 2, answers misjudged", "class", ["--lane=2"],
             [r"^FAIL lane 2 case 1 step 0\.5000 ms: UNCLASSIFIED 40 ", LANES_SUM % 4])):
        CHECKS.append(check("run ahead lanes CONTROL (%s, must fail)" % what, [PY, "run_ahead_lanes.py", "--quick"] + args,
                            env={"RUN_AHEAD_LANES_BREAK": brk}, expect_fail=True, fail_marks=marks))
    # the firmware and board state at semantic checkpoints (run_ahead_state.py), and the same continuation after them,
    # without and with a cancel mid-utterance: every checkpoint must agree but for the named, justified differences
    # (per-checkpoint timing, the stack below SP, the firmware's seconds counters; after a cancel, what the unit read
    # ahead of the listener).  Its controls: one RAM byte changed; the cancel's leak put back (RA_BRK_SETTLE: the
    # respoken utterance led by cancelled text, write 12 of 175/181, as it was)
    for lang in ([], ["--es"]):
        what = "Spanish" if lang else "English"
        CHECKS.append(check("run ahead state = lockstep at checkpoints, no cancel, %s" % what,
                            [PY, "run_ahead_state.py", "--no-cancel"] + lang))
        CHECKS.append(check("run ahead state = lockstep at checkpoints, a cancel then respeech, %s" % what,
                            [PY, "run_ahead_state.py"] + lang))
    CHECKS.append(check("run ahead state CONTROL (a RAM byte changed, must fail)",
                        [PY, "run_ahead_state.py", "--no-cancel"], env={"RUN_AHEAD_STATE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL setting .*FINDING: RAM 1 cells beyond timing's: FFF00 00/5A$",
                                    r"^run ahead state \(English\): 1 FAILED$"]))
    CHECKS.append(check("run ahead state CONTROL (the cancel's leak put back, must fail)",
                        [PY, "run_ahead_state.py"], env={"RUN_AHEAD_STATE_BREAK": "settle"}, expect_fail=True,
                        fail_marks=[r"^FAIL cancelled .*FINDING: RAM 4 cells beyond timing's: 433AB 0D/61 433AC FF/61 ",
                                    r"^FAIL respoken .*writes DIFFER at 12 of 175/181",
                                    r"^run ahead state \(English\): \d+ FAILED$"]))
    # a cancel, then at once a new say (run_ahead_cancel.py): the new utterance begins with its own phonemes, over
    # sweeps of the cancel time (with and without history, and in the driver's 30 ms blocks); the lockstep's own rarer
    # line-boundary race is reported, not gated.  Its control puts the leak back
    for lang in ([], ["--es"]):
        CHECKS.append(check("run ahead cancel: no cancelled text at the next head, %s" % ("Spanish" if lang else "English"),
                            [PY, "run_ahead_cancel.py"] + lang))
    CHECKS.append(check("run ahead cancel CONTROL (the leak put back, must fail)", [PY, "run_ahead_cancel.py", "--quick"],
                        env={"RUN_AHEAD_CANCEL_BREAK": "settle"}, expect_fail=True,
                        # on MAME 2 of 25 (the z180emu core's: 4): 0.50 s led by the resumed copier's "A" (10),
                        # 0.80 s by "And a t", the copy gone on (12 56 37 8 2 54)
                        fail_marks=[r"^FAIL state history, rate 14: run ahead 2 of 25 led by other phonemes; 0\.50 s: "
                                    r"\[10, 29, 10, .*; 0\.80 s: \[12, 56, 37, 8, 2, 54\]",
                                    r"^run ahead cancel \(English\): 1 FAILED$"]))
    # ... and a text of many lines stopped part way, then a short one (issue 30; run_ahead_kept_line.py, through the
    # voice as Android drives it): the unit kept one line of the stopped text, silent, and spoke it in front of the
    # next; bl_host.c's cut_kept_line releases and cuts it.  Its control leaves the line kept
    CHECKS.append(check("run ahead: no kept line of a stopped text leads the next", [PY, "run_ahead_kept_line.py"]))
    CHECKS.append(check("run ahead kept line CONTROL (the line left kept, must fail)", [PY, "run_ahead_kept_line.py"],
                        env={"RUN_AHEAD_KEPT_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL a text of many lines, rate 75: 13 of 31 stops led by other phonemes",
                                    r"^ok   a kept line the host could not resolve: 0 of 31 stops",
                                    r"^run ahead kept line: 1 FAILED$"]))
    # the lockstep's own cancel race (lockstep_cancel.py; Astra, Reply 112 item 3, Replies 114 and 124-129): the
    # shipping default (bl_host.c cancel_settle 3: settle, then A/R held over ^X) must respeak cleanly at all 8 MAME
    # leak times retained from Astra's sweep; its controls put the race back through the host's override
    # (SSI263_BLAZIE_CANCEL_SETTLE): 0 must bring back all 8 leaks exactly (phonemes and line buffer), the settle
    # alone (1) the two copier-resumed ones it cannot clear
    CHECKS.append(check("lockstep cancel race: the default clean at every retained leak", [PY, "lockstep_cancel.py"]))
    LC_SUM = r"^lockstep cancel race \(English, cancel_settle %d, SSI263_BLAZIE_CANCEL_SETTLE=%d; .*\): %d of 10 FAILED$"
    CHECKS.append(check("lockstep cancel race CONTROL (cancel_settle 0, the race put back, must fail)",
                        [PY, "lockstep_cancel.py"], env={"SSI263_BLAZIE_CANCEL_SETTLE": "0"}, expect_fail=True,
                        fail_marks=[r"^FAIL 1\.0380 s, cancel_settle 0 .*led by \[10\]; .* the retained leak, exactly$",
                                    r"^FAIL 1\.0410 s, cancel_settle 0 .*begins \[7, 28, 10, 48\] .* the retained leak, "
                                    r"exactly$",
                                    r"^FAIL 1\.0480 s, cancel_settle 0 .*led by \[12, 56, 37, 8, 2\]; .* the retained "
                                    r"leak, exactly$", LC_SUM % (0, 0, 8)]))
    # (with the kept-line release off: since 0.9.5 the lockstep cancel releases a kept line too, which clears these two
    # leaks as well -- the control is about what the settle alone leaves)
    CHECKS.append(check("lockstep cancel race CONTROL (the settle alone, must fail)", [PY, "lockstep_cancel.py"],
                        env={"SSI263_BLAZIE_CANCEL_SETTLE": "1", "BL_KEPT_LINE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL 1\.0380 s, cancel_settle 1 .*led by \[10\]; .* the retained leak, exactly$",
                                    r"^FAIL 1\.0385 s, cancel_settle 1 .*led by \[56\]; .* the retained leak, exactly$",
                                    r"^ok +1\.0480 s, cancel_settle 1 ", LC_SUM % (1, 1, 2)]))
    # faults are never silent (run_ahead_fault.py; Astra, Reply 112 item 2): a run-ahead capture failing mid-utterance
    # with a say or a setting waiting, or at its start with a second say at once (her error_priority_probe.c: busy 1
    # with input held), a board event, a transmitted byte and a logged write lost -- each seen first
    # (bh_busy -1, raising), no input delivered or taken over it, cancel() the recovery.  Its controls put the error
    # behind held input (sticky) and the losses back to silent (drop)
    CHECKS.append(check("run ahead faults: seen first, sticky until cancel, never silent", [PY, "run_ahead_fault.py"]))
    FAULT_SUM = r"^run ahead faults: %d FAILED$"
    for what, brk, marks in (
            ("the error behind held input, delivered over", "sticky",
             [r"^FAIL run-ahead script, a say waiting: .*the held say was DELIVERED over the error",
              r"^FAIL run-ahead script, a send waiting: .*the held send was DELIVERED over the error",
              r"^FAIL run-ahead script failed at its start, a second say: RA_ERROR with the second say: C bh_say 1, "
              r"bh_busy 1 with 1 input held", FAULT_SUM % 3]),
            ("losses silent", "drop",
             [r"^FAIL board event lost \(lockstep\): a lost board event passed SILENTLY",
              r"^FAIL transmit record: a transmitted byte lost SILENTLY", r"^FAIL write log: a logged write lost SILENTLY",
              FAULT_SUM % 3])):
        CHECKS.append(check("run ahead faults CONTROL (%s, must fail)" % what, [PY, "run_ahead_fault.py"],
                            env={"RUN_AHEAD_FAULT_BREAK": brk}, expect_fail=True, fail_marks=marks))
    # ... and through the real driver (run_ahead_driver.py): Tab held in Windows' Run dialog, NVDA's cancel and speak
    # every 30 and 50 ms; its control never cancels the unit
    if os.path.isdir(os.path.join(os.path.dirname(HERE), "dist", "blazie-build")):
        CHECKS.append(check("run ahead through the driver: Tab in the Run dialog", [PY, "run_ahead_driver.py"]))
        CHECKS.append(check("run ahead through the driver CONTROL (the unit never cancelled, must fail)",
                            [PY, "run_ahead_driver.py"], env={"RUN_AHEAD_DRIVER_BREAK": "nocancel"}, expect_fail=True,
                            fail_marks=[r"^FAIL Tab every 30 ms: .* [1-9]\d* led by anything but their own label",
                                        r"^run ahead through the driver, Run dialog \(run ahead\): 2 FAILED$"]))
# MAME's Z180 core (src/csrc/cpu/z180_mame.cpp; the shipped core since 0.7, bl_live.exe and bl.dll are built on it):
# the same spoken values as the goldens -- its timing legitimately differs (src/csrc/cpu/README.md) -- and two units
# in one process
MAME_LIVE = os.path.join(LIB, "bl_live_mame.exe")
if os.path.isfile(MAME_LIVE):
    for lang in ("en", "es"):
        CHECKS.append(check("MAME Z180 core: spoken values, pipe host (%s)" % lang, [PY, "bns_equiv.py", MAME_LIVE,
                            "--values-only", "--against=" + os.path.join(HERE, "golden", "blazie_%s_pipe.txt" % lang)]
                            + (["--es"] if lang == "es" else [])))
    CHECKS.append(check("MAME Z180 core: spoken values CONTROL (one value flipped, must fail)",
                        [PY, "bns_equiv.py", MAME_LIVE, "--values-only",
                         "--against=" + os.path.join(HERE, "golden", "blazie_en.txt")],
                        env={"BNS_EQUIV_FLIP": "1"}, expect_fail=True,
                        fail_marks=[r"^write values DIFFER from blazie_en\.txt at write \d+ of"]))
    CHECKS.append(check("MAME Z180 core: two units in one process", [os.path.join(LIB, "test_bl_board_mame.exe"),
                        os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state"),
                        os.path.join(ENG, "BL2SPA.BNS"), os.path.join(ENG, "bl2spa_fresh.state")]))
    # The step driver's quick paths (src/csrc/cpu/z180_mame.cpp: the timers clocked an FRC tick at a time, MAME's
    # interrupt check skipped when nothing could be taken or latched -- nine of the Braille Lite's steps in ten are
    # SLEEP slots, and each paid for both in full) against MAME's own routines, on the firmware: two units, one each
    # way, the same drive, compared after every single step (src/csrc/blazie/test_bl_steps.c) -- the voice's own way
    # into speech-box mode and its lines (English and Spanish), and the firmware's own double-speed switch.  Each
    # control makes one quick path wrong.  The random programs and states are test_z180_whitebox's (fast_*).
    STEPS_TEST = os.path.join(LIB, "test_bl_steps.exe")
    STEPS_OK = (r"^\d+ steps \(\d+ asleep, .*: the quick paths as MAME's routines at every step$")
    for name, fw, state in (("English", "BL2ENG.BNS", "bl2_2003_warm.state"), ("Spanish", "BL2SPA.BNS", "bl2spa_fresh.state")):
        CHECKS.append(check("MAME Z180 core: the quick paths as MAME's routines, step by step (%s, speaking)" % name,
                            [STEPS_TEST, os.path.join(ENG, fw), os.path.join(ENG, state), "speech"],
                            ok=lambda out: bool(re.search(STEPS_OK, out, re.M))))
    STEPS_ENG = [STEPS_TEST, os.path.join(ENG, "BL2ENG.BNS"), os.path.join(ENG, "bl2_2003_warm.state")]
    CHECKS.append(check("MAME Z180 core: the quick paths as MAME's routines, step by step (double speed)",
                        STEPS_ENG + ["double"], ok=lambda out: bool(re.search(
                            r"^\d+ steps and \d+ calls of many \(.*CCR 80, the board at double speed 1, .* 0 SLEEP slots "
                            r"taken in one piece: the quick paths as MAME's routines at every one$", out, re.M))))
    for arg, what in (("2", "the timers' tick a T-state late"), ("3", "the interrupt lines not looked at")):
        CHECKS.append(check("Z180 quick paths CONTROL (%s, must fail)" % what, STEPS_ENG + ["speech", arg],
                            expect_fail=True, fail_marks=[r"^steps DIFFER at step \d+ ", r"^FAILED$"]))
    # z180_run's SLEEP slots in one piece (CONTRACT.md 2; the board's consent is bl_board.c's idle) against every
    # slot stepped, on the firmware: the same drive run as the hosts run a unit -- the boot by bl_boot, then calls of
    # 3,072 T-states, of 32 (run ahead's), of 1 to 4 and 31 to 33, and of random sizes -- compared after every call
    # (the probe, the events, the CPU's steps, and the board's hash of every edge with its time and step);
    # it has to take a third of the cycles as slots in one piece, and none on the reference unit.  Each control makes
    # one thing wrong; "every slot stepped" differs in nothing and has to fail for taking none in one piece; at double
    # speed the board gives no consent, and the control ignores that.  The random programs and the bounds swept
    # across their edges are test_z180_whitebox's (bulk_*).
    SLICED_OK = (r"^\d+ calls \(\d+ asleep, .* SLEEP slots taken in one piece \(0 on the reference unit\): as with "
                 r"every slot stepped, after every call$")
    for name, fw, state in (("English", "BL2ENG.BNS", "bl2_2003_warm.state"), ("Spanish", "BL2SPA.BNS", "bl2spa_fresh.state")):
        CHECKS.append(check("MAME Z180 core: SLEEP slots in one piece as every slot stepped, call by call (%s, speaking)"
                            % name, [STEPS_TEST, os.path.join(ENG, fw), os.path.join(ENG, state), "sliced"],
                            ok=lambda out: bool(re.search(SLICED_OK, out, re.M))))
    # the other units this board is (it consents for each: the Braille 'n Speak 2000, and the 640 with its OKI
    # clock, which keeps time on demand), where their images are
    for name, fw, state in (("Braille 'n Speak 2000", os.path.join(BNS_DIR, "BS03ENG.BNS"),
                             os.path.join(BNS_DIR, "bs03eng_fresh.state")),
                            ("Braille 'n Speak 640", os.path.join(BNS640_DIR, "june2003", "BSPENG.BNS"),
                             os.path.join(BNS640_DIR, "june2003", "bspeng_fresh.state"))):
        if os.path.isfile(fw) and os.path.isfile(state):
            CHECKS.append(check("MAME Z180 core: SLEEP slots in one piece as every slot stepped, call by call (%s)"
                                % name, [STEPS_TEST, fw, state, "sliced"],
                                ok=lambda out: bool(re.search(SLICED_OK, out, re.M))))
    for arg, what in (("4", "one slot too many for the budget"), ("5", "the ASCI caught up to the last slot's end"),
                      ("6", "the timers' bound ignored"), ("7", "the board's consent ignored")):
        CHECKS.append(check("Z180 SLEEP slots CONTROL (%s, must fail)" % what, STEPS_ENG + ["sliced", arg],
                            expect_fail=True, fail_marks=[r"^runs DIFFER at run \d+ ", r"^FAILED$"]))
    CHECKS.append(check("Z180 SLEEP slots CONTROL (every slot stepped, must fail)", STEPS_ENG + ["sliced", "8"],
                        expect_fail=True, fail_marks=[r"^the SLEEP slots were not taken in one piece", r"^FAILED$"]))
    CHECKS.append(check("Z180 SLEEP slots CONTROL (the board's consent ignored at double speed, must fail)",
                        STEPS_ENG + ["double", "7"], expect_fail=True,
                        fail_marks=[r"^runs DIFFER at run \d+ ", r"^FAILED$"]))
    # the board's side (src/csrc/blazie/idle_control.py): bl_board.c's idle with one clause made wrong in a scratch
    # copy -- what "the consent ignored" above cannot see
    for clause, what, mark in (("ar", "the A/R stand-in one boundary too many", r"^runs DIFFER at run \d+ "),
                               ("key", "a scheduled key one boundary too many", r"^runs DIFFER at run \d+ "),
                               ("double", "consent at double speed", r"^SLEEP slots were taken in one piece on a unit")):
        CHECKS.append(check("Z180 SLEEP slots CONTROL (the board's idle: %s, must fail)" % what,
                            [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie",
                                              "idle_control.py")] + STEPS_ENG[1:] + [clause],
                            ok=lambda out, mark=mark: bool(re.search(mark, out, re.M))
                            and bool(re.search(r"^idle control \(\w+\): failed as it must", out, re.M))))
    # CONTRACT.md's clauses (src/csrc/cpu/test_z180_contract.c; its must-fail controls: cpu/contract_controls.py)
    CHECKS.append(check("MAME Z180 core: CPU contract tests", [os.path.join(LIB, "test_z180_contract.exe")]))
    CHECKS.append(check("MAME Z180 core: white-box tests", [os.path.join(LIB, "test_z180_whitebox.exe")]))
# ---- the Android engine (src/platforms/android), one block --------------------------------------------------------
# Its native part, built for the desktop: the Braille Lite as bl.dll speaks (lockstep, and with the experimental run
# ahead on), the Aicom Accent-PC (the built-in default voice, Tomi 2026-09-30) as the NVDA Accent driver itself speaks
# it on the desktop's C host (accent_reference.py), the GW Micro Speak-Out (imported; with the firmware) as so_voice
# driven directly speaks it, and the Aicom Accent-mini (built in) as am_voice driven directly does, byte for byte; a capital's 150/120/75 % differ from 100 % (the Accent's 100 %
# again is byte-identical); GW Micro's SPEAKOUT.HEX recognised by content, a damaged or other HEX refused (Tomi,
# 0.7.5: every voice on Android); the Braille Lite's number words on and off, English and Spain's Spanish, as bl_voice
# with bl_numbers in ssi263speech.dll speaks them (Tomi, 0.7.5 uniform).  Each control puts one bug back and must show
# it: the request's rate dropped; the request's pitch dropped; the pitch glided to (no snap_pitch); one Accent unit kept
# across utterances; the plain pitch mapping (120 % on 100 %'s step); the Speak-Out's request pitch dropped; its own
# settings dropped; run ahead dropped; the number words dropped; the import's sha256 dropped.
# The default volume keeps headroom for both voices (Tomi: under TalkBack's sounds at the desktop level), with a
# control per voice.  The APK's firmware check, on an APK-like zip made here: only Aicom's three ROMs pass, by sha256;
# a Blazie image beside them, the Speak-Out's HEX and a changed Aicom ROM must each fail.
ANDROID_TEST = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "platforms", "android", "test",
                            "test_android_native.py")
# The Android app's Braille Lite unit screen (app/src/main/cpp/ssa_unit.c), built here with the app's sources: keys
# going down and up become the chords and Type 'n Speak key events emu_unit gets (sample for sample against the unit
# keyed directly), a chord answered, its memory saved and started again, a release unit's first state; its runner's
# control swaps dots 1 and 4 and must fail on exactly the keys' check
UNIT_TEST = os.path.join(os.path.dirname(ANDROID_TEST), "test_unit_native.py")
if os.path.isfile(UNIT_TEST):
    CHECKS.append(check("Android: the Braille Lite unit screen's native part (and its control)", [PY, UNIT_TEST],
                        ok=lambda out: bool(re.search(r"^unit: all passed$", out, re.M))
                        and bool(re.search(r"^ok +control \(dots 1 and 4 swapped\)", out, re.M))))
if os.path.isfile(ANDROID_TEST):
    ANDROID_FW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware")
    ANDROID_SO = os.path.isfile(os.path.join(ANDROID_FW, "gw-micro-speakout", "SPEAKOUT.HEX"))
    ANDROID_MINI = os.path.isfile(os.path.join(ANDROID_FW, "aicom-accent-mini", "SPKEMS.DVC"))
    ANDROID_SV = os.path.isfile(os.path.join(ANDROID_FW, "speech-systems-super-voice", "SUPERTOK.BIN"))
    # the Mockingboards' files (local copies, never committed; the GitHub APK carries both): their cases run where
    # both are, the controls' counts being for the two voices
    _MBFW = os.path.join(ANDROID_FW, "sweet-micro-mockingboard")
    ANDROID_MB = all(os.path.isfile(os.path.join(_MBFW, n))
                     for n in ("mockingboard-tts-1.1.bin", "mockingboard-tts-early.bin"))
    # ... and the disk images, from MOCKINGBOARD_DISKS (paths.local; never committed): the toolkit's (1.1), disk 1 (the
    # early one) and disk 2 (refused)
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    from tools import repo_paths as _rp      # noqa: E402
    _MBD = _rp.lookup("MOCKINGBOARD_DISKS") or ""
    ANDROID_DSK = bool(_MBD) and os.path.isfile(
        os.path.join(_MBD, "Sweet Micro Systems Mockingboard Developers toolkit 1984.dsk"))
    ANDROID_DSK1 = bool(_MBD) and os.path.isfile(os.path.join(_MBD, "mockingboard1.dsk"))
    ANDROID_DSK2 = bool(_MBD) and os.path.isfile(os.path.join(_MBD, "mockingboard2.dsk"))
    # the number words' reference (bl.dll has none): ssi263speech.dll, src/csrc/build_ssi263speech.py
    ANDROID_NUM = os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "build", "win",
                                              "x64" if sys.maxsize > 2 ** 32 else "x86", "ssi263speech.dll"))
    # the release voices' language updates in the firmware folder (bl2000/, as test_android_native.py finds them)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie"))
    import gen_languages  # noqa: E402
    ANDROID_RELEASES = sum(os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie",
                                                       "bl2000", r["file"]))
                           for r in gen_languages.rows()[0] if r["voice"].startswith("blazie_"))
    # ... and the releases the unit screen alone keeps (0.8.5: Japanese, the two 640s), when their files are here
    # ... and the Sounding Board's two drivers (0.8.5), when they are here
    ANDROID_SB = all(os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware",
                                                 "gw-micro-sounding-board", f)) for f in ("SBLOAD.COM", "SB.COM"))
    ANDROID_UNITS = sum(os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", *p))
                        for p in (("bl2000", "BL2JPN.BNS"), ("bns640", "june2003", "BSPENG.BNS"),
                                  ("bns640", "issue15", "BSPENG.BNS")))
    # ... and the Mockingboard (imported, 0.8) as mb_voice driven directly, with its import by sha256 and two controls
    CHECKS.append(check("Android engine: native part as bl.dll, the NVDA Accent driver, so_voice, am_voice and mb_voice",
                        [PY, ANDROID_TEST]))
    for brk, what, marks in (
            ("1", "rate dropped",
             [r"^FAIL +desktop +fast ", r"^FAIL +desktop +a-fast ", r"^ok +desktop +spanish ",
              r"^FAILED: 5 case\(s\) differ$"]),
            ("accent-pitch", "Accents: the request's pitch dropped",
             [r"^FAIL +desktop +a-pitch-150 sounds different from a-pitch-100$",
              r"^ok +desktop +a-pitch-100-again = a-pitch-100, byte for byte",
              r"^FAILED: %d case\(s\) differ$" % (8 + 4 * ANDROID_MINI)]),
            ("accent-glide", "Accent-PC: the pitch glided to, no snap",
             [r"^FAIL +desktop +a-pitch-150 +got ", r"^ok +desktop +a-pitch-150 sounds different from a-pitch-100$",
              r"^FAILED: 5 case\(s\) differ$"]),
            ("accent-reuse", "Accent-PC: one unit kept across utterances",
             [r"^FAIL +desktop +a-pitch-100-again = a-pitch-100, byte for byte", r"^ok +desktop +a-default ",
              r"^FAILED: 15 case\(s\) differ$"]),
            ("accent-step", "Accent-PC: 120 % on the 100 % step",
             [r"^FAIL +desktop +a-pitch-120 sounds different from a-pitch-100$", r"^ok +desktop +a-pitch-150 ",
              r"^FAILED: 2 case\(s\) differ$"]),
            ("run-ahead", "Braille Lite: run ahead dropped",
             [r"^FAIL +desktop +ra-default +got ", r"^FAIL +desktop +ra-default differs from default",
              r"^ok +desktop +default ", r"^FAILED: 5 case\(s\) differ$"]),
            ("line-lift", "Braille Lite: the line-start lift dropped",
             [r"^FAIL +desktop +lift-on differs from lift-off", r"^ok +desktop +default ",
              r"^FAIL +desktop +a line not queued behind the last is lifted \(.*the pause NOT lifted either",
              r"^FAIL +desktop +a line not queued behind the last is lifted, run ahead .*the pause NOT lifted either",
              r"^FAILED: 3 case\(s\) differ$"]),
            # a word moved to (an icon's name, rendered whole before it is heard: Android tells of no stop then) is
            # lifted when the service says it was not queued behind the last (ssa_fresh); never said so, it is lifted
            # only after a cancel or half a second, as it was -- the listener's pace
            ("lift-fresh", "Braille Lite: a line not queued behind the last never said so",
             [r"^FAIL +desktop +a line not queued behind the last is lifted \(lift-fresh NOT as lift-pause, the pause "
              r"lifted\)", r"^FAIL +desktop +a line not queued behind the last is lifted, run ahead \(lift-ra-fresh NOT "
              r"as lift-ra-pause, the pause lifted\)", r"^ok +desktop +lift-on differs from lift-off",
              r"^ok +desktop +a line queued behind the last is not \(", r"^FAILED: 2 case\(s\) differ$"])) + ((
            ("import-release", "Blazie import: the release table never tried",
             [r"^FAIL +import +bl2000/BL2HUN\.BNS \(blazie_hu, voice \d+\): import -4 ",
              r"^ok +import +BL2ENG\.BNS \(en\): import 0 ",
              r"^FAILED: %d case\(s\) differ$" % (ANDROID_RELEASES + ANDROID_UNITS)]),) if ANDROID_RELEASES else ()) + ((
            # 0.8.5: a release no voice speaks dropped again, as before -- the unit screen's imports fail, the voices'
            ("import-units", "Blazie import: a release no voice speaks dropped",
             [r"^FAIL +import +bl2000/BL2JPN\.BNS \(the unit screen's only, kept\): import -4 ",
              r"^ok +import +bl2000/BL2HUN\.BNS \(blazie_hu, voice \d+\): import \d+ ",
              r"^FAILED: %d case\(s\) differ$" % ANDROID_UNITS]),) if ANDROID_UNITS and ANDROID_RELEASES else ()) + ((
            # 0.8.5: the Sounding Board's two drivers never known -- both imports fail, the changed copies stay refused
            ("import-sb", "Sounding Board import: its drivers never known",
             [r"^FAIL +import +SBLOAD\.COM \(the Sounding Board's\): import -1 ",
              r"^FAIL +import +SB\.COM \(the Sounding Board's\): import -1 ",
              r"^ok +import +SB\.COM, one byte changed \(the Sounding Board's\)",
              r"^FAILED: 2 case\(s\) differ$"]),) if ANDROID_SB else ()) + (
            # the SmarTalk (its S_TALK.EXE is in the repository, so these always run): never known; a capital's pitch
            # dropped; its number words dropped
            ("import-st", "SmarTalk import: its S_TALK.EXE never known",
             [r"^FAIL +import +S_TALK\.EXE \(the SmarTalk's\): import -1 ",
              r"^ok +import +S_TALK\.EXE, one byte changed \(the SmarTalk's\)", r"^FAILED: 1 case\(s\) differ$"]),
            ("smartalk-pitch", "SmarTalk: the request's pitch dropped",
             [r"^FAIL +desktop +st-pitch-150 +got ", r"^ok +desktop +st-pitch-100 ", r"^FAILED: 9 case\(s\) differ$"]),
            ("smartalk-numbers", "SmarTalk: number words dropped",
             [r"^FAIL +desktop +st-num +got ", r"^ok +desktop +st-default ", r"^FAILED: 5 case\(s\) differ$"]),
            # the GitHub APK's built-in S_TALK.EXE (assets/smartalk): the imported copy ignored; the built-in one ignored
            ("smartalk-import-ignored", "SmarTalk: the imported copy ignored",
             [r"^FAIL +desktop +st-default +got None", r"^FAIL +desktop +st: its built-in copy used with no import, "
              r"an imported one over it \(source 2 then 2\)", r"^FAILED: 22 case\(s\) differ$"]),
            ("smartalk-builtin-ignored", "SmarTalk: the built-in copy ignored",
             [r"^FAIL +desktop +st-builtin +got \(0, ", r"^ok +desktop +st-default ", r"^FAILED: 2 case\(s\) differ$"]),
            # the Artic SynPhonix (0.9.5; its VEST.COM is in the repository, so these always run), as the SmarTalk's:
            # never known by content (any serial); a capital's pitch dropped; its number words dropped; the imported
            # copy ignored; the built-in one (the GitHub APK's assets/synphonix) ignored
            ("import-sp", "SynPhonix import: its VEST.COM never known",
             [r"^FAIL +import +VEST\.COM \(the SynPhonix's\): import -1 ",
              r"^FAIL +import +VEST\.COM with another card's serial \(the SynPhonix's\): import -1 ",
              r"^ok +import +VEST\.COM, its banner another version's", r"^FAILED: 2 case\(s\) differ$"]),
            ("synphonix-pitch", "SynPhonix: the request's pitch dropped",
             [r"^FAIL +desktop +sp-pitch-150 +got ", r"^ok +desktop +sp-pitch-100 ", r"^FAILED: 9 case\(s\) differ$"]),
            ("synphonix-numbers", "SynPhonix: number words dropped",
             [r"^FAIL +desktop +sp-num +got ", r"^ok +desktop +sp-default ", r"^FAILED: 5 case\(s\) differ$"]),
            ("synphonix-import-ignored", "SynPhonix: the imported copy ignored",
             [r"^FAIL +desktop +sp-default +got None", r"^FAIL +desktop +sp: its built-in copy used with no import, "
              r"an imported one over it \(source 2 then 2\)", r"^FAILED: 22 case\(s\) differ$"]),
            ("synphonix-builtin-ignored", "SynPhonix: the built-in copy ignored",
             [r"^FAIL +desktop +sp-builtin +got \(0, ", r"^ok +desktop +sp-default ", r"^FAILED: 2 case\(s\) differ$"]),
            # index marks (ssa_start_marked, ssa_reached: the service's words): a mark's frame counted from its block's
            # start; marks sent to a voice that would estimate them (rendered ahead of the listener)
            ("marks-frames", "index marks: a mark's frame counted from its block",
             [r"^FAIL +desktop +marks-sa: ", r"^ok +desktop +marks-sa-estimate: ",
              r"^FAILED: %d case\(s\) differ$" % (1 + ANDROID_MINI)]),
            ("marks-estimate", "index marks: sent to a voice that would estimate them",
             [r"^FAIL +desktop +marks-sa-estimate: .* 17 marks reached", r"^ok +desktop +marks-sa: ",
              r"^FAILED: %d case\(s\) differ$" % (1 + ANDROID_MINI)]),
            ) + ((
            ("numbers", "Braille Lite: number words dropped",
             [r"^FAIL +desktop +num-en +got ", r"^FAIL +desktop +num-es +got ", r"^ok +desktop +num-en-off ",
              r"^FAIL +desktop +num-en differs from num-en-off", r"^FAILED: 4 case\(s\) differ$"]),) if ANDROID_NUM
            else ()) + ((
            ("speakout-pitch", "Speak-Out: the request's pitch dropped",
             [r"^FAIL +desktop +s-pitch-150 +got ", r"^ok +desktop +s-pitch-100 ", r"^FAILED: 7 case\(s\) differ$"]),
            ("speakout-settings", "Speak-Out: tone, join and short pauses dropped",
             [r"^FAIL +desktop +s-settings +got ", r"^ok +desktop +s-sliders ", r"^FAILED: 9 case\(s\) differ$"]),
            ("import-lang", "Blazie import: the firmware's raw language, not the app's voice",
             [r"^FAIL +import +Lite2000_de\.BNS \(de\): import 2 ", r"^FAIL +import +Lite2000_it\.BNS \(it\): import 3 ",
              r"^FAIL +import +BS2SLL\.BNS \(sk\): import 4 ", r"^ok +import +BL2ENG\.BNS \(en\): import 0 ",
              r"^FAILED: 3 case\(s\) differ$"]),
            ("import-hash", "Speak-Out and Mockingboard import: the sha256 dropped",
             [r"^FAIL +import +another HEX ", r"^ok +import +a HEX with one digit changed"] +
             ([r"^FAIL +import +mockingboard-tts-1\.1\.bin with one byte changed: Mockingboard",
               r"^FAIL +import +mockingboard-tts-early\.bin with one byte changed: Mockingboard, early",
               r"^ok +import +mockingboard-tts-1\.1\.bin cut short", r"^FAILED: 3 case\(s\) differ$"] if ANDROID_MB
              else [r"^FAILED: 1 case\(s\) differ$"])),)
            if ANDROID_SO else ()) + ((
            ("mockingboard-pitch", "Mockingboards: the request's pitch dropped",
             [r"^FAIL +desktop +mb-pitch-150 +got ", r"^FAIL +desktop +mbe-pitch-150 +got ", r"^ok +desktop +mb-pitch-100 ",
              r"^FAILED: 18 case\(s\) differ$"]),
            ("mockingboard-numbers", "Mockingboards: number words dropped",
             [r"^FAIL +desktop +mb-num +got ", r"^FAIL +desktop +mbe-num +got ", r"^ok +desktop +mb-pitch-120 ",
              r"^FAILED: 10 case\(s\) differ$"]),
            ("mockingboard-import-ignored", "Mockingboards: the imported copy ignored",
             [r"^FAIL +desktop +mb-default +got None", r"^FAIL +desktop +mbe: its built-in copy used with no import, "
              r"an imported one over it \(source 2 then 2\)", r"^FAILED: 44 case\(s\) differ$"]),
            ("mockingboard-builtin-ignored", "Mockingboards: the built-in copies ignored",
             [r"^FAIL +desktop +mb-builtin +got \(0, ", r"^FAIL +desktop +mbe-builtin +got \(0, ",
              r"^ok +desktop +mb-default ", r"^FAILED: 4 case\(s\) differ$"]),
            ("mockingboard-variant", "Mockingboards: either file taken for either voice",
             [r"^FAIL +desktop +mb: the other Mockingboard's file refused", r"^ok +desktop +mbe-builtin ",
              r"^FAILED: 2 case\(s\) differ$"])) if ANDROID_MB else ()) + ((
            ("import-dsk", "Mockingboard import: the disk image never tried",
             [r"^FAIL +import +the toolkit's \.dsk: ", r"^FAIL +import +a zip's toolkit \.dsk: "] +
             ([r"^FAIL +import +Mockingboard disk 1's \.dsk: "] if ANDROID_DSK1 else []) +
             ([r"^ok +import +mockingboard-tts-1\.1\.bin: "] if ANDROID_MB else []) +
             [r"^FAILED: %d case\(s\) differ$" % (4 + 3 * ANDROID_DSK1 + ANDROID_DSK2)]),) if ANDROID_DSK else ()) + ((
            # Speech Systems' Super Voice (0.9.5; its program a local copy): never known, from itself or its disk; a
            # capital's pitch dropped
            ("import-sv", "Super Voice import: its program and disk never known",
             [r"^FAIL +import +SUPERTOK\.BIN \(the Super Voice's\): import -1 ",
              r"^FAIL +import +SUPERV\.DSK \(a disk holding it\) \(the Super Voice's\): import -1 ",
              r"^ok +import +SUPERTOK\.BIN with a byte changed", r"^FAILED: 2 case\(s\) differ$"]),
            ("supervoice-pitch", "Super Voice: the request's pitch dropped",
             [r"^FAIL +desktop +sv-pitch-150 +got ", r"^ok +desktop +sv-pitch-100 ", r"^FAILED: 8 case\(s\) differ$"]))
            if ANDROID_SV else ()):
        # each control runs the blocks its bug touches (SSI263_ANDROID_TEST_ONLY), not all seven voices: the gate's time
        only = {"1": "bl,accent", "accent-pitch": "accent,mini", "run-ahead": "bl,ra", "line-lift": "bl,lift",
                "lift-fresh": "bl,lift", "numbers": "num",
                "speakout-pitch": "so", "speakout-settings": "so", "import-hash": "import", "import-dsk": "import",
                "import-lang": "import", "import-release": "import", "import-units": "import", "import-sb": "import",
                "import-st": "import", "smartalk-pitch": "st", "smartalk-numbers": "st",
                "smartalk-import-ignored": "st", "smartalk-builtin-ignored": "st",
                "import-sp": "import", "synphonix-pitch": "sp", "synphonix-numbers": "sp",
                "synphonix-import-ignored": "sp", "synphonix-builtin-ignored": "sp",
                "import-sv": "import", "supervoice-pitch": "sv",
                "marks-frames": "marks", "marks-estimate": "marks"}.get(
                    brk, "mb" if brk.startswith("mockingboard-") else "accent")
        CHECKS.append(check("Android engine CONTROL (%s, must fail)" % what, [PY, ANDROID_TEST],
                            env={"SSI263_ANDROID_TEST_BREAK": brk, "SSI263_ANDROID_TEST_ONLY": only}, expect_fail=True,
                            fail_marks=marks))
    VOLUME_TEST = os.path.join(os.path.dirname(ANDROID_TEST), "test_volume_headroom.py")
    CHECKS.append(check("Android engine: default volume, headroom kept (every voice)", [PY, VOLUME_TEST]))
    CHECKS.append(check("Android engine: volume CONTROL (250 percent clips, must fail)", [PY, VOLUME_TEST],
                        env={"SSI263_VOLUME_TEST_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^braille lite volume 250: .* clipped samples -- FAILED",
                                    r"^accent pc volume 250: .* clipped samples -- FAILED", r"^volume headroom: FAILED$"]))
    CHECKS.append(check("Android engine: volume CONTROL (the Accent-PC at 250 percent, must fail)", [PY, VOLUME_TEST],
                        env={"SSI263_VOLUME_TEST_BREAK": "accent"}, expect_fail=True,
                        fail_marks=[r"^braille lite volume \d+: .* -- ok$",
                                    r"^accent pc volume 250: .* clipped samples -- FAILED", r"^volume headroom: FAILED$"]))
    APK_CHECK = os.path.join(os.path.dirname(ANDROID_TEST), "check_apk_no_firmware.py")
    # the Accent-mini's driver (Aicom's) is let through by its sha256 beside the ROMs once the voice is built in
    APK_AICOM = r"4 \(SPKEMS\.DVC, u2\.BIN, u3\.BIN, u4\.BIN\)" if ANDROID_MINI else r"3 \(u2\.BIN, u3\.BIN, u4\.BIN\)"
    CHECKS.append(check("Android APK check: only Aicom's ROMs and driver pass", [PY, APK_CHECK, "--synthetic"],
                        ok=lambda out: bool(re.search(r"^synthetic\.apk: \d+ entries, no firmware; Aicom ROMs allowed: "
                                                      + APK_AICOM + "$", out, re.M))))
    CHECKS.append(check("Android APK check CONTROL (an Aicom ROM changed, must fail)",
                        [PY, APK_CHECK, "--control-aicom-flipped", "--synthetic"], expect_fail=True,
                        fail_marks=[r"assets/aicom/u2\.BIN: in assets/aicom/ but not one of the Aicom ROMs",
                                    r"Aicom ROMs allowed: %d \(%su3\.BIN, u4\.BIN\)$" % (
                                        3 if ANDROID_MINI else 2, r"SPKEMS\.DVC, " if ANDROID_MINI else "")]))
    # the licences (all-MAME 0.7): MIT (ours, Casso's), MAME's BSD-3-Clause notices, Aicom's; no z180emu or Unicorn
    # engine and no GPL notice (tools/check_no_gpl.py: real evidence only -- comments and MAME's compatibility names
    # are not, Astra's Reply 127)
    CHECKS.append(check("Android APK check: MIT and MAME's BSD notices, no GPL", [PY, APK_CHECK, "--synthetic"],
                        ok=lambda out: bool(re.search(r"^synthetic\.apk: licences MIT \(ours, Casso's\), MAME's "
                                                      r"BSD-3-Clause \(Z180, 8085, V40, 8086\), Aicom's"
                                                      r"(, Fake6502's and EchoTalk's)?; no GPL or Unicorn$",
                                                      out, re.M))))
    CHECKS.append(check("Android APK check CONTROL (z180emu's GPL among the licences, must fail)",
                        [PY, APK_CHECK, "--control-gpl", "--synthetic"], expect_fail=True,
                        fail_marks=[r"^synthetic\.apk: \d+ entries, no firmware; Aicom ROMs allowed: [34] ",
                                    r"^synthetic\.apk: licences WRONG: .*z180emu-GPL-2\.0\.txt: GPL notice"]))
    NO_GPL = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_no_gpl.py")
    CHECKS.append(check("no-GPL audit: comments and MAME compatibility names are not evidence",
                        [PY, NO_GPL, "--clean-sample"]))
    CHECKS.append(check("no-GPL audit CONTROL (genuine legacy payloads, must fail)", [PY, NO_GPL, "--control"],
                        expect_fail=True,
                        fail_marks=[r"^FAIL control\.apk: .*libssi263speech\.so: z180emu engine",
                                    r"^FAIL control\.apk: .*libssi263speech\.so: Unicorn engine",
                                    r"^FAIL control\.apk: .*unicorn\.dll: a legacy payload by name",
                                    r"^FAIL control\.apk: .*ucmini\.py: Unicorn import",
                                    r"^FAIL control\.apk: .*i8085\.py: a legacy payload by name",
                                    r"^no-GPL audit: 1 of 1 FAILED$"]))
    ROOT_FW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware")
    _TOOLKIT = os.path.join(_MBD, "Sweet Micro Systems Mockingboard Developers toolkit 1984.dsk")
    for fw, what, mark in ((os.path.join(ROOT_FW, "blazie", "BL2ENG.BNS"), "a Blazie image beside Aicom's ROMs",
                            r"unit\.dat: a Braille Lite ROM image; Aicom ROMs allowed: [34] "),
                           (os.path.join(ROOT_FW, "gw-micro-speakout", "SPEAKOUT.HEX"), "the Speak-Out's firmware",
                            r"unit\.dat: the Speak-Out's SPEAKOUT\.HEX; .*unit\.dat: an Intel HEX image"),
                           (os.path.join(ROOT_FW, "sweet-micro-mockingboard", "mockingboard-tts-1.1.bin"),
                            "a Mockingboard file outside assets/sweet-micro",
                            r"unit\.dat: the Mockingboard's mockingboard-tts-1\.1\.bin outside assets/sweet-micro/"),
                           (_TOOLKIT if ANDROID_DSK else "", "an Apple II disk image, the toolkit's",
                            r"unit\.dat: a 140 KB Apple II disk image \(DOS or ProDOS order\), by its content")):
        if fw and os.path.isfile(fw):
            CHECKS.append(check("Android APK check CONTROL (%s, must fail)" % what,
                                [PY, APK_CHECK, "--control", fw, "--synthetic"], expect_fail=True,
                                fail_marks=[r"^synthetic\.apk: \d+ entries, FIRMWARE: ", mark]))
    # a unit's state, refused by its size: every size a state has since the units' whole RAM is kept (786432 bytes at
    # first; 1310720, 2359296 and 2883584 once files reach past the RAM's first 256 KB or the flash's first 512 KB),
    # alone and with a clock's 64 bytes after it (the controller's, the 640's chip's).  The Apple audit scans with
    # the same code.  Control: the first size and the controller's tail alone, as before
    CHECKS.append(check("Android APK check: a unit's state refused at every size it has", [PY, APK_CHECK, "--states"]))
    CHECKS.append(check("Android APK check CONTROL (a state known by its first size alone, must fail)",
                        [PY, APK_CHECK, "--states"], env={"SSI263_APK_STATE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^ok +a state of 786432 bytes: refused$",
                                    r"^FAIL a state of 786432 bytes and the 640's clock chip: passed as no firmware$",
                                    r"^FAIL a state of 1310720 bytes: passed as no firmware$",
                                    r"^FAIL a state of 2883584 bytes and the clock controller: passed as no firmware$",
                                    r"^states: 10 FAILED$"]))
    # the Mockingboards' files (Sweet Micro's: the GitHub APK carries both, Tomi 2026-10-10) pass by sha256 in
    # assets/sweet-micro with Sweet Micro's notice; one byte changed, or the notice gone, must fail
    if ANDROID_MB:
        CHECKS.append(check("Android APK check: the two Mockingboard files pass, with Sweet Micro's notice",
                            [PY, APK_CHECK, "--synthetic"],
                            ok=lambda out: bool(re.search(r"^synthetic\.apk: Sweet Micro's files allowed: 2 "
                                                          r"\(mockingboard-tts-1\.1\.bin, mockingboard-tts-early\.bin\), "
                                                          r"with its notice$", out, re.M))))
        CHECKS.append(check("Android APK check CONTROL (a Mockingboard file changed, must fail)",
                            [PY, APK_CHECK, "--control-mockingboard-flipped", "--synthetic"], expect_fail=True,
                            fail_marks=[r"assets/sweet-micro/mockingboard-tts-1\.1\.bin: in assets/sweet-micro/ but "
                                        r"not one of the Mockingboards' files",
                                        r"^synthetic\.apk: Sweet Micro's files allowed: 1 \(mockingboard-tts-early\.bin\)"]))
        CHECKS.append(check("Android APK check CONTROL (the Mockingboard files without Sweet Micro's notice, must fail)",
                            [PY, APK_CHECK, "--control-no-sweet-notice", "--synthetic"], expect_fail=True,
                            fail_marks=[r"^synthetic\.apk: \d+ entries, no firmware; ",
                                        r"Sweet Micro's files allowed: 2 .*WITHOUT its notice$",
                                        r"^synthetic\.apk: licences WRONG: .*Sweet-Micro-Mockingboard-notice\.txt"]))
    # the SmarTalk's S_TALK.EXE (the GitHub APK carries it, Tomi 2026-10-24) passes by sha256 in assets/smartalk with
    # its notice; one byte changed, the notice gone, or the file anywhere else must fail
    CHECKS.append(check("Android APK check: the SmarTalk's S_TALK.EXE passes, with its notice",
                        [PY, APK_CHECK, "--synthetic"],
                        ok=lambda out: bool(re.search(r"^synthetic\.apk: the SmarTalk's file allowed: 1 "
                                                      r"\(S_TALK\.EXE\), with its notice$", out, re.M))))
    CHECKS.append(check("Android APK check CONTROL (the SmarTalk's file changed, must fail)",
                        [PY, APK_CHECK, "--control-smartalk-flipped", "--synthetic"], expect_fail=True,
                        fail_marks=[r"assets/smartalk/S_TALK\.EXE: in assets/smartalk/ but not the SmarTalk's S_TALK\.EXE",
                                    r"^synthetic\.apk: the SmarTalk's file allowed: 0$"]))
    CHECKS.append(check("Android APK check CONTROL (the SmarTalk's file without its notice, must fail)",
                        [PY, APK_CHECK, "--control-no-smartalk-notice", "--synthetic"], expect_fail=True,
                        fail_marks=[r"^synthetic\.apk: \d+ entries, no firmware; ",
                                    r"the SmarTalk's file allowed: 1 .*WITHOUT its notice$",
                                    r"^synthetic\.apk: licences WRONG: .*SmarTalk-software-notice\.txt"]))
    CHECKS.append(check("Android APK check CONTROL (the SmarTalk's file outside assets/smartalk, must fail)",
                        [PY, APK_CHECK, "--control", os.path.join(ROOT_FW, "automated-functions-smartalk", "S_TALK.EXE"),
                         "--synthetic"], expect_fail=True,
                        fail_marks=[r"^synthetic\.apk: \d+ entries, FIRMWARE: ",
                                    r"unit\.dat: the SmarTalk's S_TALK\.EXE outside assets/smartalk/"]))
    # the SynPhonix's VEST.COM, the repository's copy (its serial 99999999; the GitHub APK carries it, Tomi 2026-11-23),
    # passes by sha256 in assets/synphonix with its notice; one byte changed, the notice gone, the file anywhere else,
    # or a copy with another card's serial (known by its banner) must fail
    CHECKS.append(check("Android APK check: the SynPhonix's VEST.COM passes, with its notice",
                        [PY, APK_CHECK, "--synthetic"],
                        ok=lambda out: bool(re.search(r"^synthetic\.apk: the SynPhonix's file allowed: 1 "
                                                      r"\(VEST\.COM\), with its notice$", out, re.M))))
    CHECKS.append(check("Android APK check CONTROL (the SynPhonix's file changed, must fail)",
                        [PY, APK_CHECK, "--control-synphonix-flipped", "--synthetic"], expect_fail=True,
                        fail_marks=[r"assets/synphonix/VEST\.COM: in assets/synphonix/ but not the repository's VEST\.COM",
                                    r"^synthetic\.apk: the SynPhonix's file allowed: 0$"]))
    CHECKS.append(check("Android APK check CONTROL (the SynPhonix's file without its notice, must fail)",
                        [PY, APK_CHECK, "--control-no-synphonix-notice", "--synthetic"], expect_fail=True,
                        fail_marks=[r"^synthetic\.apk: \d+ entries, no firmware; ",
                                    r"the SynPhonix's file allowed: 1 .*WITHOUT its notice$",
                                    r"^synthetic\.apk: licences WRONG: .*Artic-VEST-notice\.txt"]))
    CHECKS.append(check("Android APK check CONTROL (the SynPhonix's file outside assets/synphonix, must fail)",
                        [PY, APK_CHECK, "--control", os.path.join(ROOT_FW, "artic-synphonix", "VEST.COM"),
                         "--synthetic"], expect_fail=True,
                        fail_marks=[r"^synthetic\.apk: \d+ entries, FIRMWARE: ",
                                    r"unit\.dat: the SynPhonix's VEST\.COM outside assets/synphonix/"]))
    CHECKS.append(check("Android APK check CONTROL (a VEST.COM with another card's serial, must fail)",
                        [PY, APK_CHECK, "--control-synphonix-serial", "--synthetic"], expect_fail=True,
                        fail_marks=[r"^synthetic\.apk: \d+ entries, FIRMWARE: ",
                                    r"unit\.dat: a copy of Artic's VEST\.COM that is not the repository's"]))
    # the Super Voice's program, imported only (0.9.5): refused by its content under a bland name
    if os.path.isfile(os.path.join(ROOT_FW, "speech-systems-super-voice", "SUPERTOK.BIN")):
        CHECKS.append(check("Android APK check CONTROL (the Super Voice's SUPERTOK.BIN, must fail)",
                            [PY, APK_CHECK, "--control", os.path.join(ROOT_FW, "speech-systems-super-voice",
                                                                      "SUPERTOK.BIN"), "--synthetic"],
                            expect_fail=True, fail_marks=[r"^synthetic\.apk: \d+ entries, FIRMWARE: ",
                                                          r"unit\.dat: the Super Voice's SUPERTOK\.BIN"]))
# ... its firmware import (src/csrc/blazie/bl_firmware.c, bl_state.c): files found and refused by content, only the
# releases on the list taken, and the states made from the firmware alone = the listed ones (MAME-made, 0.7), byte
# for byte, the z180emu-made shipped states refused; one control holds the wrong chord at the English warm reset and
# its state must not be the list's, the other drops the list and must take the unknown releases
IMPORT_TEST = os.path.join(os.path.dirname(ANDROID_TEST), "test_import_native.py")
if os.path.isfile(IMPORT_TEST):
    CHECKS.append(check("Android import: known firmware only, states made on the device", [PY, IMPORT_TEST]))
    CHECKS.append(check("Android import CONTROL (wrong warm-reset chord, must fail)", [PY, IMPORT_TEST],
                        env={"SSI263_IMPORT_TEST_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL generated English state = the list's", r"^import: 1 FAILED$"]))
    CHECKS.append(check("Android import CONTROL (the list dropped, must fail)", [PY, IMPORT_TEST],
                        env={"SSI263_IMPORT_TEST_BREAK": "hash"}, expect_fail=True,
                        fail_marks=[r"^FAIL a release not on the list", r"^import: 2 FAILED$"]))
    # ... the speech comparison's leading bound dropped (same_speech): a delay past it must not pass (a removed head
    # is still caught by the dropped-lead check, so only the delay is the control's)
    CHECKS.append(check("Android import CONTROL (the speech comparison's leading bound dropped, must fail)",
                        [PY, IMPORT_TEST], env={"SSI263_IMPORT_TEST_BREAK": "lead"}, expect_fail=True,
                        fail_marks=[r"^FAIL comparison control: leading delay past the bound"]))
    # ... and its dropped-lead check off: the first sound cut by 150 or 220 samples must not pass (Astra, Reply 271)
    CHECKS.append(check("Android import CONTROL (the dropped-lead check off, must fail)",
                        [PY, IMPORT_TEST], env={"SSI263_IMPORT_TEST_BREAK": "prefix"}, expect_fail=True,
                        fail_marks=[r"^FAIL comparison control: audio from its first sound, its first 150 audible",
                                    r"^FAIL comparison control: audio from its first sound, its first 220 audible"]))
# MAME's 8085 core (the Accent-PC's, src/csrc/cpu/i8085_mame.cpp; not yet in a board): CONTRACT.md's clauses
# (src/csrc/cpu/test_i8085_contract.c; its must-fail controls: cpu/i8085_controls.py)
if os.path.isfile(os.path.join(LIB, "test_i8085_contract.exe")):
    CHECKS.append(check("MAME 8085 core: CPU contract tests", [os.path.join(LIB, "test_i8085_contract.exe")]))
# MAME's 6809 core (src/csrc/cpu/m6809_mame.cpp, its instructions generated from MAME's m6809.lst; no board yet):
# CONTRACT.md 14's clauses (src/csrc/cpu/test_m6809_contract.c, hand-assembled bytes, no firmware), and its must-fail
# controls (cpu/m6809_controls.py: each rule undone in a scratch copy must fail exactly its tests; some fifty small builds
# of its own, a few seconds)
if os.path.isfile(os.path.join(LIB, "test_m6809_contract.exe")):
    CHECKS.append(check("MAME 6809 core: CPU contract tests", [os.path.join(LIB, "test_m6809_contract.exe")]))
    CHECKS.append(check("MAME 6809 core: CPU contract CONTROLS (each rule undone, must fail its tests)",
                        [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "cpu",
                                          "m6809_controls.py")],
                        ok=lambda out: bool(re.search(r"^ok +the core as it is -> 29 tests, failing: none$", out, re.M))
                        and len(re.findall(r"^ok +undone: ", out, re.M)) == 53
                        and bool(re.search(r"^controls: all as expected$", out, re.M))))
# MAME's Z80 core (src/csrc/cpu/z80_mame.cpp, its instructions generated from MAME's z80.lst; the Accent SA's):
# CONTRACT.md 15's clauses (src/csrc/cpu/test_z80_contract.c, hand-assembled bytes, no firmware), and its must-fail
# controls (cpu/z80_controls.py: each rule undone in a scratch copy must fail exactly its tests; some fifty builds of its
# own, half a minute).  And the CP/M instruction exercisers on it (test_z80_zex.c: zexdoc the documented flags, zexall
# every bit of F and the undocumented opcodes; some 40 s each), every group OK, when paths.local's ZEX names the folder
# that holds them (Frank Cringle's, GPL: test inputs, never in the repository); their controls (z80_controls.py --zex)
# undo a documented result, which both must report, and bits 3 and 5 of F, which zexall alone must.
if os.path.isfile(os.path.join(LIB, "test_z80_contract.exe")):
    _CPU = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "cpu")
    CHECKS.append(check("MAME Z80 core: CPU contract tests", [os.path.join(LIB, "test_z80_contract.exe")]))
    CHECKS.append(check("MAME Z80 core: CPU contract CONTROLS (each rule undone, must fail its tests)",
                        [PY, os.path.join(_CPU, "z80_controls.py")],
                        ok=lambda out: bool(re.search(r"^ok +the core as it is -> 27 tests, failing: none$", out, re.M))
                        and len(re.findall(r"^ok +undone: ", out, re.M)) == 47
                        and bool(re.search(r"^controls: all as expected$", out, re.M))))
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    from tools import repo_paths as _rp_zex      # noqa: E402
    _ZEX = _rp_zex.lookup("ZEX") or ""
    if _ZEX and all(os.path.isfile(os.path.join(_ZEX, z + ".com")) for z in ("zexdoc", "zexall")):
        for z in ("zexdoc", "zexall"):
            CHECKS.append(check("MAME Z80 core: %s, every group" % z,
                                [os.path.join(LIB, "test_z80_zex.exe"), os.path.join(_ZEX, z + ".com")],
                                ok=lambda out: bool(re.search(r"^zex: 67 of 67 groups OK, 0 ERROR; the warm boot at "
                                                              r"0000: all passed$", out, re.M))))
        CHECKS.append(check("MAME Z80 core: exerciser CONTROLS (a flag rule undone, must be reported)",
                            [PY, os.path.join(_CPU, "z80_controls.py"), "--zex", _ZEX],
                            ok=lambda out: len(re.findall(r"^ok +as it is: ", out, re.M)) == 2
                            and bool(re.search(r"^ok +undone: DAA.*zexdoc ERROR, zexall ERROR$", out, re.M))
                            and bool(re.search(r"^ok +undone: CP: bits 3 and 5.*zexdoc OK, zexall ERROR$", out, re.M))
                            and bool(re.search(r"^zex controls: all as expected$", out, re.M))))
# MAME's V40 core (the Speak-Out's, src/csrc/cpu/v40_mame.cpp) and the Speak-Out board on it (src/csrc/speakout): the
# add-on's default since 0.7 (mame-steps).  The contract's clauses, the board's own rules, and, with the firmware,
# the board against the old Unicorn host, selected explicitly as a development reference (speakout_core_compare.py:
# steps coupled as Unicorn's instructions, every write identical -- the shipped mame-steps; clocks at 8 MHz,
# experimental: a speed grade, not a measured clock -- the speech frames identical, the times classified) with its
# must-fail control, and the driver on the MAME core: mame-steps gated, mame a smoke test (Astra, Reply 105).  Built
# by src/csrc/speakout/build_board.py.
SO_LIB = os.path.join(os.path.dirname(HERE), "dist", "speakout-lib")
if os.path.isfile(os.path.join(SO_LIB, "test_v40_contract.exe")):
    CHECKS.append(check("MAME V40 core: CPU contract tests", [os.path.join(SO_LIB, "test_v40_contract.exe")]))
    CHECKS.append(check("Speak-Out board (MAME V40): its rules", [os.path.join(SO_LIB, "test_so_board.exe")]))
    SO_HEX = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "gw-micro-speakout", "SPEAKOUT.HEX")
    if os.path.isfile(SO_HEX) and os.path.isfile(os.path.join(SO_LIB, "x64", "speakout_v40.dll")):
        CHECKS.append(check("Speak-Out: MAME V40 core against Unicorn", [PY, "speakout_core_compare.py"]))
        # GW Micro's Sounding Board (SBLOAD.COM + SB.COM 2.7 on MAME's 8086): its front end is the Speak-Out's, frame
        # for frame; the control gives it each sentence without its last word (tools/check_soundingboard.py)
        SB_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "gw-micro-sounding-board")
        if all(os.path.isfile(os.path.join(SB_DIR, f)) for f in ("SBLOAD.COM", "SB.COM")):
            SB_CHECK = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_soundingboard.py")
            CHECKS.append(check("Sounding Board: its front end is the Speak-Out's, frame for frame", [PY, SB_CHECK]))
            CHECKS.append(check("Sounding Board CONTROL (each sentence without its last word, must fail)",
                                [PY, SB_CHECK], env={"SB_CHECK_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^FAIL  Hello, this is the Sounding Board\. ",
                                            r"^sounding board: 5 FAILED$"]))
            # its host in C (sb_host.c) = the Python reference, write for write; the control runs the reference's
            # chip 1 % fast.  And the voice (voices.c speakout:soundingboard) through the voice API every platform uses
            SB_HOST = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_sb_host.py")
            SB_VOICE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_sb_voice.py")
            CHECKS.append(check("Sounding Board host in C = soundingboard.py, write for write", [PY, SB_HOST]))
            CHECKS.append(check("Sounding Board host CONTROL (the reference's chip 1 % fast, must fail)", [PY, SB_HOST],
                                env={"SB_HOST_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^FAIL  every chip write: ", r"^sb host: 2 FAILED$"]))
            CHECKS.append(check("Sounding Board voice: listed, available, speaks (voice API)", [PY, SB_VOICE]))
            CHECKS.append(check("Sounding Board voice CONTROL (SB.COM missing, must fail)", [PY, SB_VOICE],
                                env={"SB_VOICE_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^FAIL  available with SBLOAD\.COM and SB\.COM ", r"^sb voice: 4 FAILED$"]))
            # letters typed at rate 0 (a listener: part of the previous letter heard at the head of the next): a text
            # goes on while the chip still sounds its last phoneme (so_host.c / sb_host.c held()), the Speak-Out's
            # front end on both boxes; the control leaves the held phoneme out of busy(), as it was
            SO_TAIL = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_so_tail.py")]
            CHECKS.append(check("Speak-Out and Sounding Board at rate 0: no letter starts with the last", SO_TAIL))
            CHECKS.append(check("Rate 0 letters CONTROL (the held phoneme left out, must fail)", SO_TAIL,
                                env={"SSI263_SO_TAIL_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^FAIL  soundingboard rate 0 to its end +a: held S, ",
                                            r"^FAIL  speakout rate 0 cut at 0\.12 s +e: held E, ",
                                            r"^so tail: 4 FAILED$"]))
            # a long text (a listener's report: speech lost, then none at all): SB.COM's frame ring fills, so the
            # host prints the text as it empties (sb_host.c feed) and a fault reboots the box (so_voice.c).  Controls:
            # the whole text in one printer call, as it was (the long text lost: both hosts fault; the voice speaks
            # again after it); and with the fault unsaid too, as it was (the voice silent from then on)
            CHECKS.append(check("Sounding Board host CONTROL (a long text in one printer call, must fail)",
                                [PY, SB_HOST], env={"SSI263_SB_PACE_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^FAIL  the Python reference ran: call 0058:0000 still waiting",
                                            r"^FAIL  the C host ran: FAULT call 0058:0000 still waiting",
                                            r"^sb host: \d FAILED$"]))
            CHECKS.append(check("Sounding Board voice CONTROL (a long text in one printer call, must fail)",
                                [PY, SB_VOICE], env={"SSI263_SB_PACE_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^FAIL  a long text speaks to its end +0\.0 s",
                                            r"^ok    after it, the voice speaks again ", r"^sb voice: 1 FAILED$"]))
            CHECKS.append(check("Sounding Board voice CONTROL (and the fault unsaid: silent after it, must fail)",
                                [PY, SB_VOICE], env={"SSI263_SB_PACE_BREAK": "1", "SO_VOICE_FAULT_BREAK": "1"},
                                expect_fail=True,
                                fail_marks=[r"^FAIL  after it, the voice speaks again +0 samples",
                                            r"^sb voice: 2 FAILED$"]))
            CHECKS.append(check("Speak-Out voice CONTROL (a long text sent at once, its ring wrapping, must fail)",
                                [PY, SB_VOICE], env={"SSI263_SO_PACE_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^FAIL  the Speak-Out: a long text to its end ",
                                            r"^ok    a long text speaks to its end ", r"^sb voice: 1 FAILED$"]))
        CHECKS.append(check("Speak-Out: MAME V40 core CONTROL (a value flipped, must fail)",
                            [PY, "speakout_core_compare.py"], env={"SPEAKOUT_COMPARE_FLIP": "1"}, expect_fail=True,
                            fail_marks=[r"^mame-steps: write values DIFFER from Unicorn's at write \d+ of",
                                        r"^  utterance 1: speech frames DIFFER at frame \d+",
                                        r"^speakout cores: 2 FAILED$"]))
        # mame-steps is the default since 0.7: the plain driver_sim speakout checks (64- and 32-bit) and complete_fuzz
        # speakout above gate it (their explicit mame-steps copies here are gone).  mame (8 MHz clocks) stays a
        # labelled experimental smoke test only
        CHECKS.append(check("driver_sim speakout on the MAME V40 core (mame at 8 MHz: experimental smoke test)",
                            [PY, "-S", "driver_sim.py", "speakout", NVDA, "rt"], env={"SSI263_SPEAKOUT_CORE": "mame"}))
    # so_voice (src/csrc/speakout/so_voice.c, so_host.c: the driver's front end and speakout.py's host in C, for
    # speech-dispatcher and Android): the real driver's PCM, byte for byte, on texts, settings, every sample rate, a
    # capital and cancels; two controls (the driver's currencies() skipped: from the currency case on; the C host's
    # cpu_ips 1 % fast: from the first case); its text path on random texts, with a control (strip() to spaces only);
    # and the C API alone (so_render: the firmware and a text into a WAV, no Python)
    if os.path.isfile(SO_HEX) and os.path.isfile(os.path.join(SO_LIB, "x64", "so_voice.dll")):
        CHECKS.append(check("so_voice = the NVDA Speak-Out driver, byte for byte", [PY, "so_voice_equiv.py"]))
        CHECKS.append(check("so_voice CONTROL (driver's currencies skipped, must fail)", [PY, "so_voice_equiv.py"],
                            env={"SO_VOICE_EQUIV_BREAK": "currencies"}, expect_fail=True,
                            fail_marks=[r"^CONTROL: the driver's currencies\(\) is skipped",
                                        r"^same  plain ", r"^DIFF  numbers\+currency ",
                                        r"^(?!21 )\d+ of 21 utterances byte-identical to the NVDA driver"]))
        CHECKS.append(check("so_voice CONTROL (C host's cpu_ips 1 % fast, must fail)", [PY, "so_voice_equiv.py"],
                            env={"SO_VOICE_EQUIV_BREAK": "timing"}, expect_fail=True,
                            fail_marks=[r"^CONTROL: the C host's cpu_ips is 1 % fast", r"^DIFF  plain ",
                                        r"^(?!21 )\d+ of 21 utterances byte-identical to the NVDA driver"]))
        CHECKS.append(check("so_voice text = the driver's, 5000 random texts", [PY, "so_voice_text_equiv.py", "5000", "1"]))
        CHECKS.append(check("so_voice text CONTROL (strip() to spaces only, must fail)",
                            [PY, "so_voice_text_equiv.py", "2000", "1"], env={"SO_VOICE_TEXT_BREAK": "1"},
                            expect_fail=True,
                            fail_marks=[r"^DIFF ", r"^(?!2000 )\d+ of 2000 texts give the box the same bytes"]))
    if os.path.isfile(SO_HEX):
        # index marks (src/csrc/marks.h): the Speak-Out's own, Ctrl-E [ x at the front of each marked word, each mark
        # reported where the box's reply comes on its serial line; the chip's writes the unmarked text's
        CHECKS.append(check("so_voice: index marks by the box's own Ctrl-E [", [PY, "so_marks.py"]))
        CHECKS.append(check("so_voice marks CONTROL (every mark with the first block, must fail)", [PY, "so_marks.py"],
                            env={"SO_MARKS_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL place ", r"^FAIL lines ", r"^FAIL end ", r"^FAIL dense ",
                                        r"^FAIL cancel ", r"^FAIL twins ", r"^ok +frames ", r"^so marks: 6 FAILED$"]))
        CHECKS.append(check("so_voice marks CONTROL (a mark for every one on a word, must fail)", [PY, "so_marks.py"],
                            env={"SO_MARKS_BREAK": "2"}, expect_fail=True,
                            fail_marks=[r"^FAIL same +three marks on one word: \[.3 mark before 'two'",
                                        r"^so marks: 2 FAILED$"]))
        CHECKS.append(check("so_voice marks CONTROL (the marks left after a cancel, must fail)", [PY, "so_marks.py"],
                            env={"SO_MARKS_BREAK": "3"}, expect_fail=True,
                            fail_marks=[r"^FAIL cancel .* 5 reported after it", r"^so marks: 1 FAILED$"]))
        CHECKS.append(check("so_voice marks CONTROL (the box's mark inside its word, must fail)", [PY, "so_marks.py"],
                            env={"SO_MARKS_BREAK": "4"}, expect_fail=True,
                            fail_marks=[r"^FAIL frames .*phonemes DIFFER", r"^FAIL bytes ", r"^so marks: 7 FAILED$"]))
    # ... and the Accent-PC's (as_voice.h): Ctrl-F at the front of each marked word, the unit's prompts on its serial
    # line, the marks following the audio the voice holds back
    CHECKS.append(check("as_voice: index marks by the unit's own Ctrl-F", [PY, "as_marks.py"]))
    CHECKS.append(check("as_voice marks CONTROL (every mark with the first block, must fail)", [PY, "as_marks.py"],
                        env={"AS_MARKS_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL place ", r"^FAIL twins ", r"^FAIL end ", r"^FAIL dense ", r"^FAIL cancel ",
                                    r"^ok +frames ", r"^as marks: 5 FAILED$"]))
    CHECKS.append(check("as_voice marks CONTROL (a Ctrl-F for every mark on a word, must fail)", [PY, "as_marks.py"],
                        env={"AS_MARKS_BREAK": "2"}, expect_fail=True,
                        fail_marks=[r"^FAIL same +three marks on one word: \[.3 Ctrl-F before 'two'",
                                    r"^as marks: 1 FAILED$"]))
    CHECKS.append(check("as_voice marks CONTROL (the marks left after a cancel, must fail)", [PY, "as_marks.py"],
                        env={"AS_MARKS_BREAK": "3"}, expect_fail=True,
                        fail_marks=[r"^FAIL cancel .* [1-9] reported after it", r"^as marks: 1 FAILED$"]))
    CHECKS.append(check("as_voice marks CONTROL (the Ctrl-F inside its word, must fail)", [PY, "as_marks.py"],
                        env={"AS_MARKS_BREAK": "4"}, expect_fail=True,
                        fail_marks=[r"^FAIL frames .*phonemes DIFFER", r"^FAIL bytes ", r"^as marks: 5 FAILED$"]))
    # ... and the Accent-mini's (am_voice.h): Ctrl-F after the word before each marked word, the driver's own count
    # of marks passed read from its memory
    CHECKS.append(check("am_voice: index marks by the driver's own Ctrl-F", [PY, "am_marks.py"]))
    CHECKS.append(check("am_voice marks CONTROL (every mark with the first block, must fail)", [PY, "am_marks.py"],
                        env={"AM_MARKS_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL place ", r"^FAIL clause ", r"^FAIL job ", r"^FAIL twins ", r"^FAIL end ",
                                    r"^FAIL dense ", r"^FAIL cancel ", r"^ok +frames ", r"^am marks: 8 FAILED$"]))
    CHECKS.append(check("am_voice marks CONTROL (a Ctrl-F for every mark on a word, must fail)", [PY, "am_marks.py"],
                        env={"AM_MARKS_BREAK": "2"}, expect_fail=True,
                        fail_marks=[r"^FAIL same +three marks on one word: \[.3 Ctrl-F before 'two'",
                                    r"^FAIL dash .*2 Ctrl-F after 'No'", r"^am marks: 2 FAILED$"]))
    CHECKS.append(check("am_voice marks CONTROL (the marks left after a cancel, must fail)", [PY, "am_marks.py"],
                        env={"AM_MARKS_BREAK": "3"}, expect_fail=True,
                        fail_marks=[r"^FAIL cancel .* [1-9] reported after it", r"^am marks: 1 FAILED$"]))
    CHECKS.append(check("am_voice marks CONTROL (the Ctrl-F inside the word before, must fail)", [PY, "am_marks.py"],
                        env={"AM_MARKS_BREAK": "4"}, expect_fail=True,
                        fail_marks=[r"^FAIL frames .*phonemes DIFFER", r"^FAIL bytes ", r"^am marks: 8 FAILED$"]))
    # the Accent-mini speaks a long text item whole (#67: the call handing it the text was taken for a stall after 30 s
    # and the rest lost); the control counts the limit from the call's start, as it was
    CHECKS.append(check("am_voice: a 3,000-character item spoken whole (#67)", [PY, "am_long_text.py"]))
    CHECKS.append(check("am_voice long text CONTROL (30 s from the call's start, must fail)", [PY, "am_long_text.py"],
                        env={"AM_LONG_TEXT_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL whole +default: 3000 characters, 29\.\d+ s of audio, fault True$",
                                    r"^accent-mini long text: 2 FAILED$"]))
    # a cancel while the driver still takes a long text stops at once (the stack slot), at a capital's pitch too (#74):
    # one control takes the slot in the driver's own segment, the other restores the pitch before the cancel
    CHECKS.append(check("am_voice: a cancel during a long text stops at once, at a changed pitch too (#74)",
                        [PY, "am_cancel_capital.py"]))
    CHECKS.append(check("am_voice cancel CONTROL (the count slot in the driver's segment, must fail)",
                        [PY, "am_cancel_capital.py"], env={"AM_CANCEL_CAPITAL_BREAK": "ss"}, expect_fail=True,
                        fail_marks=[r"^FAIL plain ", r"^FAIL capital ", r"^accent-mini cancel: 2 FAILED$"]))
    CHECKS.append(check("am_voice cancel CONTROL (the pitch restored before the cancel, must fail)",
                        [PY, "am_cancel_capital.py"], env={"AM_CANCEL_CAPITAL_BREAK": "restore"}, expect_fail=True,
                        fail_marks=[r"^ok   plain ", r"^FAIL capital ", r"^accent-mini cancel: 1 FAILED$"]))
    # ... and the SmarTalk's (st_voice.h): Ctrl-F after the word before each marked word, the parts cut where they
    # are without marks, the TSR's own count of marks passed
    CHECKS.append(check("st_voice: index marks by the TSR's own Ctrl-F", [PY, "st_marks.py"]))
    CHECKS.append(check("st_voice marks CONTROL (every mark with the first block, must fail)", [PY, "st_marks.py"],
                        env={"ST_MARKS_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL place ", r"^FAIL twins ", r"^FAIL end ", r"^FAIL dense ", r"^FAIL cancel ",
                                    r"^ok +frames ", r"^st marks: 5 FAILED$"]))
    CHECKS.append(check("st_voice marks CONTROL (a Ctrl-F for every mark on a word, must fail)", [PY, "st_marks.py"],
                        env={"ST_MARKS_BREAK": "2"}, expect_fail=True,
                        fail_marks=[r"^FAIL same +three marks on one word: \[.3 Ctrl-F before 'two'",
                                    r"^st marks: 1 FAILED$"]))
    CHECKS.append(check("st_voice marks CONTROL (the marks left after a cancel, must fail)", [PY, "st_marks.py"],
                        env={"ST_MARKS_BREAK": "3"}, expect_fail=True,
                        fail_marks=[r"^FAIL cancel .* [1-9] reported after it", r"^st marks: 1 FAILED$"]))
    CHECKS.append(check("st_voice marks CONTROL (the Ctrl-F inside the marked word, must fail)", [PY, "st_marks.py"],
                        env={"ST_MARKS_BREAK": "4"}, expect_fail=True,
                        fail_marks=[r"^FAIL frames .*phonemes DIFFER", r"^FAIL bytes ", r"^st marks: 4 FAILED$"]))
    _SB_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "gw-micro-sounding-board")
    if all(os.path.isfile(os.path.join(_SB_DIR, n)) for n in ("SBLOAD.COM", "SB.COM")):
        # ... and the Sounding Board's, the same cases: its marks read from its DOS driver's own count of marks
        # crossed and the last one's value (sb_host.h sbh_replies)
        _SBM = [PY, "so_marks.py", "--soundingboard"]
        CHECKS.append(check("so_voice: index marks, the Sounding Board (its driver's own count)", _SBM))
        CHECKS.append(check("so_voice marks CONTROL (the Sounding Board: every mark with the first block, must fail)",
                            _SBM, env={"SO_MARKS_BREAK": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL place ", r"^FAIL lines ", r"^FAIL end ", r"^FAIL dense ",
                                        r"^FAIL cancel ", r"^FAIL twins ", r"^ok +frames ", r"^so marks: 6 FAILED$"]))
        CHECKS.append(check("so_voice marks CONTROL (the Sounding Board: the mark inside its word, must fail)", _SBM,
                            env={"SO_MARKS_BREAK": "4"}, expect_fail=True,
                            fail_marks=[r"^FAIL frames .*phonemes DIFFER", r"^FAIL bytes ", r"^so marks: 7 FAILED$"]))
    if os.path.isfile(SO_HEX) and os.path.isfile(os.path.join(SO_LIB, "so_render.exe")):
        CHECKS.append(check("Speak-Out: the C API alone (so_render)",
                            [os.path.join(SO_LIB, "so_render.exe"), SO_HEX, "Testing one two three.",
                             os.path.join(HERE, "out", "so_render_test.wav")],
                            ok=lambda out: bool(re.search(r"^[1-9]\d*\.\d\d s of audio in ", out, re.M))))
    # the text after a cancel reads as alone (test_so_cancel.c: "Custom ..." cut after each of its first 8 phonemes,
    # then "Hello there ..."); the control, the cancel without its CR, gives the extra UH after cuts 2 and 3
    # (complete_fuzz speakout's step 12 under the suite's load)
    if os.path.isfile(SO_HEX) and os.path.isfile(os.path.join(SO_LIB, "test_so_cancel.exe")):
        CHECKS.append(check("Speak-Out: the text after a cancel reads as alone",
                            [os.path.join(SO_LIB, "test_so_cancel.exe"), SO_HEX]))
        CHECKS.append(check("Speak-Out: cancel CONTROL (no CR after the ^X, must fail)",
                            [os.path.join(SO_LIB, "test_so_cancel_old.exe"), SO_HEX], expect_fail=True,
                            fail_marks=[r"^ok +cut after K: ", r"^FAIL cut after K HF: HF EH EH LF LF UH O O U",
                                        r"^FAIL cut after K HF UH: HF EH EH LF LF UH O O U",
                                        r"^ok +cut after K HF UH UH UH S T HF: ", r"^cancel: FAILED$"]))

# The Accent SA, the stand-alone box, in C (src/csrc/accentz80: its board on MAME's Z80, from Kevin Horton's drawing and
# PLD equations, under the Accent-PC's host and voice; not a shipped voice).  The board's rules on small programs, no
# firmware (test_az_board.c), and their must-fail controls (az_controls.py: each rule undone in a scratch copy must
# fail exactly its tests; 23 small builds).  Then, with the two ROMs in firmware/aicom-accent-sa-z80: the firmware on
# the board (test_az_firmware.py through az_trace: the greeting it says, the flush, the ports it reaches, the same
# writes at any block size, the commands the voices send, 4.0 against 4.1 when both are there) with its three controls;
# and issue #8's completion checks on this unit (test_as_complete.py, AS_COMPLETE_UNIT=sa, on the unit's own test
# library: it is not a shipped voice, so ssi263speech.dll does not hold it) with the settle-off control.  Built by
# src/csrc/accentz80/build_board.py.
AZ_LIB = os.path.join(os.path.dirname(HERE), "dist", "accentz80-lib")
AZ_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "accentz80")
AZ_ROMS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "aicom-accent-sa-z80")
if os.path.isfile(os.path.join(AZ_LIB, "test_az_board.exe")):
    CHECKS.append(check("Accent SA board (MAME Z80): its rules", [os.path.join(AZ_LIB, "test_az_board.exe")]))
    CHECKS.append(check("Accent SA board CONTROLS (each rule undone, must fail its tests)",
                        [PY, os.path.join(AZ_DIR, "az_controls.py")],
                        ok=lambda out: bool(re.search(r"^ok +the board as it is -> 9 tests, failing: none$", out, re.M))
                        and len(re.findall(r"^ok +undone: ", out, re.M)) == 22
                        and bool(re.search(r"^controls: all as expected$", out, re.M))))
    if all(os.path.isfile(os.path.join(AZ_ROMS, n)) for n in ("ACU5_V41.BIN", "ACU4_V40.BIN")):
        AZ_FW = os.path.join(AZ_DIR, "test_az_firmware.py")
        AZ_SUM = r"^accent sa z80 firmware: FAILED$"
        CHECKS.append(check("Accent SA: its firmware on the board (greeting, commands, block sizes, versions)",
                            [PY, AZ_FW],
                            ok=lambda out: len(re.findall(r"^ok +(greeting|flush|ports|blocks|rate|pitch|voice|monotone"
                                                          r"|marks) ", out, re.M)) == 9
                            and bool(re.search(r"^accent sa z80 firmware: ok$", out, re.M))))
        CHECKS.append(check("Accent SA firmware CONTROL (the greeting flushed, must fail)", [PY, AZ_FW],
                            env={"AZ_FW_BREAK": "flushed"}, expect_fail=True,
                            fail_marks=[r"^FAIL greeting +at power-up: nothing$", r"^ok +flush ", r"^ok +marks ", AZ_SUM]))
        CHECKS.append(check("Accent SA firmware CONTROL (a value flipped, must fail)", [PY, AZ_FW],
                            env={"AZ_FW_BREAK": "flip"}, expect_fail=True,
                            fail_marks=[r"^FAIL blocks +.*identical, DIFFERENT, identical$", r"^ok +greeting ",
                                        r"^ok +marks ", AZ_SUM]))
        CHECKS.append(check("Accent SA firmware CONTROL (the commands left out, must fail)", [PY, AZ_FW],
                            env={"AZ_FW_BREAK": "nocommands"}, expect_fail=True,
                            fail_marks=[r"^FAIL rate ", r"^FAIL pitch ", r"^FAIL voice ", r"^FAIL monotone ",
                                        r"^FAIL marks +three Ctrl-Fs: 0 prompts", r"^ok +greeting ", r"^ok +blocks ",
                                        AZ_SUM]))
        AZ_COMPLETE = os.path.join(os.path.dirname(AZ_DIR), "accentpc", "test_as_complete.py")
        AZ_DLL = os.path.join(AZ_LIB, "x64", "accent_sa_z80.dll")
        if os.path.isfile(AZ_DLL):
            CHECKS.append(check("Accent SA: a text done only when said (issue #8's checks on this unit)",
                                [PY, AZ_COMPLETE, AZ_DLL], env={"AS_COMPLETE_UNIT": "sa"},
                                ok=lambda out: bool(re.search(
                                    r"^checks: done ok, complete ok, audio ok, latency ok, phase ok, replace ok, limit "
                                    r"ok$", out, re.M)) and bool(re.search(r"^accent sa z80 completion: ok$", out, re.M))))
            CHECKS.append(check("Accent SA completion CONTROL (the settle off, must fail)", [PY, AZ_COMPLETE, AZ_DLL],
                                env={"AS_COMPLETE_UNIT": "sa", "AS_COMPLETE_BREAK": "1"}, expect_fail=True,
                                fail_marks=[r"^EARLY  rate +100 job +'Rate: slider 100 alt\+r'",
                                            r"^checks: done ok, complete \d+ FAILED, audio ok, latency ok, phase \d+ "
                                            r"FAILED, replace ok, limit ok$",
                                            r"^accent sa z80 completion: FAILED$"]))
# The Accent-PC in C (src/csrc/accentpc: its board on MAME's 8085 and accent_pc.py's host; the add-on's default since
# 0.7, SSI263_ACCENT_PC_CORE=c; the Python 8085 is the development reference): the board's rules (test_as_board.c; their must-fail
# controls, seventeen builds, are accentpc/as_controls.py's, run by hand as so_controls.py); the C host against the
# Python host (compare_accent_pc.py --quick: every write's value and chip time, the audio and the counting events
# identical) with two controls, one value flipped and the core's own counting (writes identical, the counting
# predicate must catch it); the C API alone (as_render: the ROMs from their folder, a text into a WAV, no Python); and
# the built add-on's Accent-PC voice on it, 64- and 32-bit.  Built by src/csrc/accentpc/build_board.py.
ASA_LIB = os.path.join(os.path.dirname(HERE), "dist", "accentpc-lib")
ASA_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "accentpc")
ASA_ROMS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "aicom-accent-sa")
if os.path.isfile(os.path.join(ASA_LIB, "test_as_board.exe")):
    CHECKS.append(check("Accent-PC board (MAME 8085): its rules", [os.path.join(ASA_LIB, "test_as_board.exe")]))
    CHECKS.append(check("Accent-PC: the C API alone (as_render)",
                        [os.path.join(ASA_LIB, "as_render.exe"), ASA_ROMS, "Testing one two three.",
                         os.path.join(HERE, "out", "as_render_test.wav")],
                        ok=lambda out: bool(re.search(r"^[1-9]\d*\.\d\d s of audio in ", out, re.M))))
    if os.path.isfile(os.path.join(ASA_LIB, "x64", "accent_pc.dll")):
        CMP_ASA = os.path.join(ASA_DIR, "compare_accent_pc.py")
        CHECKS.append(check("Accent-PC: C host = Python host (writes, times, audio, counting)", [PY, CMP_ASA, "--quick"]))
        CHECKS.append(check("Accent-PC: C host CONTROL (a value flipped, must fail)",
                            [PY, CMP_ASA, "--quick", "--only", "commands"],
                            env={"ACCENTPC_COMPARE_FLIP": "1"}, expect_fail=True,
                            fail_marks=[r"^FAIL values +write values DIFFER at write 100 of \d+/\d+",
                                        r"^ok +times +every write's chip time identical", r"^accent_pc cores: FAILED$"]))
        CHECKS.append(check("Accent-PC: C host CONTROL (the core's own counting, must fail)",
                            [PY, CMP_ASA, "--quick", "--only", "commands"],
                            env={"ACCENTPC_COMPARE_SLICES": "chip"}, expect_fail=True,
                            fail_marks=[r"^FAIL counting +the Python host: [1-9]\d* acceptance\(s\) ended a slice, "
                                        r"0 TRAP\(s\) in EI's shadow; the C board: 0 carried, 0 held",
                                        r"^ok +values", r"^ok +times", r"^accent_pc cores: FAILED$"]))
        # the C host's ROM folder named outside the code page, or with an ANSI name that is also UTF-8 (the wheel's
        # bug, df3ec8e); the control encodes it as "mbcs", as it was
        HOST_PATHS = os.path.join(ASA_DIR, "test_host_paths.py")
        CHECKS.append(check("Accent-PC: C host from folders named outside the code page", [PY, HOST_PATHS]))
        CHECKS.append(check("Accent-PC: C host paths CONTROL (the folder as mbcs, must fail)", [PY, HOST_PATHS],
                            env={"ACCENT_PC_PATHS_BREAK": "mbcs"}, expect_fail=True,
                            fail_marks=[r"^FAIL the Accent-PC host from a folder named '\\u0416.*UnicodeEncodeError",
                                        r"^FAIL the Accent-PC host from a folder named '(?!\\u0416).*cannot open",
                                        r"^accent pc host paths: 2 FAILED$"]))
        CHECKS.append(check("driver_sim accentsa on the C host (NVDA 64-bit)",
                            [PY, "-S", "driver_sim.py", "accentsa", NVDA, "rt-c"], env={"SSI263_ACCENT_PC_CORE": "c"}))
        if os.path.isfile(PY37) and os.path.isdir(os.path.join(WIN7, "nvda2023app")):      # the x86 DLL
            CHECKS.append(check("driver_sim accentsa on the C host (nvda2023app, 32-bit)",
                                [PY37, "run37.py", "../driver_sim.py", "accentsa", "nvda2023app", "rt-c"],
                                env={"NVDA_APP": "nvda2023app", "SSI263_ACCENT_PC_CORE": "c"}, cwd=WIN7))

# MAME's 8086 core (the Accent-mini's PC, src/csrc/cpu/i86_mame.cpp; the default since 0.7, Unicorn the development
# reference, selected explicitly by compare_i86_accent.py): CONTRACT.md's
# clauses (test_i86_contract.c; its must-fail controls: cpu/i86_controls.py); the Accent-mini's scripted scenarios on
# both CPUs, every promised invariant identical -- write values and times, audio, registers, FLAGS by its policy
# (Reply 106), host log, memory after INIT but for its allow-list, INIT snapshots (cpu/compare_i86_accent.py) -- with
# a must-fail control per invariant, each perturbing exactly one of them and showing its own FAIL line beside the
# others' ok (Astra, Reply 104); and the built add-on on it (SSI263_ACCENT_CORE=mame)
if os.path.isfile(os.path.join(LIB, "test_i86_contract.exe")):
    CHECKS.append(check("MAME 8086 core: CPU contract tests", [os.path.join(LIB, "test_i86_contract.exe")]))
PC86 = os.path.join(LIB, "x64", "pc86.dll")
if os.path.isfile(PC86):
    CMP86 = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "cpu", "compare_i86_accent.py")
    CHECKS.append(check("MAME 8086 core: Accent-mini writes = Unicorn's", [PY, CMP86, "--quick"],
                        env={"SSI263_PC86_DLL": PC86}))
    CHECKS.append(check("MAME 8086 core: Accent-mini writes CONTROL (one value flipped, must fail)",
                        [PY, CMP86, "--quick", "--control"], env={"SSI263_PC86_DLL": PC86}, expect_fail=True,
                        fail_marks=[r"^FAIL init +write values DIFFER at write 8 of 17/17",
                                    r"^FAIL state +write values DIFFER at write \d+ of", r"^compare_i86_accent: FAILED$"]))
    OK86 = {"values": r"^ok +%s +\d+ writes, values identical", "times": r"^ok +%s +times identical",
            "audio": r"^ok +%s +audio identical", "regs": r"^ok +%s +CPU registers identical",
            "flags": r"^ok +%s +FLAGS identical in bits 0-11 at \d+ samples .* 0000 / F000 \(unicorn / mame\) at every",
            "log": r"^ok +%s +host log identical", "mem": r"^ok +init +memory after INIT identical but for 4 allowed",
            "snapshot": r"^ok +state +INIT snapshots: .* identical$"}
    for what, scen, fails, mark in (
            ("time", "init", "times", r"^FAIL init +write times DIFFER: 1 of 17, the largest \+0\.000001 s at write 8"),
            ("pcm", "state", "audio", r"^FAIL state +audio DIFFERS \(\d+ / \d+ blocks\)"),
            ("reg", "init", "regs", r"^FAIL init +CPU registers DIFFER \(ax=0000 .* \| ax=10000 "),
            ("log", "init", "log", r"^FAIL init +host log DIFFERS at line \d+ of (\d+)/\d+: unicorn None, mame "
                                   r"'\(a line the control added\)'"),
            ("mem", "init", "mem", r"^FAIL init +memory after INIT DIFFERS in 1 byte\(s\) outside the allowed FLAGS "
                                   r"images \(00500: "),
            ("allowed", "init", "mem", r"^FAIL init +memory after INIT DIFFERS in 1 byte\(s\) outside the allowed "
                                       r"FLAGS images \(9FFB5: 02/F3\)"),
            ("snapshot", "state", "snapshot", r"^FAIL state +INIT snapshots: .* DIFFER in regs$"),
            # FLAGS (Astra, Reply 106): a required flag flipped (IF; CF, an arithmetic one), the masked bits no
            # longer the recorded values, the snapshot's FLAGS
            ("flags", "init", "flags", r"^FAIL init +FLAGS DIFFER at 1 of \d+ samples: first \d+ \(INT 67h\): "
                                       r"unicorn 0002, mame F202, bits 0200 \(IF\)$"),
            ("carry", "init", "flags", r"^FAIL init +FLAGS DIFFER at 1 of \d+ samples: first \d+ \(the end\): "
                                       r"unicorn 0002, mame F003, bits 0001 \(CF\)$"),
            ("flagsmask", "init", "flags", r"^FAIL init +FLAGS bits 12-15 not the recorded 0000 / F000 at 1 of \d+ "
                                           r"samples: first \d+ \(INT 67h\): unicorn 0002, mame E002$"),
            ("snapflags", "state", "snapshot", r"^FAIL state +INIT snapshots: .*\(FLAGS_POLICY: 0002 / F202\).* "
                                               r"DIFFER in eflags$")):
        others = [OK86[k] % scen if "%s" in OK86[k] else OK86[k] for k in OK86
                  if k != fails and (k != "mem" or scen == "init") and (k != "snapshot" or scen == "state")]
        CHECKS.append(check("MAME 8086 core: Accent-mini CONTROL (%s perturbed, must fail)" % what,
                            [PY, CMP86, "--quick", "--only", scen],
                            env={"SSI263_PC86_DLL": PC86, "I86_COMPARE_PERTURB": what}, expect_fail=True,
                            fail_marks=[mark] + others + [r"^compare_i86_accent: FAILED$"]))
    CHECKS.append(check("driver_sim accent on the MAME 8086 core (NVDA 64-bit)", [PY, "-S", "driver_sim.py", "accent",
                        NVDA, "rt"], env={"SSI263_ACCENT_CORE": "mame", "SSI263_PC86_DLL": PC86}))
# the Python wheel (python/): built from this tree's libraries, installed into a fresh venv, the chip audible and
# deterministic and the Braille Lite byte for byte as bl.dll; its control (rate 70 asked for) must differ
WHEEL_TEST = os.path.join(os.path.dirname(os.path.dirname(HERE)), "python", "test_wheel.py")
if os.path.isfile(os.path.join(LIB, "x64", "bl.dll")):
    CHECKS.append(check("Python wheel (64-bit)", [PY, WHEEL_TEST, "--build", ENG]))
    CHECKS.append(check("Python wheel CONTROL (rate 70, must fail)", [PY, WHEEL_TEST, "--build", ENG],
                        env={"WHEEL_TEST_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^ok +the chip alone:", r"^FAIL +the Braille Lite:", r"^wheel: 1 FAILED$"]))
    # its firmware paths as strict "mbcs", as they were: a folder named outside the code page raised, and one whose
    # ANSI bytes are also UTF-8 was read by bl_fopen.h as another name
    CHECKS.append(check("Python wheel CONTROL (paths as mbcs, must fail)", [PY, WHEEL_TEST, "--build", ENG],
                        env={"WHEEL_TEST_BREAK": "mbcs"}, expect_fail=True,
                        fail_marks=[r"^ok +the Braille Lite: ",
                                    r"^FAIL the Braille Lite from a folder named '\\u0416.*UnicodeEncodeError",
                                    r"^FAIL the Braille Lite from a folder named '(?!\\u0416).*did not boot",
                                    r"^wheel: 2 FAILED$"]))
# Windows 7 (Tomi: Windows 7 support; the README promises 7 and later): every shipped Windows binary -- the newest
# built add-ons, the SAPI stage's native files (not its python/ folder) and the Blazie emulator -- imports nothing
# Windows 7 SP1 lacks (no newer DLL, API set or function; tools/win7_missing_apis.txt, from the SDK headers) and asks
# for no subsystem above 6.1.  The controls are built by w64devkit's gcc and must fail naming what 7 lacks.
WIN7_CHECK = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_win7_imports.py")
DIST = os.path.join(os.path.dirname(HERE), "dist")
# What ships, by name: this version's add-on (nvda/ssi263/manifest.ini), the SAPI stage sapi/build.ps1 makes, the
# emulator.  Each is --require'd, so a missing build fails here instead of the check passing on an old one (until
# 0.9.1 it read the 0.7 add-ons and the 0.7.0 SAPI stage).  S_TALK.EXE is a DOS program, not a PE file.
with open(os.path.join(os.path.dirname(HERE), "ssi263", "manifest.ini"), encoding="utf-8") as _f:
    ADDON_VERSION = re.search(r"^version\s*=\s*(\S+)", _f.read(), re.M).group(1)
WIN7_PATHS = [os.path.join(DIST, "ssi263-speech-%s.nvda-addon" % ADDON_VERSION), os.path.join(DIST, "sapi"),
              os.path.join(DIST, "blazie-emu")]
WIN7_FLAGS = sum((["--exclude", x] for x in ("python", "obj", "out", "firmware", "*S_TALK.EXE")), []) \
    + sum((["--require", x] for x in ("*ssi263-speech-%s.nvda-addon!*/ssi263speech.dll" % ADDON_VERSION,
                                       "*sapi/x64/ssi263_sapi.dll", "*sapi/x86/ssi263_sapi.dll",
                                       "*blazie-emu/blazie_*.exe")), [])
if all(os.path.exists(p) for p in WIN7_PATHS):
    CHECKS.append(check("Windows 7: shipped binaries import nothing 7 lacks",
                        [PY, WIN7_CHECK] + WIN7_PATHS + WIN7_FLAGS,
                        ok=lambda out: bool(re.search(r"^win7 imports: \d+ binaries, all load on Windows 7$", out, re.M))))
    # the check fed only the emulator (as it was fed only old builds): the add-on and the SAPI stage not read
    CHECKS.append(check("Windows 7: what ships CONTROL (only the emulator read, must fail)",
                        [PY, WIN7_CHECK, WIN7_PATHS[2]] + WIN7_FLAGS, expect_fail=True,
                        fail_marks=[r"^FAIL required: no binary matching \*ssi263-speech-",
                                    r"^FAIL required: no binary matching \*sapi/x64/"]))
else:
    print("note: the Windows 7 check needs %s built" % ", ".join(os.path.relpath(p, DIST) for p in WIN7_PATHS
                                                                 if not os.path.exists(p)))
for what, marks in (
        ("win8", [r"(?i)^ +import kernel32\.dll!SetProcessInformation: not in Windows 7"]),
        ("ucrt", [r"(?i)^ +import of ucrtbase\.dll: not in Windows 7: the Universal CRT"]),
        ("subsystem", [r"^ +PE header subsystem version 6\.2: above Windows 7's 6\.1"])):
    CHECKS.append(check("Windows 7 imports CONTROL (%s, must fail)" % what, [PY, WIN7_CHECK, "--control", what],
                        expect_fail=True, fail_marks=marks + [r"^control %s: built " % what,
                                                              r"^win7 imports: 1 binaries, 1 FAILED$"]))
CHECKS.append(check("stacked_q_symbols", [PY, "-S", "stacked_q_symbols.py", NVDA]))
# the Braille Lite driver keeps the unit's channel open after speech (hiss/whine until the firmware clicks off),
# at no cost to response time; the control runs it with keep open off and must fail
# (alone: its F times speech's first sound to 15 ms; under 16 other checks it read 205 ms against 115, 2026-10-29)
# the Braille Lite unit for a language NVDA marks: the exact tag first, the chosen voice kept (#69: Portuguese and
# Arabic (UAE) were spoken by the other unit of their language); the control takes the first of the base language
CHECKS.append(check("Braille Lite: the unit for a marked language (#69)", [PY, "voice_for_lang.py"]))
CHECKS.append(check("Braille Lite: the unit for a marked language CONTROL (the first of the language, must fail)",
                    [PY, "voice_for_lang.py"], env={"VOICE_FOR_LANG_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL chosen +blazie_pt +chosen, NVDA marks pt +-> blazie_pt_br",
                                r"^FAIL chosen +blazie_ar_ae ", r"^ok +switch .* pt_BR +-> blazie_pt_br$",
                                r"^voice for language: 5 FAILED$"]))
CHECKS.append(check("keep the channel open", [PY, "keep_open_test.py"], alone=True))
CHECKS.append(check("keep the channel open CONTROL (off, must fail)", [PY, "keep_open_test.py"],
                    env={"KEEP_OPEN_BREAK": "1"}, expect_fail=True, alone=True,
                    fail_marks=[r"^FAIL A hiss, keep open:", r"^FAIL A2 the click", r"^ok +F speech interrupting",
                                r"^keep open: 2 FAILED$"]))
# ... the click at the click-off (Tomi, 0.7: with keep open only): left out, only A2 must fail
CHECKS.append(check("keep the channel open CONTROL (no click, must fail)", [PY, "keep_open_test.py"],
                    env={"KEEP_OPEN_BREAK": "noclick"}, expect_fail=True, alone=True,
                    fail_marks=[r"^ok +A hiss, keep open:", r"^FAIL A2 the click", r"^keep open: 1 FAILED$"]))
# ... no second click after an utterance that said nothing (#70): its control clicks R3 = 00 seen or not
CHECKS.append(check("keep the channel open CONTROL (a click-off clicked again, must fail)", [PY, "keep_open_test.py"],
                    env={"KEEP_OPEN_BREAK": "reclick"}, expect_fail=True, alone=True,
                    fail_marks=[r"^ok +A2 the click", r"^FAIL G no click after an utterance that said nothing",
                                r"^keep open: 1 FAILED$"]))
# ... and with every fed sample silent, each audio check must reject it (Astra, Reply 95: missing sound passed)
CHECKS.append(check("keep the channel open CONTROL (mute, every audio check fails)", [PY, "keep_open_test.py"],
                    env={"KEEP_OPEN_BREAK": "mute"}))
# the chip's defaults for front ends without Python (ssi263_defaults.h): still params.py's and the ROM's, as compiled
# bl_voice (the driver's front end in C, for speech-dispatcher and Android): the real driver's PCM, byte for byte;
# and its control (the C side with packing flipped) must fail
# bl_voice on a host fault (Astra, Reply 112 item 2): the utterance ends and says so, the next one recovers
CHECKS.append(check("bl_voice: a host fault ends the utterance, the next recovers", [PY, "blv_fault_test.py"]))
CHECKS.append(check("bl_voice CONTROL (fault taken as busy, must fail)", [PY, "blv_fault_test.py"],
                    env={"BLV_FAULT_TEST_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL the faulted utterance ends and says so: .*NOT DONE",
                                r"^blv fault: 2 FAILED$"]))
CHECKS.append(check("bl_voice = the NVDA driver, byte for byte", [PY, "voice_equiv.py"]))
# index marks (src/csrc/marks.h): the Braille Lite's own Ctrl-F at the front of each marked word, each mark reported
# where the unit echoes it; the words never changed by a mark, the chip's writes compared with the unmarked text's
CHECKS.append(check("bl_voice: index marks by the unit's own Ctrl-F", [PY, "voice_marks.py"]))
CHECKS.append(check("bl_voice marks CONTROL (every mark in the first block, must fail)", [PY, "voice_marks.py"],
                    env={"VOICE_MARKS_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL place ", r"^FAIL lines ", r"^FAIL end ", r"^FAIL dense ", r"^FAIL cancel ",
                                r"^FAIL twins ", r"^voice marks: 7 FAILED$"]))
CHECKS.append(check("bl_voice marks CONTROL (a Ctrl-F for every mark on one word, must fail)", [PY, "voice_marks.py"],
                    env={"VOICE_MARKS_BREAK": "2"}, expect_fail=True,
                    fail_marks=[r"^FAIL same +three marks on one word: \[.3 Ctrl-F before 'two'", r"^voice marks: 2 FAILED$"]))
CHECKS.append(check("bl_voice marks CONTROL (the marks left after a cancel, must fail)", [PY, "voice_marks.py"],
                    env={"VOICE_MARKS_BREAK": "3"}, expect_fail=True,
                    fail_marks=[r"^FAIL cancel .* 5 reported after it", r"^voice marks: 1 FAILED$"]))
CHECKS.append(check("bl_voice marks CONTROL (a mark inside an amount where it stands, must fail)", [PY, "voice_marks.py"],
                    env={"VOICE_MARKS_BREAK": "4"}, expect_fail=True,
                    fail_marks=[r"^FAIL bytes .*Ctrl-F before \['pounds'\], wanted \['5'\]", r"^voice marks: 1 FAILED$"]))
CHECKS.append(check("bl_voice marks CONTROL (the Ctrl-F inside its word, must fail)", [PY, "voice_marks.py"],
                    env={"VOICE_MARKS_BREAK": "5"}, expect_fail=True,
                    fail_marks=[r"^FAIL frames .*phonemes DIFFER", r"^FAIL speech ", r"^voice marks: 9 FAILED$"]))
# ... and through the voice table (voices.h ssv_speak_marked): the unit's own on a measured Braille Lite, the
# Speak-Out, the Sounding Board, the Accents and the SmarTalk, estimated on the others; no marks = ssv_speak.  Then
# every voice made to estimate (SSV_MARKS_ESTIMATE: what a unit without marks gets), and the estimate's controls
SSV_MARKS = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_ssv_marks.py")]
CHECKS.append(check("voice table: index marks, own or estimated, on every voice here", SSV_MARKS))
CHECKS.append(check("voice table: index marks, estimated, on every voice here", SSV_MARKS,
                    env={"SSV_MARKS_ESTIMATE": "1"}))
CHECKS.append(check("voice table marks CONTROL (the estimate reports every mark at once, must fail)", SSV_MARKS,
                    env={"SSV_MARKS_ESTIMATE": "1", "SSV_MARKS_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL accentmini:mini +place ", r"^FAIL smartalk:smartalk +place ",
                                r"^ok +accentmini:mini +once ", r"^ok +smartalk:smartalk +once ",
                                r"^ssv marks: [0-9]+ FAILED$"]))
CHECKS.append(check("voice table marks CONTROL (the audio rendered ahead returned from its start, must fail)", SSV_MARKS,
                    env={"SSV_MARKS_ESTIMATE": "1", "SSV_MARKS_BREAK": "queue"}, expect_fail=True,
                    fail_marks=[r"^FAIL accentmini:mini +audio ", r"^FAIL smartalk:smartalk +audio ",
                                r"^ok +accentmini:mini +none ", r"^ssv marks: [0-9]+ FAILED$"]))
CHECKS.append(check("voice table marks CONTROL (the unit's own mark inside a word, must fail)", SSV_MARKS,
                    env={"SSV_MARKS_SAME_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL accentmini:mini +audio ", r"^FAIL smartalk:smartalk +audio ",
                                r"^ok +accentmini:sa +once ", r"^ssv marks: [0-9]+ FAILED$"]))
# After a cancel, every voice's next text is only itself (check_cancel_head.py): a long text cut at four points, then a
# short one no longer than after a natural end, plus 300 ms.  Every voice in the table, so a new one is checked the day
# it is added (the kept line, #30, came back in lockstep on several languages: 3-4 s of the cut text, 0.9.5).  Its
# control: the lockstep cancel as it was, the Braille Lite's kept line not released
CANCEL_HEAD = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_cancel_head.py")]
CHECKS.append(check("voice table: after a cancel the next text is only itself, every voice here", CANCEL_HEAD,
                    ok=lambda out: bool(re.search(r"^cancel head: all \d+ voices passed$", out, re.M))))
if os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", "BL2ENG.BNS")):
    CHECKS.append(check("voice table cancel CONTROL (the Braille Lite's kept line not released, must fail)",
                        CANCEL_HEAD, env={"BL_KEPT_LINE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  blazie:blazie +ms after a cut at block .* LEAK",
                                    r"^ok    speakout:speakout ", r"^cancel head: \d+ FAILED$"]))
# Sentence marks alone are not a stall (check_marks_alone.py): "Hi" + 40 lone periods + "there." at rate 0 said whole,
# and the next text after it, on every voice -- a voice that took a run of pauses for a stalled card cut the text
# (the SynPhonix, the Accents: "busy and silent 4 s"), and the Braille Lite releases that echo ^F ran out of patience
# counted from the last speech (0.9.5).  A control per rule
MARKS_ALONE = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_marks_alone.py")]
CHECKS.append(check("voice table: sentence marks alone are not a stall, every voice here", MARKS_ALONE,
                    ok=lambda out: bool(re.search(r"^marks alone: all \d+ voices passed$", out, re.M))))
for _env, _ids, _what in (("SPV_STALL_BREAK", ["synphonix:vest"], "the SynPhonix's stall judged by silence"),
                          ("ACCENT_STALL_BREAK", ["accentmini:mini", "accentmini:sa"], "the Accents' stall judged by silence"),
                          ("BL_PATIENCE_BREAK", ["blazie:blazie"], "the Braille Lite's patience from the last speech")):
    CHECKS.append(check("voice table marks alone CONTROL (%s, must fail)" % _what,
                        MARKS_ALONE + ["--only", ",".join(_ids + ["speakout:speakout"])], env={_env: "1"},
                        expect_fail=True, fail_marks=[r"^FAIL  %s " % i for i in _ids]
                        + [r"^ok    speakout:speakout ", r"^marks alone: %d FAILED$" % len(_ids)]))
if os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "blazie", "spanish", "BL2SPA.BNS")):
    CHECKS.append(check("voice table marks CONTROL (an unmeasured release's marks taken for its own, must fail)",
                        SSV_MARKS, env={"SSV_MARKS_OWN_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL blazie:blazie_es +kind +exact \(wanted estimated\)",
                                    r"^ssv marks: [0-9]+ FAILED$"]))
CHECKS.append(check("bl_voice CONTROL (packing flipped, must fail)", [PY, "voice_equiv.py"],
                    env={"VOICE_EQUIV_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^DIFF ", r"^(?!17 )[0-9]+ of 17 utterances byte-identical to the NVDA driver$"]))
# ... and with "run ahead" on (blv_set_run_ahead, the speech-dispatcher module's SSI263RunAhead): the driver's runAhead
# path, byte for byte, the host running ahead on both sides wherever the driver does (short pauses on); its control
# never turns it on in C, so the C side speaks the lockstep
CHECKS.append(check("bl_voice = the NVDA driver with run ahead, byte for byte", [PY, "voice_equiv.py", "--run-ahead"]))
CHECKS.append(check("bl_voice run ahead CONTROL (never turned on in C, must fail)", [PY, "voice_equiv.py", "--run-ahead"],
                    env={"VOICE_EQUIV_BREAK": "ahead"}, expect_fail=True,
                    fail_marks=[r"^DIFF  en .*run ahead: driver 1, C 0, want 1  'Hello there\.'",
                                r"^DIFF  es .*run ahead: driver 1, C 0, want 1",
                                r"^(?!17 )[0-9]+ of 17 utterances byte-identical to the NVDA driver \(run ahead on\)$"]))
# bl_voice's text path (currencies, clean-up, lines, encoding) against the driver's, on random texts; and its control
CHECKS.append(check("bl_voice text = the driver's, 5000 random texts", [PY, "voice_text_equiv.py", "5000", "1"]))
CHECKS.append(check("bl_voice text CONTROL (no currencies, must fail)", [PY, "voice_text_equiv.py", "2000", "1"],
                    env={"VOICE_TEXT_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^DIFF ", r"^(?!2000 )\d+ of 2000 texts give the unit the same bytes"]))
# Accented letters (Tomi: typing á é ő ú ű ó ü ö said nothing, "tükör" was "t k r"): src/csrc/translit.h runs first
# on every voice's text -- a letter the firmware lacks becomes its base letters ("tukor"), alone its words ("a
# acute"), decomposed input as composed ("a" U+0301 as á); the Spanish unit keeps cp850's own.  translit_test.py:
# the module (test_translit.c), every voice's bytes, the five voices speaking on fresh units (each accented text
# sounds as its ASCII spelling, each utterance complete, ASCII text the same PCM with the pass on and off), and the
# Braille Lite's NVDA driver.  Three layers (Astra, Reply 162): handwritten fixtures own the conversion; no-change
# inputs, pass on against off, hold what it must leave alone; the equivalence checks above against 0.7.0's drivers
# are current-preprocessing / frozen-downstream equivalence (translit_ref.py).  Each control turns the pass off
# (TRANSLIT_BREAK=1, 0.7's path) or makes no unit ever done, and must fail as that.
CHECKS.append(check("accented letters: translit.h (C), the table, alone and in a word, case",
                    [PY, "translit_test.py", "module"]))
CHECKS.append(check("accented letters: translit.h CONTROL (the pass off, must fail)", [PY, "translit_test.py", "module"],
                    env={"TRANSLIT_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r'^FAIL lone: "\\xc3\\xa1" -> "\\xc3\\xa1", not "a acute"$',
                                r'^FAIL in a word: "t\\xc3\\xbck\\xc3\\xb6r" -> "t\\xc3\\xbck\\xc3\\xb6r", not "tukor"$',
                                r'^ok   cp850 known: "\\xc3\\xa1" -> "\\xc3\\xa1"$',
                                r"^ok   ascii: all 128 characters pass unchanged",
                                r'^FAIL decomposed, lone: "a\\xcc\\x81" -> "a\\xcc\\x81", not "a acute"$',
                                r'^FAIL several marks: "au\\xcc\\x88\\xcc\\x81to" -> ',
                                r'^ok   unattached, after a space: ',
                                r"^translit: \d+ of 91 FAILED \(TRANSLIT_BREAK=1: the pass is off\)$"]))
# the typeset ligatures as their letters, the zero-width characters dropped (#66: each became a space, "o ce",
# a word split); its control passes them on as they were
CHECKS.append(check("accented letters: translit.h CONTROL (ligatures and zero-width as before, must fail)",
                    [PY, "translit_test.py", "module"], env={"TRANSLIT_BREAK": "2"}, expect_fail=True,
                    fail_marks=[r'^FAIL ligatures: "o\\xef\\xac\\x83ce" -> ', r'^FAIL zero width: "exam',
                                r'^ok   lone: "\\xc3\\xa1" -> "a acute"$', r"^translit: 8 of 91 FAILED$"]))
CHECKS.append(check("accented letters: the bytes every voice sends", [PY, "translit_test.py", "bytes"]))
CHECKS.append(check("accented letters: bytes CONTROL (the pass off, must fail)", [PY, "translit_test.py", "bytes"],
                    env={"TRANSLIT_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^ +'\\xe1' -> b'', not b'a acute\\r\\x06\\r\\x06'$",
                                r"^ +'t\\xfck\\xf6r' -> b't k r\\r\\x06\\r\\x06', not b'tukor\\r\\x06\\r\\x06'$",
                                r"^ +'\\u0151' -> b'', not b'o double acute\\r\\x06\\r\\x06'$",
                                r"^ +'\\xe1' -> b'\\xe1\\r', not b'a acute\\r'$",
                                r"^ +'man\\u0303ana' -> b'man ana\\r\\x06\\r\\x06', not b'ma\\xa4ana\\r\\x06\\r\\x06'$",
                                r"^ +'au\\u0308\\u0301to' -> b'au to\\r\\x06\\r\\x06', not b'auto\\r\\x06\\r\\x06'$",
                                r"^FAIL blazie_es bytes ", r"^ok   sa +same +14 of 14 inputs",
                                r"^translit bytes: 5 of 10 FAILED"]))
_FW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware")
if all(os.path.isfile(os.path.join(_FW, *p.split("/"))) for p in (
        "blazie/BL2ENG.BNS", "blazie/spanish/BL2SPA.BNS", "gw-micro-speakout/SPEAKOUT.HEX",
        "aicom-accent-mini/SPKEMS.DVC", "aicom-accent-sa/u2.BIN")):
    CHECKS.append(check("accented letters: the five voices speak them", [PY, "translit_test.py", "voices"]))
    CHECKS.append(check("accented letters: voices CONTROL (the pass off, must fail)", [PY, "translit_test.py", "voices"],
                        env={"TRANSLIT_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL blazie +audio +'\\xe1' alone: 0\.00 s, 0 loud samples$",
                                    r"^FAIL speakout +audio +'\\xe1' alone: 0\.00 s, 0 loud samples$",
                                    r"^FAIL blazie +audio +'t\\xfck\\xf6r' is not 0\.7's \"t k r\"",
                                    r"^FAIL sa +audio +'\\u0151' sounds as 'o double acute'",
                                    r"^ok   sa +ascii +8 of 8 ASCII texts give the same PCM",
                                    r"^translit voices: \d+ of 38 FAILED \(TRANSLIT_BREAK=1"]))
    # completion owned (Astra, Reply 162): every unit's render made never to say done, its audio still coming --
    # each utterance must be rejected as never done, not taken as audio
    CHECKS.append(check("accented letters: voices CONTROL (never done, must fail)", [PY, "translit_test.py", "voices"],
                        env={"TRANSLIT_TEST_NEVER_DONE": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL %s +audio +'\\xe1': never done after 1000 blocks \(0\.[1-9]\d s of audio "
                                    r"so far\)$" % v for v in ("blazie", "blazie_es", "speakout", "mini", "sa")]
                        + [r"^translit voices: 5 of 5 FAILED \(TRANSLIT_TEST_NEVER_DONE=1: no unit ever done\)$"]))
CHECKS.append(check("accented letters: the Braille Lite's NVDA driver", [PY, "translit_test.py", "driver"]))
CHECKS.append(check("accented letters: driver CONTROL (the pass off, must fail)", [PY, "translit_test.py", "driver"],
                    env={"TRANSLIT_BREAK": "1"}, expect_fail=True,
                    # (an utterance with no audio now ends with the one silent sample that starts the player's
                    # stream, ssi263_feed.py, #32: "1 samples" here is nothing heard)
                    fail_marks=[r"^FAIL blazie +driver +'\\xe1': the unit was sent \[\], [01] samples of audio",
                                r"^FAIL blazie +driver +'t\\xfck\\xf6r': the unit was sent \['t k r'\]",
                                r"^ok   blazie +driver +'Hello there\.'",
                                r"^ok   blazie_es driver +'\\xf1': the unit was sent \['\\xf1'\]",
                                r"^FAIL blazie_es driver +'\\u0151': the unit was sent \[\]",
                                r"^translit driver: \d+ of 10 FAILED \(TRANSLIT_BREAK=1"]))
# other currencies than the dollar reach every unit as words (a listener: "£2.63" was read "2.63")
# a number written with leading zeros said digit by digit, the zeros said (#65, Tomi): the Python number words and the
# C ones (bl_numbers: numwords.c, numwords_es.c); the control builds the integer, as they did
# the C core compiles with each optional engine left out (bl_fopen.h once sat behind SO_HAVE_SOUNDINGBOARD and
# SSV_HAVE_SMARTALK: the standalone Speak-Out build broke); the control empties the header, as a guarded include does
OPTIONAL = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_optional_engines.py")
CHECKS.append(check("C core: compiles with the optional engines left out", [PY, OPTIONAL]))
CHECKS.append(check("C core: optional engines CONTROL (bl_fopen.h emptied, must fail)", [PY, OPTIONAL],
                    env={"OPTIONAL_ENGINES_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL voices\.c +minimal ", r"^FAIL speakout/so_voice\.c +minimal ",
                                r"^optional engines: 4 FAILED$"]))
# currency amounts of thousands of digits said, not dropped with Python's int() limit (Panthera's audit, P28's
# variant); the control is int() again
CHECKS.append(check("number words: currency amounts past 4300 digits", [PY, "currency_long.py"]))
CHECKS.append(check("number words: currency amounts CONTROL (int(), as it was, must fail)", [PY, "currency_long.py"],
                    env={"NUMWORDS_CURRENCY_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL .* ValueError: Exceeds the limit", r"^ok .*'5 euros'", r"^currency long: 4 FAILED$"]))
CHECKS.append(check("number words: leading zeros said, digit by digit (#65)", [PY, "leading_zeros.py"]))
# a number past the scale names (more than 18 digits: a tracking number) said digit by digit; the control: "large
# number", as it was
CHECKS.append(check("number words: past 18 digits, digit by digit (tracking numbers)", [PY, "long_numbers.py"]))
CHECKS.append(check("number words: long numbers CONTROL (large number, as it was, must fail)", [PY, "long_numbers.py"],
                    env={"NUMWORDS_LARGE_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL python en 'tracking ", r"^FAIL c +es '9400111899223397658538'",
                                r"^ok   python en '100' ", r"^long numbers: 6 FAILED$"]))
CHECKS.append(check("number words: leading zeros CONTROL (the integer, as it was, must fail)", [PY, "leading_zeros.py"],
                    env={"NUMWORDS_ZERO_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL python en 'code 047291'", r"^FAIL c +en 'code 047291'", r"^ok   python en '10' ",
                                r"^leading zeros: 12 FAILED$"]))
CHECKS.append(check("currency rule", [PY, "currency_test.py", "rules"]))
for w in ("blazie", "speakout", "accent"):
    CHECKS.append(check("currency %s: the unit is sent pounds and pence" % w, [PY, "currency_test.py", w]))
# (on the Braille Lite: its driver's front end is still Python; since 0.7.5 the Speak-Out's and the Accents' are C, their
# rule held to 0.7.0's Python one by so_voice_text_equiv.py, am_voice_equiv.py and native_driver_equiv.py)
CHECKS.append(check("currency CONTROL (rule off, must fail)", [PY, "currency_test.py", "blazie"],
                    env={"CURRENCY_OFF": "1"}, expect_fail=True,
                    fail_marks=[r"^blazie: the unit was sent .*: FAILED$"]))
CHECKS.append(check("idle channel table (bl_idle_table.h = blazie_idle.py)",
                    [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie", "gen_idle.py"),
                     "--check"]))
CHECKS.append(check("cp850 table", [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie",
                                                     "gen_cp850.py"), "--check"]))
CHECKS.append(check("cp864 Arabic table (bl_cp864ar.h = gen_cp864ar.py)",
                    [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie", "gen_cp864ar.py"),
                     "--check"]))
# the Braille Lite release table (bl_languages.txt -> bl_languages_table.h): the header current, the library's list the
# text file's, and each release whose firmware is here making its listed state by its row's recipe; the control
# answers every setup with n, so every state must differ
BL_SRC = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "blazie")
CHECKS.append(check("release table (bl_languages_table.h = bl_languages.txt)",
                    [PY, os.path.join(BL_SRC, "gen_languages.py"), "--check"]))
if os.path.isfile(os.path.join(os.path.dirname(HERE), "dist", "blazie-lib", "x64", "bl.dll")):
    CHECKS.append(check("releases: each one's state by its row's recipe", [PY, os.path.join(BL_SRC, "test_releases.py")]))
    CHECKS.append(check("releases CONTROL (every setup answered n, must fail)",
                        [PY, os.path.join(BL_SRC, "test_releases.py")], env={"SSI263_RELEASES_TEST_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^FAIL bl2_en_2003_06: its state", r"^releases: \d+ FAILED$"]))
    # the voice on the releases only the emulator had: each one's own boot keys and echo (bl_voice.c), a sentence said
    # and done; the controls boot them all with the shipped voices' fast keys (the slower firmwares fall silent) and
    # ignore the echo (the units that never echo take the timeout path)
    CHECKS.append(check("release voices: each new release speaks through the voice",
                        [PY, os.path.join(BL_SRC, "test_release_voices.py")]))
    CHECKS.append(check("release voices CONTROL (the fast boot keys everywhere, must fail)",
                        [PY, os.path.join(BL_SRC, "test_release_voices.py")],
                        env={"SSI263_RELEASE_VOICES_BREAK": "fast"}, expect_fail=True,
                        fail_marks=[r"^FAIL bl2_cs_1999_07: speaks: 0\.0 s", r"^ok +bl2_hu_1999_07: speaks",
                                    r"^release voices: \d+ FAILED$"]))
    CHECKS.append(check("release voices CONTROL (the echo ignored, must fail)",
                        [PY, os.path.join(BL_SRC, "test_release_voices.py")],
                        env={"SSI263_RELEASE_VOICES_BREAK": "echo"}, expect_fail=True,
                        fail_marks=[r"^FAIL bl2_hu_1999_07: speaks: .* done at [4-9]", r"^ok +bl2_da_1999_11: speaks",
                                    r"^release voices: \d+ FAILED$"]))
    # 0.8.5: a unit that never echoes is done when its firmware is (bl_host.c no_echo_finished); the control leaves
    # that out, so each is done a second after its last sound again (the pause between NVDA's chunks Tomi heard)
    CHECKS.append(check("release voices CONTROL (a non-echoing unit's own end left out, must fail)",
                        [PY, os.path.join(BL_SRC, "test_release_voices.py")],
                        env={"SSI263_RELEASE_VOICES_BREAK": "slow"}, expect_fail=True,
                        fail_marks=[r"^FAIL bl2_hu_1999_07: speaks: .* (0\.9|1\.\d)\d s after its last sound",
                                    r"^ok +bl2_da_1999_11: speaks", r"^release voices: \d+ FAILED$"]))
    # ... and never EARLY: past each first done the same unit runs on 1.5 s and must not speak again (test_no_echo_end;
    # Astra, Reply 248); its control takes done 0.8 s into a sentence, and the speech after it is caught
    CHECKS.append(check("no-echo end: every done final (the units that never echo)",
                        [PY, os.path.join(BL_SRC, "test_no_echo_end.py")]))
    CHECKS.append(check("no-echo end CONTROL (done taken early, must fail)",
                        [PY, os.path.join(BL_SRC, "test_no_echo_end.py")],
                        env={"SSI263_NO_ECHO_END_BREAK": "early"}, expect_fail=True,
                        fail_marks=[r"^FAIL \S+, 1 .*: done at 0\.80 s, then \d+ spoken phonemes",
                                    r"^no-echo end: 1 FAILED$"]))
    # the units' own accented letters (bl_voice.c's pages and folds): fifteen languages, every letter in both cases,
    # each its byte and exactly the unit's phonemes for it; the control sends what the voices did before (Hungarian
    # o double acute an o; the Slovak o circumflex, the Polish Z dot, French A grave and Italian E grave capitals silent)
    # the trillion guard (bl_numbers.c bl_trillions): its text, the Hungarian unit no longer saying its billion word
    # twice for 1,001,000,000,000, and voices.c giving it to the folding Hungarian voice and not the Russian; the
    # control leaves every number as it is
    CHECKS.append(check("trillions: a folding unit's long numbers a digit at a time",
                        [PY, os.path.join(BL_SRC, "test_trillions.py")]))
    CHECKS.append(check("trillions CONTROL (every number left as it is, must fail)",
                        [PY, os.path.join(BL_SRC, "test_trillions.py")], env={"SSI263_TRILLIONS_BREAK": "1"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL text +'1001000000000' -> '1001000000000'",
                                    r"^FAIL unit +the Hungarian unit's billion word .* said 2 times",
                                    r"^FAIL voice +bl2_hu_1999_07, number processing on: NOT as the digits",
                                    r"^ok +voice +bl2_ru_1998_12 \(reads trillions\)", r"^trillions: 8 FAILED$"]))
    # the comma guard (bl_voice.c detach_commas; bl_languages.txt's commas = repeat): the Spanish unit, whose own
    # reader says digits again and more each time around two commas at digits, says such texts the same length
    # three times running, the number words off and on; the control leaves the commas as they are
    CHECKS.append(check("commas: the Spanish unit's lists of numbers, the same every time",
                        [PY, os.path.join(BL_SRC, "test_commas.py")]))
    CHECKS.append(check("commas CONTROL (the commas left as they are, must fail)",
                        [PY, os.path.join(BL_SRC, "test_commas.py")], env={"SSI263_COMMAS_BREAK": "1"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL text +'1, 2, 3' -> '1, 2, 3'",
                                    r"^FAIL unit +'1, 2, 3, 4, 5, 6' with the number words off: 6\.\d+, 10\.\d+ s",
                                    r"^ok +table ", r"^commas: 2 FAILED$"]))
    # the symbol guard (bl_voice.c drop_symbols; bl_languages.txt's symbols, #68): the Spanish unit, which names
    # "(" "-" "%" ... whatever its speech menu says, says "alpha (beta) gamma" with the phonemes of "alpha beta gamma",
    # and "$5" still with its dollar; the control leaves the symbols as they are
    CHECKS.append(check("symbols: the Spanish unit names no symbol NVDA leaves (#68)",
                        [PY, os.path.join(BL_SRC, "test_symbols.py")]))
    CHECKS.append(check("symbols CONTROL (the symbols left as they are, must fail)",
                        [PY, os.path.join(BL_SRC, "test_symbols.py")], env={"SSI263_SYMBOLS_BREAK": "1"},
                        expect_fail=True,
                        fail_marks=[r"^FAIL text +'\(hola\)' -> '\(hola\)'",
                                    r"^FAIL unit +'alpha \(beta\) gamma' \d+ phonemes, 'alpha beta gamma' \d+",
                                    r"^ok +table ", r"^symbols: 2 FAILED$"]))
    CHECKS.append(check("unit letters: each unit says its accented letters",
                        [PY, os.path.join(BL_SRC, "test_unit_letters.py")]))
    CHECKS.append(check("unit letters CONTROL (the encodings before, must fail)",
                        [PY, os.path.join(BL_SRC, "test_unit_letters.py")], env={"SSI263_LETTERS_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^FAIL letter +bl2_hu_1999_07 U\+0151: B PA O PA T PA",
                                                      r"^FAIL letter +bns2_sk U\+00F4: S PA UH3 PA S PA UH3 PA \(",
                                                      r"^FAIL letter +bl2_pl_1998_12 U\+017B: S PA AH1 PA S PA AH1 PA \(",
                                                      r"^FAIL letter +bl2_fr_fre_1999_07 U\+00C0: S PA AH1 PA S PA",
                                                      r"^FAIL letter +bl2_it_2000_09 U\+00C8: S PA AH1 PA S PA AH1 PA \(",
                                                      r"^FAIL letter +bl2_ar_ae_1998_12 U\+0628: EH PA K PA S PA EH PA K",
                                                      r"^FAIL word +bl2_ar_ae_1998_12 ",
                                                      r"^unit letters: \d+ FAILED$"]))
    # double speed (issue #15): the firmware's own switch runs the CPU at twice the base PHI when the emulator allows
    # it; letters answered faster, speech at its pace; the control never allows it (the switch changes nothing)
    CHECKS.append(check("double speed: the firmware's switch runs the CPU twice as fast",
                        [PY, os.path.join(BL_SRC, "test_double_speed.py")]))
    CHECKS.append(check("double speed CONTROL (never allowed, must fail)",
                        [PY, os.path.join(BL_SRC, "test_double_speed.py")], env={"SSI263_DOUBLE_SPEED_BREAK": "1"},
                        expect_fail=True, fail_marks=[r"^FAIL faster ", r"^double speed: \d+ FAILED$"]))
    # the SSI-263's latch race (bl_board.h BL_LATCH_RACE_US): the firmware's speech untouched at double speed; BASIC's
    # tones caught there (when firmware/blazie/games/ has Blazie's run.bns), none at the base clock; no speech-parameter
    # answer left holding a vowel (issue #25).  Its controls: the latch below the closest writes, nothing caught, the
    # tones check must fail; every gap under 2.15 us caught, as before issue #25, the params check must fail
    CHECKS.append(check("latch race: BASIC's tones at double speed, speech untouched",
                        [PY, os.path.join(BL_SRC, "test_latch_race.py")]))
    if os.path.isfile(os.path.join(FW_BLAZIE, "BL2ENG.BNS")):
        CHECKS.append(check("latch race CONTROL (gaps up to 2.15 us caught, a held vowel, must fail)",
                            [PY, os.path.join(BL_SRC, "test_latch_race.py")], env={"SSI263_LATCH_RACE_BREAK": "wide"},
                            expect_fail=True, fail_marks=[r"^ok +speech ", r"^FAIL params +Braille Lite 2000 ",
                                                          r"^latch race: \d+ FAILED$"]))
    if os.path.isfile(os.path.join(FW_BLAZIE, "games", "run.bns")):
        CHECKS.append(check("latch race CONTROL (the latch below the closest writes, must fail)",
                            [PY, os.path.join(BL_SRC, "test_latch_race.py")], env={"SSI263_LATCH_RACE_BREAK": "1"},
                            expect_fail=True, fail_marks=[r"^ok +speech ", r"^FAIL tones ", r"^latch race: 1 FAILED$"]))
        # the edges every 1.90 us, the candidate Tomi heard tear (2026-10-24): the tones check must fail
        CHECKS.append(check("latch race CONTROL (1.90 us edges, the tearing, must fail)",
                            [PY, os.path.join(BL_SRC, "test_latch_race.py")], env={"SSI263_LATCH_RACE_BREAK": "edges190"},
                            expect_fail=True, fail_marks=[r"^ok +params +Braille Lite 2000 ", r"^FAIL tones ",
                                                          r"^latch race: 1 FAILED$"]))
    CHECKS.append(check("releases CONTROL (a release with no voice handed out as English, must fail)",
                        [PY, os.path.join(BL_SRC, "test_releases.py")], env={"SSI263_RELEASES_TEST_BREAK": "voice"},
                        expect_fail=True, fail_marks=[r"^FAIL no voice offered", r"^releases: 1 FAILED$"]))
# the hard G (0.7.6, params hold_release; Astra, Replies 146-150): watched in the chip's own state at every output sample,
# Python and C, on scripted firmware-like sessions and the live Braille Lite -- an HVC after K/KV opens half a frame before
# its end into an open phoneme, on its own stored voice with no noise, and stays shut before D, PA, a pause or a late
# answer.  Each control must fail as named: off = the 0.7.5 suppression restored (the switch); noise = the gate opening
# on the K's noise with the voice off (Reply 146's sustained-noise adversary); click = open 1 ms, then shut; early =
# opening a whole frame ahead
HARD_G = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_hard_g.py")
CHECKS.append(check("hard G: HVC after K opens into an open phoneme (chip state; Python, C, live unit)", [PY, HARD_G]))
for brk, marks in (
        ("off", [r"^FAIL  py   K HVC EH S \(guess\) +0 of 1 HVCs opened, want 1$",
                 r"^FAIL  C    K HVC EH S \(guess\) +0 of 1 HVCs opened, want 1$",
                 r"^FAIL  live guess +0 of 1 HVCs opened, want 1$", r"^ok    py   K HVC D \(big dog\) +stayed shut$",
                 r"^hard G: 19 FAILED$"]),
        ("noise", [r"^FAIL  py   K HVC EH S \(guess\) .*the voice is off while the gate is open.*noise while the gate is open",
                   r"^FAIL  live guess .*noise while the gate is open", r"^ok    py   K HVC D \(big dog\) +stayed shut$",
                   r"^hard G: 13 FAILED$"]),
        ("click", [r"^FAIL  py   K HVC EH S \(guess\) .*the gate shut again before HVC's end",
                   r"^FAIL  live guess .*the gate shut again before HVC's end", r"^hard G: 13 FAILED$"]),
        ("early", [r"^FAIL  C    K HVC EH S \(guess\) +HVC at [\d.]+ s opened 24\.\d\d ms before its end, want 12\.29 ms$",
                   r"^FAIL  live guess +HVC at [\d.]+ s opened 20\.\d\d ms before its end, want 10\.24 ms$",
                   r"^hard G: 19 FAILED$"])):
    CHECKS.append(check("hard G CONTROL (%s, must fail)" % brk, [PY, HARD_G], env={"HARD_G_BREAK": brk},
                        expect_fail=True, fail_marks=marks))
# the BASIC tones (0.8, params mode1_rate15_formants; Astra, Replies 177-179; Tomi's ear on CHIME and Pinball): in mode 1
# at rate 15 a note starts at M's tract at once, and PA holds the tract until the VA and FA latches are zero, then slews to
# its own (v0.18 pa_slew; Astra, Replies 202-203) -- chip state at every output sample, the 3-10 kHz sound and the
# 1.2-3 kHz ring after the latches' zero, Python and C, chunks, skip, and the inactive modes and rates.  Each control must
# fail for its own reason: slew = 0.7's glide into M (the starts); immediate = preview C's retune into PA while M is
# still sounding (the note-end click); pa_wait = v0.17's retune at once at the latches' zero (Pinball's faint click)
# the volume (v0.19, params amp_steps 'smooth'; Tomi's ear on the Accent's ticking): the R3 amplitude reaches the output
# as its slew -- a reload from 9 to 12 rises smoothly, Python and C, and a held amplitude renders as v0.18.  The control
# puts back v0.18's whole-code steps: the ramp must fail in both engines
AMP_STEPS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_amp_steps.py")
AMP_ZERO = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_amp_zero.py")
CHECKS.append(check("zero amplitude: silent voiced and noise primes (Python, C)", [PY, AMP_ZERO]))
CHECKS.append(check("zero amplitude CONTROL (old slew, must fail)", [PY, AMP_ZERO],
                    env={"AMP_ZERO_BREAK": "slew"}, expect_fail=True,
                    fail_marks=[r"^FAIL ZERO Python E:", r"^FAIL ZERO C OU:", r"^FAIL ZERO C S:"]))
CHECKS.append(check("zero amplitude: writes without loads unchanged", [PY, AMP_ZERO, "--scope"]))
CHECKS.append(check("zero amplitude scope CONTROL (unwanted reload, must fail)", [PY, AMP_ZERO, "--scope"],
                    env={"AMP_ZERO_BREAK": "reload"}, expect_fail=True,
                    fail_marks=[r"^FAIL SCOPE Python AH:", r"^FAIL SCOPE C OU:", r"^FAIL SCOPE C S:"]))
CHECKS.append(check("volume: the amplitude's slew, not whole-code steps (Python, C)", [PY, AMP_STEPS]))
CHECKS.append(check("volume CONTROL (v0.18's whole-code steps, must fail)", [PY, AMP_STEPS],
                    env={"AMP_STEPS_BREAK": "code"}, expect_fail=True,
                    fail_marks=[r"^FAIL  RAMP py: the volume rises smoothly", r"^FAIL  RAMP C: the volume rises smoothly",
                                r"^ok    HELD C: one amplitude, smooth = code", r"^amp steps: 2 FAILED$"]))
# the glide law (v0.20, params glide_field_mult = 8/(8-G); measured on Tomi's chip, letter 206, Astra Reply 208): every
# field's mode-3 glide rate in the chip's state, Python and C.  The control puts back v0.19's table: fields 1-7 fail
GLIDE_LAW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_glide_law.py")
CHECKS.append(check("glide law: one count per 16 (8 - G)(16 - R) XCK cycles, every field (Python, C)", [PY, GLIDE_LAW]))
CHECKS.append(check("glide law CONTROL (v0.19's table, must fail)", [PY, GLIDE_LAW], env={"GLIDE_LAW_BREAK": "v019"},
                    expect_fail=True, fail_marks=[r"^ok    LAW py field 0 down", r"^FAIL  LAW C field 7 up ",
                                                  r"^glide law: 28 FAILED$"]))
# F4 on its own capacitor bank (v0.21, params f4_tuning 'code'; the SC-02 prototype as Henri Asseily read it, issue 31;
# predicted on 24 held phonemes of the real chip before scoring; Tomi's ear on DEV words and sentences): the voice
# path's F4 is the law at the latched F3 code, retuned with F3 through a transition and through PA, Python and C.  The
# control puts back v0.20's fixed F4: the law and the following fail in both engines
F4_LAW = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_f4_law.py")
CHECKS.append(check("F4: tuned by the F3 code on its own bank, retuned with F3 (Python, C)", [PY, F4_LAW]))
CHECKS.append(check("F4 CONTROL (v0.20's fixed F4, must fail)", [PY, F4_LAW], env={"F4_LAW_BREAK": "fixed"},
                    expect_fail=True, fail_marks=[r"^FAIL  LAW py R ", r"^FAIL  FOLLOWS C through PA",
                                                  r"^ok    PARITY: Python = C", r"^F4 law: 14 FAILED$"]))
TONES = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_tone_tract.py")
CHECKS.append(check("BASIC tones: clean note starts and ends in mode 1 at rate 15 (chip state and sound; Python, C)",
                    [PY, TONES]))
for brk, marks in (
        ("slew", [r"^FAIL  C  R1=D1 R4=F8 phase  0/32 +start: the tract slewed into M .*start: \+\d+\.\d dB of 3-10 kHz",
                  r"^FAIL  py R1=D1 R4=F8 phase  5/32 +start: the tract slewed into M .*start: \+\d+\.\d dB of 3-10 kHz",
                  r"^FAIL  skip C 12 ms \(after it\) .*the next note slewed after the skip", r"^BASIC tones: 30 FAILED$"]),
        # v0.17's pa_wait: held, then retuned AT ONCE at the latches' zero, the filters still ringing -- the faint
        # click at the Pinball lesson's right-side note ends (Tomi), a ring the 3-10 kHz tail check misses
        ("pa_wait", [r"^FAIL  C  R1=D1 R4=F8 phase  0/32 +PA: the tract jumped [\d.]+ ms after the latches' zero",
                     r"^FAIL  C  R1=E8 R4=F9 phase 11/32 +ring: -?\d+\.\d dB of 1\.2-3 kHz after the latches' zero",
                     r"^FAIL  py R1=D1 R4=F8 phase  5/32 +PA: the tract jumped",
                     r"^FAIL  rate 14 -> 15 inside PA C +after the change to rate 15: the tract jumped",
                     r"^BASIC tones: 20 FAILED$"]),
        ("immediate", [r"^FAIL  C  R1=D1 R4=F8 phase  0/32 +PA: the tract retuned [\d.]+ ms after PA's load with the VA "
                       r"latch at 10; tail: \+\d+\.\d dB of 3-10 kHz",
                       r"^FAIL  py R1=D1 R4=F8 phase  5/32 +PA: the tract retuned .*tail: \+\d+\.\d dB of 3-10 kHz",
                       r"^FAIL  skip C 1 ms \(before the latch crossing\) F1 7\.00 after the skip, the rule says 0",
                       r"^FAIL  noise -> PA C \(S: VA 0, FA 15\) +the tract moved [\d.]+ ms after PA's load with the "
                       r"latches at VA 0 FA 15$",
                       r"^BASIC tones: 28 FAILED$"])):
    CHECKS.append(check("BASIC tones CONTROL (%s, must fail)" % brk, [PY, TONES], env={"TONE_TRACT_BREAK": brk},
                        expect_fail=True, fail_marks=marks))
# Automated Functions' SmarTalk (src/csrc/smartalk): S_TALK.EXE 1.21 on MAME's 8086 and the box on LPT1 -- its host in
# C (st_host.c) = the Python reference (src/hosts/smartalk.py), write for write, the control running the reference's
# chip 1 % fast; and the voice (voices.c smartalk:smartalk, st_voice.h) through the table and the NVDA binding: each
# setting on the chip, the settings kept across a cancel, a long text in parts, the text path -- its control pins the
# tone, which only the tone check may then fail.  The software is a local copy (firmware/automated-functions-smartalk)
# the Mockingboards after a cancel (Tomi: pops and a repeated piece at the head, quickly tabbing): the next text starts
# as one said again after its end does, within 40 ms and like it; the control leaves the tract as the last text left
# it (mb_voice.c rest)
MB_CANCEL = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_mb_cancel.py")]
CHECKS.append(check("Mockingboard: a start after a cancel as a fresh one's (both versions)", MB_CANCEL))
CHECKS.append(check("Mockingboard after a cancel CONTROL (the tract left as cut, must fail)", MB_CANCEL,
                    env={"MB_CANCEL_REST_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL  mockingboard-tts-1\.1\.bin cut at 0\.12 s: onset 1\.\d ms",
                                r"^FAIL  mockingboard-tts-early\.bin cut at 0\.20 s: onset 0\.0 ms",
                                r"^mb cancel: 8 FAILED$"]))
# ... and every part of a longer utterance starts from a tract at rest too (#75: only the first did; the others began
# with the pop and the old phoneme): one utterance in two parts = the two said apart, sample for sample
MB_PARTS = [PY, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_mb_parts.py")]
CHECKS.append(check("Mockingboard: each part of an utterance starts as an utterance does (both versions, #75)", MB_PARTS))
CHECKS.append(check("Mockingboard parts CONTROL (no rest between parts, must fail)", MB_PARTS,
                    env={"MB_PART_REST_BREAK": "1"}, expect_fail=True,
                    fail_marks=[r"^FAIL  mockingboard-tts-1\.1\.bin: .*first different at sample \d+ \(the second part",
                                r"^FAIL  mockingboard-tts-early\.bin: ", r"^mb parts: 2 FAILED$"]))
ST_EXE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "firmware", "automated-functions-smartalk", "S_TALK.EXE")
if os.path.isfile(ST_EXE):
    ST_HOST = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_st_host.py")
    ST_VOICE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "check_st_voice.py")
    CHECKS.append(check("SmarTalk host in C = smartalk.py, write for write", [PY, ST_HOST]))
    CHECKS.append(check("SmarTalk host CONTROL (the reference's chip 1 % fast, must fail)", [PY, ST_HOST],
                        env={"ST_HOST_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  every chip write: ", r"^st host: 1 FAILED$"]))
    CHECKS.append(check("SmarTalk voice: settings, cancel, parts, text (voice API and binding)", [PY, ST_VOICE]))
    CHECKS.append(check("SmarTalk voice CONTROL (the tone pinned to A, must fail)", [PY, ST_VOICE],
                        env={"ST_VOICE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  tone: A lower, Z higher than I ", r"^ok    volume: the gain only ",
                                    r"^st voice: 1 FAILED$"]))
    # the bank's last slot never let go (the SmarTalk's unit once sat past the bank's end): a boot change keeps it
    CHECKS.append(check("SmarTalk voice CONTROL (the bank's last slot kept on a boot change, must fail)", [PY, ST_VOICE],
                        env={"SSV_BANK_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  a bank's unit made again on a boot change ",
                                    r"^ok    speaks through the table ", r"^st voice: 1 FAILED$"]))
    # the rate's old mapping (50 = the TSR's ESC >5, not its power-up speed): a rate moved back to 50 is faster than a
    # fresh unit's (st_voice.c DEF_RATE), and only that check fails
    CHECKS.append(check("SmarTalk voice CONTROL (the rate's old mapping, 50 = ESC >5, must fail)", [PY, ST_VOICE],
                        env={"ST_RATE_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  rate back at 50: a fresh unit's speed ",
                                    r"^ok    rate: 0 slower, 100 faster ", r"^st voice: 1 FAILED$"]))
    # the contractions left as they are (a listener: "Don't is dontee"; st_voice.c contractions()): the TSR spells
    # the rest after the apostrophe, and only the contraction checks fail
    CHECKS.append(check("SmarTalk voice CONTROL (the contractions as they are, must fail)", [PY, ST_VOICE],
                        env={"ST_TEXT_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r'^FAIL  said as: don\'t +"don\'t"$', r"^FAIL  said as: I'm ",
                                    r"^FAIL  don't: said as one word, no letter T ", r"^ok    said as: rock 'n roll ",
                                    r"^st voice: 6 FAILED$"]))
    # "$.00" said as "0 dollars", and a percent right after it at the text's start read in bounds (#80): the control
    # drops it and looks back unguarded, as it was
    CHECKS.append(check("SmarTalk voice CONTROL ($.00 dropped, must fail)", [PY, ST_VOICE],
                        env={"ST_DOLLAR_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^FAIL  said as: \$\.00 +''$", r"^FAIL  said as: \$\.00% +'percent'$",
                                    r"^ok    said as: \$2\.63 ", r"^st voice: 2 FAILED$"]))
    # the pitch snap at an utterance's start disarmed: the phrase start, the capital and a new pitch setting must
    # fail, the glides inside the phrase still pass
    CHECKS.append(check("SmarTalk voice CONTROL (no pitch snap, must fail)", [PY, ST_VOICE],
                        env={"ST_VOICE_BREAK": "snap"}, expect_fail=True,
                        fail_marks=[r"^FAIL  a phrase starts on its own pitch ",
                                    r"^FAIL  a capital's pitch lands on its letter ",
                                    r"^FAIL  a new pitch setting lands at once ",
                                    r"^ok    the glides inside the phrase stay ", r"^st voice: 3 FAILED$"]))
# The Mockingboard (src/csrc/mockingboard, 0.8): Sweet Micro's text-to-speech on Fake6502 and the board -- the 6502
# core's contract (test_m6502_contract.c) with its must-fail controls (cpu/m6502_controls.py), and the host's, the
# voice's and the disk reader's tests with theirs (mockingboard/mb_controls.py: each suite as it is, then each rule
# undone must fail exactly its tests).  The firmware file is a local copy (firmware/sweet-micro-mockingboard, never
# committed); the disk images come from MOCKINGBOARD_DISKS (paths.local).
REPO = os.path.dirname(os.path.dirname(HERE))
MB_FW = os.path.join(REPO, "firmware", "sweet-micro-mockingboard")
if os.path.isfile(os.path.join(MB_FW, "mockingboard-tts-1.1.bin")):
    sys.path.insert(0, REPO)
    from tools import repo_paths      # noqa: E402
    MB_DISKS = repo_paths.lookup("MOCKINGBOARD_DISKS") or ""
    # the 1.1 toolkit, another Mockingboard disk the importer refuses (disk 2: the early program with other rules),
    # and disk 1 (the early text-to-speech)
    MB_DSK = [os.path.join(MB_DISKS, n) for n in ("Sweet Micro Systems Mockingboard Developers toolkit 1984.dsk",
                                                   "Mockingboard_Disk2_Snd-Speech_Dev.dsk", "mockingboard1.dsk")]
    have_dsk = all(os.path.isfile(p) for p in MB_DSK)
    CHECKS.append(check("6502 core (Fake6502): contract and its controls",
                        [PY, os.path.join(REPO, "src", "csrc", "cpu", "m6502_controls.py")],
                        ok=lambda out: bool(re.search(r"^controls: all as expected$", out, re.M))))
    CHECKS.append(check("Mockingboard: host, voice%s tests and their controls" % (", disk" if have_dsk else ""),
                        [PY, os.path.join(REPO, "src", "csrc", "mockingboard", "mb_controls.py"), MB_FW]
                        + (MB_DSK if have_dsk else []),
                        ok=lambda out, d=have_dsk: bool(re.search(r"^controls: all as expected$", out, re.M))
                        and (not d or bool(re.search(r"^ok +dsk as it is -> 6 tests", out, re.M)))))
# Speech Systems' Super Voice (1984; src/csrc/supervoice): its own text-to-speech, SUPERTOK, on MAME's 6809 -- the
# host's and the voice's tests with their must-fail controls (supervoice/sv_controls.py: each test as it is, then
# each rule undone must fail exactly its tests).  The program file is a local copy (firmware/speech-systems-super-voice, never committed).
SV_FW = os.path.join(REPO, "firmware", "speech-systems-super-voice")
if os.path.isfile(os.path.join(SV_FW, "SUPERTOK.BIN")):
    CHECKS.append(check("Speech Systems Super Voice (1984): host and voice tests and their controls",
                        [PY, os.path.join(REPO, "src", "csrc", "supervoice", "sv_controls.py"), SV_FW],
                        ok=lambda out: bool(re.search(r"^ok +the host as it is -> 10 tests, failing: none$", out, re.M))
                        and bool(re.search(r"^ok +the voice as it is -> 12 tests, failing: none$", out, re.M))
                        and len(re.findall(r"^ok +undone: ", out, re.M)) == 22
                        and bool(re.search(r"^controls: all as expected$", out, re.M))))
    # the voice in the voice table (supervoice:supertok) and the NVDA binding, and its disk reader (sv_dsk.h): each
    # control fails its own check alone
    SV_VOICE = os.path.join(REPO, "tools", "check_sv_voice.py")
    CHECKS.append(check("Super Voice voice: table, settings, bank, cancel, disk reader", [PY, SV_VOICE]))
    for env_name, value, what, marks in (
            ("SSV_BANK_BREAK", "supervoice", "a bank keeps its unit on a boot change",
             [r"^FAIL  a bank's unit made again on a boot change", r"^ok    a disk image: SUPERTOK.BIN taken",
              r"^sv voice: 1 FAILED$"]),
            ("SV_DSK_BREAK", "track17", "granules read from the directory's track",
             [r"^FAIL  a disk image: SUPERTOK.BIN taken", r"^ok    a bank's unit", r"^sv voice: 1 FAILED$"]),
            ("SV_DSK_BREAK", "last", "the last sector taken whole",
             [r"^FAIL  a disk image: SUPERTOK.BIN taken", r"^ok    the program itself is taken",
              r"^sv voice: 1 FAILED$"])):
        CHECKS.append(check("Super Voice voice CONTROL (%s, must fail)" % what, [PY, SV_VOICE],
                            env={env_name: value}, expect_fail=True, fail_marks=marks))
# Artic's SynPhonix 215 (src/hosts/synphonix.py, the research host): Artic's VEST.COM on MAME's 8086 (pc86.dll) --
# it loads and finds its card, speaks its announcement and a sentence with their golden phonemes, finds the card of a
# copy with another serial, and cuts speech; each control puts one of the host's rules back wrong.  VEST.COM is
# firmware/artic-synphonix's (its serial set to 99999999, under its notice).
SPX_COM = os.path.join(REPO, "firmware", "artic-synphonix", "VEST.COM")
SPX_PC86 = os.path.join(os.path.dirname(HERE), "dist", "blazie-lib", "x64", "pc86.dll")
if os.path.isfile(SPX_COM) and os.path.isfile(SPX_PC86):
    SPX_CHECK = os.path.join(REPO, "tools", "check_synphonix_host.py")
    CHECKS.append(check("SynPhonix host: VEST loads, finds its card, speaks, cuts", [PY, SPX_CHECK],
                        env={"SSI263_PC86_DLL": SPX_PC86}))
    for brk, what, marks in (
            ("key", "a key one serial digit off",
             [r"^FAIL  load: VEST did not load: .*unimplemented OUT 03F2", r"^synphonix host: 5 FAILED$"]),
            ("rotate", "the chip's bytes not rotated back",
             [r"^FAIL  load: card key read at 2E0h, start-up writes R2=F1 ", r"^FAIL  announcement: ",
              r"^FAIL  sentence: ", r"^synphonix host: 5 FAILED$"]),
            ("eoi", "the specific EOI ignored",
             [r"^ok    load: ", r"^FAIL  announcement: ", r"^FAIL  sentence: ", r"^synphonix host: 4 FAILED$"]),
            ("cancel", "a cut by AL=0",
             [r"^ok    sentence: ", r"^FAIL  cancel: ", r"^synphonix host: 1 FAILED$"]),
            ("keycache", "the key made once per process",
             [r"^ok    announcement: ", r"^FAIL  another copy: did not load", r"^synphonix host: 1 FAILED$"])):
        CHECKS.append(check("SynPhonix host CONTROL (%s, must fail)" % what, [PY, SPX_CHECK],
                            env={"SSI263_PC86_DLL": SPX_PC86, "SYNPHONIX_HOST_BREAK": brk}, expect_fail=True,
                            fail_marks=marks))
    # the host in C (src/csrc/synphonix/sp_host.c) = synphonix.py, write for write: boot, sentences, a cancel; the
    # control runs the reference's chip 1 % fast
    SP_HOST = os.path.join(REPO, "tools", "check_sp_host.py")
    CHECKS.append(check("SynPhonix host in C = synphonix.py, write for write", [PY, SP_HOST],
                        env={"SSI263_PC86_DLL": SPX_PC86}))
    CHECKS.append(check("SynPhonix host CONTROL (the reference's chip 1 % fast, must fail)", [PY, SP_HOST],
                        env={"SSI263_PC86_DLL": SPX_PC86, "SP_HOST_BREAK": "1"}, expect_fail=True,
                        fail_marks=[r"^ok    the C host ran: ", r"^FAIL  every chip write: ", r"^sp host: \d FAILED$"]))
    # the voice (synphonix/sp_voice.h) through the voice table and the NVDA binding; each control fails its own checks
    SP_VOICE = os.path.join(REPO, "tools", "check_sp_voice.py")
    CHECKS.append(check("SynPhonix voice: settings, parts, cancel, text (voice API and binding)", [PY, SP_VOICE]))
    for env_name, value, what, marks in (
            ("SPV_PITCH_BREAK", "1", "pitch below 50 as 20h + the step",
             [r"^FAIL  pitch: 0 lower, 100 higher ", r"^ok    rate: ", r"^sp voice: 1 FAILED$"]),
            ("SPV_QUEUE_BREAK", "1", "every part at once",
             [r"^FAIL  a long text: every block short ", r"^ok    a long text in parts, no gap", r"^sp voice: 1 FAILED$"]),
            ("SPV_TEXT_BREAK", "1", "the apostrophes as they are",
             [r"^FAIL  text: a possessive after a C", r"^FAIL  text: a quote mark goes",
              r"^FAIL  Artic's said as Artics", r"^ok    text: contractions kept", r"^sp voice: 3 FAILED$"]),
            ("SSV_BANK_BREAK", "synphonix", "a bank keeps its unit on a boot change",
             [r"^FAIL  a bank's unit made again on a boot change", r"^sp voice: 1 FAILED$"]),
            # the cut left as it was: the next text after a cancel 33-99 ms late, the cut phoneme's fade at its head
            # the fault of spv_speak's own cancel looked at once more: the text said on a fresh unit (the 0.9.5 audit)
            ("SPV_SPEAK_FAULT_BREAK", "1", "a speak's own cancel faulting, the text lost",
             [r"^FAIL  a cancel that faults: the next text said whole ", r"^ok    a cancel: the next text said whole ",
              r"^sp voice: 2 FAILED$"]),
            # a stall judged by the chip's writes, not by silence: sentence marks alone are VEST at work (the 0.9.5 audit)
            ("SPV_STALL_BREAK", "1", "a stall judged by silence",
             [r"^FAIL  sentence marks alone: ", r"^ok    a cancel: the next text said whole ", r"^sp voice: 2 FAILED$"]),
            ("SPV_CUT_BREAK", "1", "the cut not played out",
             [r"^FAIL  a cancel: the next text starts as after an end ", r"^ok    a cancel: the next text said whole ",
              r"^sp voice: 1 FAILED$"])):
        CHECKS.append(check("SynPhonix voice CONTROL (%s, must fail)" % what, [PY, SP_VOICE],
                            env={env_name: value}, expect_fail=True, fail_marks=marks))
GEN_DEFAULTS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "src", "csrc", "gen_chip_defaults.py")
CHECKS.append(check("chip defaults header", [PY, GEN_DEFAULTS, "--check"]))
# and on Python 3.7 (NVDA 2021-2023): the defaults must not depend on the Python version (3.12 changed float sum())
if os.path.isfile(PY37):
    CHECKS.append(check("chip defaults header (Python 3.7, 32-bit)", [PY37, GEN_DEFAULTS, "--check"]))


def judge_control(c, code, out, timed_out):
    """(passed, why) for a must-fail control: it passes only by failing the way it names (check's docstring)."""
    if timed_out:
        return False, "control TIMED OUT"
    if "Traceback (most recent call last)" in out:
        return False, "control CRASHED instead of failing"
    if code not in c["fail_codes"]:
        return False, "control exit %d, not its expected %s" % (code, "/".join(map(str, c["fail_codes"])))
    missing = [m for m in c["fail_marks"] if not re.search(m, out, re.M)]
    if missing:
        return False, "control's own failure not shown (missing %s)" % missing[0]
    return True, ""


# checks at once: about one per physical core.  Several checks start pools of their own as wide as the machine, so
# one per logical core (32 on a 16-core Ryzen, 2026-10-29) ran out of memory and threads: 8 failures, each passing alone
JOBS = int(os.environ.get("SSI263_TEST_JOBS") or max(4, (os.cpu_count() or 8) // 2))


def is_control(c):
    """a must-fail control, or a control judged by its own marks (the mute one: every audio check fails)"""
    return c["expect_fail"] or "CONTROL" in c["name"]


def selected(checks, quick):
    """what a run runs: everything, or (--quick) every check but no control (run_tests_guard.py holds it to that)"""
    brk = os.environ.get("RUN_TESTS_QUICK_BREAK")
    if not quick:
        return list(checks)
    if brk == "keep":                   # the guard's control: quick keeps the controls
        return list(checks)
    out = [c for c in checks if not is_control(c)]
    return out[1:] if brk == "drop" else out    # the guard's control: quick loses a check too


class Listening:
    """The sound watch for a run (tools/sound_watch.py): every program a check starts is listened to, and what was
    heard is the check's.  A check's programs are those of its job (run()), asked afresh at each reading."""

    def __init__(self):
        self.lock = threading.Lock()        # held while a job is asked, so none is asked after it was let go
        self.jobs = {}                      # a running check's job -> the check's name
        self.dings = []                     # (seconds into the run, level, the checks running then)
        self.t0 = time.perf_counter()
        self.watch = sound_watch.Watch(who=self._who, ding=self._ding,
                                       name=lambda pid: hidden_desktop.image_name(pid) or "pid %d" % pid)
        if QUIET_BREAK != "deaf":           # (the control: the listening never started)
            self.watch.start()

    def _who(self):
        with self.lock:
            return dict((pid, name) for job, name in self.jobs.items() for pid in job.pids())

    def _ding(self, level):
        with self.lock:
            self.dings.append((time.perf_counter() - self.t0, level, sorted(self.jobs.values())))

    def add(self, job, name):
        with self.lock:
            self.jobs[job] = name

    def done(self, job, name):
        """the check has ended: ["program (how loud)"] for each of its programs that was heard"""
        if job.pids():                      # something of it still runs: what it plays now is the check's too
            self.watch.after_a_reading()
        with self.lock:
            self.jobs.pop(job, None)
        return ["%s (loudest %.5f of 1)" % (prog, peak) for (_pid, whose), (prog, peak)
                in sorted(self.watch.heard().items()) if whose == name and peak > 0]


FAILED = os.path.join(HERE, "out", "failed")                # a failed check's whole output is kept here
_listening = None
QUIET_BREAK = os.environ.get("RUN_TESTS_QUIET_BREAK", "")   # run_tests_quiet.py's controls, named where each is read


def listen():
    """from here on run() listens to what its checks play; the one Listening of this process"""
    global _listening
    if _listening is None:
        _listening = Listening()
    return _listening


def run(c):
    """One check run to its end, or to LIMIT: (name, passed, seconds, why not, its last line).

    The check and all it starts are in a job of their own (tools/hidden_desktop.py), so one that runs out of time
    is ended with everything it started, and what it leaves running is ended and named.  With listen() on, a check
    that was heard through the sound card fails, whatever else it did (check()'s plays excepted): the tests are run
    beside a person at work, and nothing of them is to be heard or seen."""
    env = dict(os.environ, PYTHON_COLORS="0", **c["env"])
    t0 = time.perf_counter()
    timed_out, code, heard, left, waits = False, None, [], [], ""
    p = subprocess.Popen(c["argv"], cwd=c["cwd"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace")
    job = None if QUIET_BREAK == "tree" else hidden_desktop.job_around(p)   # (the control: the check alone ended)
    if job and _listening:
        _listening.add(job, c["name"])
    try:
        o, e = p.communicate(timeout=LIMIT)
        out, code = o + e, p.returncode
        passed = code == 0 and (c["ok"](out) if c["ok"] else True)
        why = "" if passed else "exit %d" % code
    except subprocess.TimeoutExpired:
        # what it stands at: a box on a desktop nobody sees is never answered ("box": the control, never asked)
        boxes = [] if QUIET_BREAK == "box" else hidden_desktop.boxes_of((job.pids() if job else []) + [p.pid])
        waits = "; it waits at a box nobody answers: %s" % " | ".join(boxes)[:300] if boxes else ""
        if job:
            job.kill()
        p.kill()
        p.communicate()
        out, passed, why, timed_out = "", False, "TIMEOUT after %d s" % LIMIT + waits, True
    finally:
        if job:
            left = job.left(but=(p.pid,))
            if _listening:
                heard = _listening.done(job, c["name"])
            job.close()
    if c["expect_fail"]:
        passed, why = judge_control(c, code, out, timed_out)
        why += waits
    if heard and not c["plays"] and QUIET_BREAK != "heard":     # (the control: what was heard never asked about)
        passed, why = False, "was HEARD through the sound card: %s" % ", ".join(heard)
    last = [ln for ln in out.splitlines() if ln.strip() and not ln.startswith("LOG")][-1:] or [""]
    note = "  [left running, ended: %s]" % ", ".join(sorted(set(left))) if left else ""
    first_bad = [ln.strip() for ln in out.splitlines() if re.search(r"ended with|died|Error|FAILED|began with", ln)][:1]
    if not passed and first_bad:
        why = (why + ": " if why else "") + first_bad[0]
    if not passed:                      # the whole output kept: a failure seen only under the suite's load can be named
        try:
            keep = FAILED
            os.makedirs(keep, exist_ok=True)
            with open(os.path.join(keep, re.sub(r"[^A-Za-z0-9._-]+", "_", c["name"])[:120] + ".log"), "w",
                      encoding="utf-8") as f:
                f.write("%s\nexit %s\n\n%s" % (" ".join(c["argv"]), code, out))
        except OSError:
            pass
    return c["name"], passed, time.perf_counter() - t0, why + note if why else "", last[0][:90] + note


TIMES = os.path.join(HERE, "out", "check_times.json")     # each check's last time: the longest start first


def main():
    import json
    # The whole run on a desktop nobody sees (tools/hidden_desktop.py): no check's window comes up in front of the
    # person at the machine or takes their keyboard.  SSI263_TESTS_VISIBLE=1 leaves it where it was started.
    if not hidden_desktop.hidden() and not os.environ.get("SSI263_TESTS_VISIBLE"):
        return hidden_desktop.rerun_hidden()
    if QUIET_BREAK != "errors":             # (the control: Windows' own boxes left on)
        hidden_desktop.no_system_boxes()    # a program that cannot start or crashes ends with its error, no box
    ears = listen()
    t0 = time.perf_counter()
    todo = selected(CHECKS, QUICK)
    try:
        with open(TIMES, encoding="utf-8") as f:
            last = json.load(f)
    except (OSError, ValueError):
        last = {}
    # the pool takes the longest first, so a 2-minute check never starts last and holds the run open alone
    pooled = sorted((c for c in todo if not c["alone"]), key=lambda c: -last.get(c["name"], 0))
    with ThreadPoolExecutor(max_workers=JOBS) as pool:
        done = dict((r[0], r) for r in pool.map(run, pooled))
    done.update((r[0], r) for r in [run(c) for c in todo if c["alone"]])
    results = [done[c["name"]] for c in todo]
    bad = 0
    for name, passed, secs, why, last_line in results:
        bad += not passed
        print("%-4s %-52s %5.0f s  %s" % ("ok" if passed else "FAIL", name, secs, (why or last_line)[:200]))
    try:
        last.update((r[0], round(r[2], 1)) for r in results)
        os.makedirs(os.path.dirname(TIMES), exist_ok=True)
        with open(TIMES, "w", encoding="utf-8") as f:
            json.dump(last, f, indent=0, sort_keys=True)
    except OSError:
        pass
    skipped = len(CHECKS) - len(todo)
    # a system sound (a message box's ding) belongs to no program, so to no check: said, with what ran then
    ears.watch.stop()
    for at, level, names in ears.dings[:8]:
        print("note: a system sound was heard %.0f s into the run (level %.2f of 1), while these ran: %s" % (
            at, level, "; ".join(names)[:400] or "none"))
    if len(ears.dings) > 8:
        print("note: and %d more system sounds after those" % (len(ears.dings) - 8))
    # "no check was heard" is worth what the listening was: said, and a run that was not listened to has not passed
    opened = sorted(set(prog for prog, _peak in ears.watch.heard().values()))
    deaf = ears.watch.error or ("no reading was taken" if SOUND_CARD and not ears.watch.readings else "")
    if deaf and SOUND_CARD:
        print("FAIL nothing of this run was listened to: %s" % deaf)
        bad += 1
    else:
        print("listened: %d readings of the sound card's meters; the checks' programs that opened the card: %s" % (
            ears.watch.readings, ", ".join(opened) or "none"))
    print("%d of %d checks passed in %.0f s, %d at a time on %d cores%s" % (
        len(results) - bad, len(results), time.perf_counter() - t0, JOBS, os.cpu_count() or 0,
        "; quick: %d controls not run (the full run: no --quick)" % skipped if QUICK else ""))
    return 1 if bad else 0


if __name__ == "__main__":          # importable: run_tests_guard.py tests run() and judge_control()
    sys.exit(main())
