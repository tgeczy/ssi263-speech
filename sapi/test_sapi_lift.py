"""The SAPI engine's "Lift line starts (as note-taking mode)": Off, Predictive or Always (the registry's LineLift 0, 1,
2; sapi/line_lift.h), on the development DLL.

The rule, alone (the DLL's ssi263_test_lift, 64-bit Python against the x64 DLL), on runs measured under NVDA
2026.3 beta 2's SAPI 5 driver with the engine's diagnostic log -- two reads of twelve lines, moves made after a line
had ended, moves that cut a line off, NVDA's own chained announcements, a typed letter in a list; a read and moves
under its 32-bit SAPI 5 synth -- and on requests SAPI had queued (System.Speech, three words):
  - Predictive: a read's first two pieces are lifted and every later one is flat; every move is lifted, one that
    happens to land in the band too; two moves in the band in a row are the miss the rule accepts (the second is
    flat); a request SAPI had queued behind one written whole is flat at once; after an abort the next is lifted;
  - Always lifts every request, Off none; a stored 1 (the switch up to 0.9.6) and any other value are Predictive.

The engine, through sapi_harness.exe (x64 and x86), each process a fresh engine, the requests compared between two
processes whose units have the same history:
  - Off is the default: LineLift 0 and no value are the same audio, and not Predictive's first line (lifted);
  - Predictive's first request is Always's; its second, queued behind the first, is flat (not Always's);
  - after an abort Predictive's next request is Always's (lifted);
  - timed (the harness's wait@MS: the request made 175 ms after the end of the last one's sound): the second in the
    band is still Always's, the third is flat.

SSI263_SAPI_LIFT_BREAK=lift-one | lift-queued | lift-untold puts a fault in (the DLL's SSI263_SAPI_TEST_BREAK): one
request in the band is reading on already; a queued request is not looked for; the voice is never told of a lifted
request.  The must-fail controls, registered in nvda/tools/run_tests.py.

    python sapi/test_sapi_lift.py [--arch x64|x86|both]
"""
import concurrent.futures
import ctypes
import os
import struct
import subprocess
import sys
import tempfile
import winreg

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STAGE = os.path.join(REPO, "nvda", "dist", "sapi-dev")
ARGS = sys.argv[1:]
ARCHES = ["x64", "x86"]
if "--arch" in ARGS and ARGS[ARGS.index("--arch") + 1] != "both":
    ARCHES = [ARGS[ARGS.index("--arch") + 1]]
BREAK = os.environ.get("SSI263_SAPI_LIFT_BREAK", "-") or "-"
RATE = 22050
EN = "blazie:blazie"
OFF, PREDICTIVE, ALWAYS = 0, 1, 2
A, B, C = "Calendar is the first line.", "Clock is the second line.", "Camera is the third line."

# ---- the rule ---------------------------------------------------------------------------------------------------------
# A request as the engine's log gave it: how it came (ms from the end of the last one's sound; ("ret", ms) after the
# last one returned; None for the first), its first audio and its return (ms after it came), its sound's length, and
# whether it was written whole.


def run_of(rows):
    """rows -> the arrays ssi263_test_lift takes: came, wrote, first, length, whole, returned (absolute ms)."""
    came, first, length, whole, returned = [], [], [], [], []
    for how, f, end, sound, w in rows:
        if how is None:
            t = 100000
        elif isinstance(how, tuple):
            t = returned[-1] + how[1]
        else:
            t = first[-1] + length[-1] + how
        came.append(t); first.append(t + f); returned.append(t + end); length.append(sound); whole.append(w)
    return came, [1] * len(rows), first, length, whole, returned


READ_1 = [(None, 11, 1191, 1387, 1), (168, 8, 1037, 1233, 1), (173, 8, 957, 1141, 1), (167, 7, 1020, 1212, 1),
          (164, 12, 1507, 1694, 1), (165, 11, 1476, 1669, 1), (172, 10, 1518, 1700, 1), (169, 8, 1393, 1593, 1),
          (169, 10, 1399, 1577, 1), (174, 10, 1395, 1589, 1), (155, 9, 1540, 1716, 1), (178, 10, 1274, 1457, 1)]
READ_2 = [(None, 11, 1197, 1385, 1)] + [(g, 9, 1400, 1590, 1) for g in (161, 161, 158, 165, 169, 157, 162, 172, 167,
                                                                      172, 162)]
MOVES = [(None, 10, 1192, 1385, 1)] + [(g, 9, 1400, 1590, 1) for g in (1206, 912, 1157, 833, 1299, 774, 962, 652, 764,
                                                                     925)]
# the moves that cut a line off (the cut line's own request ends aborted), then moves made just after a line's end
CUTS = [(None, 11, 599, 869, 0), (-278, 8, 499, 747, 0), (-253, 7, 699, 957, 0), (-262, 7, 399, 696, 0),
        (-301, 11, 1505, 1693, 1)] + [(g, 10, 1400, 1590, 1) for g in (1797, 274, 260, 452, 313, 526, 276)]
