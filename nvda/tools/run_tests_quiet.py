"""A run of run_tests.py is neither seen nor heard, and leaves nothing running: held to it here with checks of this
test's own put through the real main() and run().

The tests run beside a person at work, who uses a screen reader: a window that comes in front takes their keyboard
and is read out to them, and a ding or a unit's greeting through the sound card is heard over their speech.  So a
run starts itself again on a desktop nobody sees (tools/hidden_desktop.py), and listens to everything its checks
start (tools/sound_watch.py).  The cases, each one check of a small run started the way a person starts it, from
the desktop on the screen:
  desk      a check of that run is on a desktop of the tests' own, not the one the screen shows
  heard     a check that plays through the sound card fails, though it ends with 0 (its tone is of one step, about
            88 dB under full scale: the meter reads it, nobody hears it)
  allowed   the same check registered as playing on purpose (check()'s plays) passes
  silent    a check that opens the card and plays nothing but silence passes: open is not heard
  listened  the run says how much it listened and which programs opened the card: "no check was heard" is worth
            what the listening was, and a run that was not listened to fails
  tree      a check that runs out of time is ended with what it started (a program of its own that would outlive it)
  box       ... and its line says what it stood at: the box it had up, which on that desktop nobody could answer
  left      what a check leaves running when it ends is ended too, and named on its line
  errors    Windows' own boxes for a program that cannot start or has crashed are off for every check (they would
            ding, and wait unseen): its error mode says so

    python run_tests_quiet.py
    RUN_TESTS_QUIET_BREAK=desk    the run left on the desktop it was started from       -- must fail: desk, and box
                                                                                           (no box is put up in
                                                                                           front of a person)
    RUN_TESTS_QUIET_BREAK=heard   what a check played is never asked about              -- must fail: heard
    RUN_TESTS_QUIET_BREAK=tree    a check is ended alone, as before, in no job of its   -- must fail: tree, left, and
                                  own                                                      heard and listened (a check's
                                                                                           programs are known by its
                                                                                           job)
    RUN_TESTS_QUIET_BREAK=deaf    the listening never started                           -- must fail: heard, listened
    RUN_TESTS_QUIET_BREAK=box     a check out of time is never asked what it has up     -- must fail: box
    RUN_TESTS_QUIET_BREAK=errors  Windows' own boxes left on                            -- must fail: errors

Without a sound card heard, allowed, silent and listened are skipped and said so.  Windows only.
"""
import ctypes
import ctypes.wintypes as wt
import os
import re
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools"))
import hidden_desktop  # noqa: E402

PY, ME = sys.executable, os.path.abspath(__file__)
LIMIT = 6                               # the small run's time for a check, in seconds
PERSONS = "Default"                     # the desktop an ordinary session shows


# ---- the checks' own programs (python run_tests_quiet.py --as <what>) -------------------------------------------------
class WAVEFORMATEX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", wt.WORD), ("channels", wt.WORD), ("rate", wt.DWORD), ("bytes_s", wt.DWORD),
                ("align", wt.WORD), ("bits", wt.WORD), ("extra", wt.WORD)]