# NVDA's 32-bit SAPI 5 synth (a faster rate set there): a read, then moves with two cut-ins among them
READ_32 = [(None, 15, 842, 1032, 1)] + [(g, 12, 900, 1100, 1) for g in (168, 170, 176, 169, 166, 162, 177, 160, 172,
                                                                        154, 171)]
MOVES_32 = ([(None, 14, 856, 1032, 1)] + [(g, 12, 900, 1100, 1) for g in (1367, 1050, 815, 675, 1313)]
            + [(824, 13, 490, 758, 0), (-267, 11, 591, 849, 0), (-259, 13, 995, 1183, 1)]
            + [(g, 12, 1000, 1190, 1) for g in (1113, 695, 893)])
CHAIN = [(None, 221, 553, 526, 1), (170, 4, 313, 498, 1), (170, 5, 548, 743, 1), (161, 9, 1700, 1895, 1)]
TYPED = [(None, 10, 1150, 1437, 0), (-281, 1, 12, 212, 1), (190, 23, 679, 923, 1)]
QUEUED = [(None, 219, 222, 392, 1), (("ret", 1), 4, 6, 455, 1), (279, 3, 6, 472, 1)]
BAND_ONCE = [(None, 10, 1192, 1385, 1), (900, 9, 1400, 1590, 1), (170, 9, 1400, 1590, 1), (800, 9, 1400, 1590, 1)]
BAND_TWICE = [(None, 10, 1192, 1385, 1), (170, 9, 1400, 1590, 1), (170, 9, 1400, 1590, 1), (800, 9, 1400, 1590, 1)]
AFTER_ABORT = [(None, 10, 600, 800, 0), (("ret", 3), 9, 1400, 1590, 1)]


def rule_checks():
    dll = ctypes.CDLL(os.path.join(STAGE, "x64", "ssi263_sapi.dll"))
    brk = b"" if BREAK == "-" else BREAK.encode()

    def lifts(rows, stored=PREDICTIVE):
        cols = run_of(rows)
        n = len(rows)
        out = (ctypes.c_int * n)()
        L, I, G = ctypes.c_longlong * n, ctypes.c_int * n, ctypes.c_long * n
        dll.ssi263_test_lift(ctypes.c_ulong(stored), brk, n, L(*cols[0]), I(*cols[1]), L(*cols[2]), G(*cols[3]),
                             I(*cols[4]), L(*cols[5]), out)
        return list(out)

    def show(x):
        return "".join("L" if v else "-" for v in x)

    out = []

    def add(label, got, want):
        out.append((label, got == want, "%s%s" % (show(got), "" if got == want else ", not " + show(want))))

    add("rule: a read of twelve lines, the first two lifted", lifts(READ_1), [1, 1] + [0] * 10)
    add("rule: a second read, the same", lifts(READ_2), [1, 1] + [0] * 10)
    add("rule: ten moves after a line had ended, all lifted", lifts(MOVES), [1] * 11)
    add("rule: moves that cut a line off, then moves just after an end, all lifted", lifts(CUTS), [1] * 12)
    add("rule: the 32-bit synth's read, the first two lifted", lifts(READ_32), [1, 1] + [0] * 10)
    add("rule: the 32-bit synth's moves and cut-ins, all lifted", lifts(MOVES_32), [1] * 12)
    add("rule: NVDA's four chained announcements, the first two lifted", lifts(CHAIN), [1, 1, 0, 0])
    add("rule: a typed letter and the item it found, lifted", lifts(TYPED), [1, 1, 1])
    add("rule: a request SAPI had queued is flat at once", lifts(QUEUED), [1, 0, 1])
    add("rule: one move in the band is still lifted", lifts(BAND_ONCE), [1, 1, 1, 1])
    add("rule: two moves in the band in a row, the second flat (the miss)", lifts(BAND_TWICE), [1, 1, 0, 1])
    add("rule: the request after an abort is lifted, however soon", lifts(AFTER_ABORT), [1, 1])
    add("rule: Always lifts every piece of a read", lifts(READ_1, ALWAYS), [1] * 12)
    add("rule: Off lifts none", lifts(READ_1, OFF), [0] * 12)
    add("rule: any other stored value is Predictive", lifts(READ_1, 7), [1, 1] + [0] * 10)
    return out


# ---- the engine -------------------------------------------------------------------------------------------------------


def req(text, lift, actions="-"):
    settings = "1,0,100,0,%d,-,%s" % (RATE, lift)
    return "\t".join(["v2", EN, "0", "100", settings, BREAK, "all", actions, "S:0:100:0:" + text])


PROCS = {
    "off": [req(A, 0), req(B, 0)],
    "unset": [req(A, "-"), req(B, "-")],
    "pred": [req(A, 1), req(B, 1)],
    "always": [req(A, 2), req(B, 2)],
    "pred-cut": [req(A, 1, "abort@3"), req(B, 1)],
    "always-cut": [req(A, 2, "abort@3"), req(B, 2)],
    "pred-band": [req(A, 1), req(B, 1, "wait@175"), req(C, 1, "wait@175")],
    "always-band": [req(A, 2), req(B, 2, "wait@175"), req(C, 2, "wait@175")],
}


def delete_tree(path):
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return
    while True:
        try:
            sub = winreg.EnumKey(k, 0)
        except OSError:
            break
        delete_tree(path + "\\" + sub)
    winreg.CloseKey(k)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


def harness(arch, name, lines, tmp):
    """One harness process speaking lines in order: each request's audio."""
    key = r"Software\SSI-263 SAPI (development)\lift-%d-%s-%s" % (os.getpid(), arch, name)
    job = os.path.join(tmp, "job_%s_%s.txt" % (arch, name))
    out = os.path.join(tmp, "%s_%s" % (arch, name))
    os.makedirs(out, exist_ok=True)
    with open(job, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    try:
        r = subprocess.run([os.path.join(STAGE, arch, "sapi_harness.exe"), os.path.join(STAGE, arch, "ssi263_sapi.dll"),
                            job, out], capture_output=True, text=True, timeout=300,
                           env=dict(os.environ, SSI263_SAPI_SETTINGS_KEY=key))
    finally:
        delete_tree(key)
    got = []
    for ln in r.stdout.splitlines():
        if ln.startswith("case "):
            f = dict(x.split("=", 1) for x in ln.split()[2:] if "=" in x)
            got.append(dict(hr=int(f["hr"], 16),
                            pcm=open(os.path.join(out, "case_%s.pcm" % ln.split()[1]), "rb").read()))
    if len(got) != len(lines):
        sys.exit("FAILED: the %s harness ran %d of %d requests of %s: %s" % (
            arch, len(got), len(lines), name, (r.stdout + r.stderr)[-800:]))
    return got


def engine_checks(g):
    out = []

    def add(label, ok, what=""):
        out.append((label, bool(ok), what))

    def pcm(name, i):
        return g[name][i]["pcm"]

    def secs(name, i):
        return "%.2f s" % (len(pcm(name, i)) / 2 / RATE)

    spoken = all(r["hr"] == 0 and len(r["pcm"]) > RATE for name in PROCS if "cut" not in name for r in g[name])
    add("every request is spoken", spoken)
    add("Off is the default: LineLift 0 is no value", pcm("off", 0) == pcm("unset", 0) and pcm("off", 1) == pcm("unset", 1))
    add("Predictive lifts the first request: not Off's", pcm("pred", 0) != pcm("off", 0), secs("pred", 0))
    add("Predictive's first request is Always's", pcm("pred", 0) == pcm("always", 0))
    add("a request queued behind the first: Predictive's is flat, not Always's", pcm("pred", 1) != pcm("always", 1),
        "%s against %s" % (secs("pred", 1), secs("always", 1)))
    add("after an abort Predictive's next request is Always's", pcm("pred-cut", 1) == pcm("always-cut", 1)
        and pcm("pred-cut", 0) == pcm("always-cut", 0), secs("pred-cut", 1))
    add("timed: one request just after the end is still Always's", pcm("pred-band", 1) == pcm("always-band", 1))
    add("timed: the second in a row just after the end is flat, not Always's",
        pcm("pred-band", 2) != pcm("always-band", 2))
    return out


def main():
    if not os.path.isfile(os.path.join(STAGE, "x64", "sapi_harness.exe")):
        print("SKIP: no development stage (sapi\\build.ps1 -Dev)")
        return 0
    bad = 0
    if struct.calcsize("P") == 8 and "x64" in ARCHES:
        for label, ok, what in rule_checks():
            bad += not ok
            print("%s x64 %s%s" % ("ok  " if ok else "FAIL", label, ": " + what if what else ""))
    else:
        print("note: the rule alone needs 64-bit Python and the x64 DLL; not run")
    with tempfile.TemporaryDirectory(prefix="ssi263-sapilift-") as tmp:
        for arch in ARCHES:
            # the timed processes alone, one after the other: their waits are to the millisecond
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                jobs = {n: pool.submit(harness, arch, n, PROCS[n], tmp) for n in PROCS if "band" not in n}
                g = {n: j.result() for n, j in jobs.items()}
            for n in PROCS:
                if "band" in n:
                    g[n] = harness(arch, n, PROCS[n], tmp)
            for label, ok, what in engine_checks(g):
                bad += not ok
                print("%s %s %s%s" % ("ok  " if ok else "FAIL", arch, label, ": " + what if what else ""))
    print("sapi lift: %s" % ("ok" if not bad else "%d FAILED" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