class WAVEHDR(ctypes.Structure):
    _fields_ = [("data", ctypes.c_char_p), ("length", wt.DWORD), ("recorded", wt.DWORD), ("user", ctypes.c_size_t),
                ("flags", wt.DWORD), ("loops", wt.DWORD), ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


def play(step, seconds=1.0, rate=44100):
    """a square wave of +-step (0: digital silence) through the default sound card; False where there is none"""
    winmm = ctypes.WinDLL("winmm")
    fmt, dev = WAVEFORMATEX(1, 1, rate, rate * 2, 2, 16, 0), wt.HANDLE()
    if winmm.waveOutOpen(ctypes.byref(dev), 0xFFFFFFFF, ctypes.byref(fmt), None, None, 0):      # WAVE_MAPPER
        return False
    data = b"".join(struct.pack("<h", step if (i // 50) % 2 else -step) for i in range(int(rate * seconds)))
    hdr = WAVEHDR(data, len(data), 0, 0, 0, 0, None, 0)
    winmm.waveOutPrepareHeader(dev, ctypes.byref(hdr), ctypes.sizeof(hdr))
    winmm.waveOutWrite(dev, ctypes.byref(hdr), ctypes.sizeof(hdr))
    time.sleep(seconds + 0.2)
    winmm.waveOutReset(dev)
    winmm.waveOutUnprepareHeader(dev, ctypes.byref(hdr), ctypes.sizeof(hdr))
    winmm.waveOutClose(dev)
    return True


def alive(pid):
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = wt.HANDLE
    h = k32.OpenProcess(0x00100000, False, pid)                 # SYNCHRONIZE
    if not h:
        return False
    try:
        return k32.WaitForSingleObject(wt.HANDLE(h), 0) == 0x102    # WAIT_TIMEOUT: still running
    finally:
        k32.CloseHandle(wt.HANDLE(h))


def still_runs(pid, within=5.0):
    """Ending a job's programs is asked for, and done a moment later: on a machine busy with the whole suite the
    program a check left behind was still there when this looked at once (the suite's second full run with these
    cases: 'STILL RUNNING', once in seven).  So: still running after `within` seconds."""
    t0 = time.monotonic()
    while alive(pid):
        if time.monotonic() - t0 > within:
            return True
        time.sleep(0.05)
    return False


def outliver(note):
    """a program of this check's own that would run on for two minutes, its process id written to `note`"""
    p = subprocess.Popen([PY, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(note, "w") as f:
        f.write("%d" % p.pid)


def box_nobody_answers():
    """A dialog box of this program's own, up and never answered.  Not a message box, which dings: a window of the
    dialog class with its text where a message box has it.  Only on a desktop of the tests' own, never in front of
    a person."""
    if not hidden_desktop.desktop_name().startswith(hidden_desktop.PREFIX):
        return
    u32 = ctypes.WinDLL("user32")
    u32.CreateWindowExW.restype = wt.HWND
    u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
    box = u32.CreateWindowExW(0, "#32770", "Quiet test", 0x90C00000, 0, 0, 320, 120, None, None, None, None)
    u32.CreateWindowExW(0, "STATIC", "A box nobody answers", 0x50000000, 8, 8, 300, 40, box, 0xFFFF, None, None)


def as_check(what, arg):
    if what == "where":
        print("desktop %s errors 0x%04X" % (hidden_desktop.desktop_name(), hidden_desktop.error_mode()))
    elif what in ("tone", "silence"):
        print("played" if play(1 if what == "tone" else 0) else "no sound card")
    elif what == "stays":               # runs out of time, with a program of its own, at a box
        outliver(arg)
        box_nobody_answers()
        time.sleep(120)
    elif what == "leaves":              # ends at once, its program left behind
        outliver(arg)
        print("left one running")
    elif what == "gone":                # (run after stays, alone: is its program still there?)
        pid = int(open(arg).read())
        still = still_runs(pid)
        print("pid %d %s" % (pid, "STILL RUNS" if still else "gone"))
        return 1 if still else 0
    return 0


# ---- the small run (python run_tests_quiet.py --run <folder>): run_tests.py's own main() over those checks ---------
def small_run(tmp):
    sys.argv = [sys.argv[0]]
    import run_tests as R
    R.LIMIT = LIMIT
    R.TIMES = os.path.join(tmp, "times.json")
    R.FAILED = os.path.join(tmp, "failed")
    one = lambda name, what, arg="", **k: R.check(name, [PY, ME, "--as", what, arg], cwd=HERE, **k)   # noqa: E731
    R.CHECKS[:] = [one("quiet where", "where"),
                   one("quiet tone", "tone"),
                   one("quiet tone allowed", "tone", plays=True),
                   one("quiet silence", "silence"),
                   one("quiet leaves", "leaves", os.path.join(tmp, "left.pid")),
                   one("quiet stays", "stays", os.path.join(tmp, "stays.pid"), alone=True),
                   one("quiet gone", "gone", os.path.join(tmp, "stays.pid"), alone=True)]
    return R.main()


# ---- the test ----------------------------------------------------------------------------------------------------
bad = 0


def check(name, ok, detail):
    global bad
    print("%-4s %-8s %s" % ("ok" if ok else "FAIL", name, detail))
    bad += not ok


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--as":
        return as_check(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
    if len(sys.argv) > 2 and sys.argv[1] == "--run":
        return small_run(sys.argv[2])
    if len(sys.argv) > 2 and sys.argv[1] == "--from-the-persons-desktop":
        # as a person starts a run: from the desktop on the screen (this test itself is on the tests' own when the
        # suite runs it), with Windows' own boxes as a person has them (the suite has switched them off for all it
        # starts, this test too: left so, the errors control could not fail under the suite -- it passed there, and
        # failed only when run by hand), and no console window of its own
        ctypes.WinDLL("kernel32").SetErrorMode(0)
        return hidden_desktop.run_on(PERSONS, [PY, ME, "--run", sys.argv[2]], no_window=True)
    brk = os.environ.get("RUN_TESTS_QUIET_BREAK", "")
    env = dict(os.environ)
    env.pop("SSI263_TESTS_VISIBLE", None)
    if brk == "desk":
        env["SSI263_TESTS_VISIBLE"] = "1"
    with tempfile.TemporaryDirectory(prefix="quiet_run_") as tmp:
        p = subprocess.run([PY, ME, "--from-the-persons-desktop", tmp], env=env, capture_output=True, text=True,
                           timeout=120, encoding="utf-8", errors="replace")
        out = p.stdout + p.stderr
        left = open(os.path.join(tmp, "left.pid")).read() if os.path.isfile(os.path.join(tmp, "left.pid")) else ""
        left_alive = bool(left) and still_runs(int(left))
    lines = {}
    for m in re.finditer(r"^(ok|FAIL) +(quiet [a-z ]+?) +\d+ s  (.*)$", out, re.M):
        lines[m.group(2)] = (m.group(1) == "ok", m.group(3))
    if len(lines) != 7:
        print(out[-3000:])
        check("run", False, "the small run gave %d of its 7 lines (exit %s)" % (len(lines), p.returncode))
        print("quiet: %d FAILED" % bad)
        return 1
    ok, said = lines["quiet where"]
    where = re.match(r"desktop (.*) errors 0x([0-9A-F]+)", said)
    name, mode = (where.group(1), int(where.group(2), 16)) if where else (said, 0)
    check("desk", ok and name.startswith(hidden_desktop.PREFIX),
          "a check of a run started on the desktop %r ran on %r" % (PERSONS, name))
    card = "no sound card" not in lines["quiet tone"][1] and "no sound card" not in lines["quiet silence"][1]
    if card:
        ok, said = lines["quiet tone"]
        check("heard", not ok and "was HEARD" in said, "a check that plays a tone of one step and ends with 0: %s" % (
            said[:110] if not ok else "PASSED, unheard"))
        ok, said = lines["quiet tone allowed"]
        check("allowed", ok, "the same, registered as playing on purpose: %s" % ("passes" if ok else said[:110]))
        ok, said = lines["quiet silence"]
        check("silent", ok, "the card open, silence played: %s" % ("passes" if ok else said[:110]))
        told = re.search(r"^listened: (\d+) readings.*?: (.*)$", out, re.M)
        fails = re.search(r"^FAIL nothing of this run was listened to", out, re.M)
        check("listened", bool(told) and int(told.group(1)) > 0 and "python.exe" in told.group(2),
              "the run says what it listened to: %s" % (
                  "%s readings, the card opened by %s" % told.groups() if told else
                  "NOT listened to: %s" % ("the run fails for it" if fails else "and the run PASSES all the same")))
    else:
        print("skip heard, allowed, silent, listened: this machine has no sound card to play through")
    timed_out, gone = lines["quiet stays"], lines["quiet gone"]
    check("tree", not timed_out[0] and "TIMEOUT" in timed_out[1] and gone[0],
          "a check out of time (%s): the program it started: %s" % (
              timed_out[1].split(";")[0] if "TIMEOUT" in timed_out[1] else "NO timeout: " + timed_out[1][:60],
              "gone" if gone[0] else "STILL RUNNING"))
    box = "it waits at a box nobody answers: Quiet test: A box nobody answers" in timed_out[1]
    check("box", box, "and its line says what it stood at: %s" % ("the box it had up" if box else
                                                                 "NOT said (%s)" % timed_out[1][:60]))
    ok, said = lines["quiet leaves"]
    named = "left running, ended: python.exe" in said
    check("left", ok and named and not left_alive, "a check that ends with a program of its own running: %s, %s" % (
        "ended" if not left_alive else "STILL RUNNING after the run", "named on its line" if named else
        "NOT named (%s)" % said[:60]))
    off = hidden_desktop.SYSTEM_BOXES_OFF
    check("errors", mode & off == off, "a check's error mode 0x%04X: Windows' own boxes for a program that cannot "
          "start or has crashed are %s" % (mode, "off" if mode & off == off else "ON"))
    print("quiet: %s" % ("%d FAILED" % bad if bad else "all ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
