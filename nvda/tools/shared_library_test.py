"""One library for every unit (0.9.8).  The add-on holds ssi263speech.dll once (synthDrivers/_ssi263_unified/
_ssi263_shared/bin), so every unit NVDA has alive -- the one speaking, and one it has just left and not yet freed --
is in the same loaded library.  Up to 0.9.6 each unit's folder had its own copy and each was loaded apart.

  one      the built add-on's folder has the library once per architecture, in the shared folder, and every unit's
           driver takes it from there
  apart    units of different kinds alive together in that one library, their blocks rendered in turn, each say what
           they say alone: the same samples, byte for byte (the Braille Lite, the Speak-Out, the Accent-mini, the
           Mockingboard and the SmarTalk, each when its firmware is here)

    python nvda/tools/shared_library_test.py        # after nvda/build_ssi263.py; exit 1 on any failure
    SHARED_LIBRARY_BREAK=crosstalk   control: while they speak together, a cancel meant for the second unit lands on
                                     the first -- "apart" must fail on the first unit
    SHARED_LIBRARY_BREAK=copy        control: a unit's folder gets the library back, as 0.9.6 had it -- "one" must fail
"""
import ctypes
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ARCH = "x64" if sys.maxsize > 2 ** 32 else "x86"
UNIFIED = os.path.join(REPO, "nvda", "dist", "ssi263-build", "synthDrivers", "_ssi263_unified")
SHARED = os.path.join(UNIFIED, "_ssi263_shared")
FW = os.path.join(REPO, "firmware")
BREAK = os.environ.get("SHARED_LIBRARY_BREAK", "")
VOICES = ["blazie:blazie", "speakout:speakout", "accentmini:mini", "mockingboard:mockingboard", "smartalk:smartalk"]
TEXT = "this is a plain line of words, and then it goes on some more, until it ends"
MAX_BLOCKS = 1500
results = []


class Settings(ctypes.Structure):
    _fields_ = [(n, ctypes.c_int) for n in ("rate", "pitch", "volume", "tone", "pack", "join", "inflection",
                                            "numbers", "run_ahead", "line_lift")]


def check(name, ok, detail):
    results.append(ok)
    print("%s %-8s %s" % ("ok  " if ok else "FAIL", name, detail))


def load(path):
    lib = ctypes.CDLL(path)
    lib.ssv_find.argtypes = [ctypes.c_char_p]
    lib.ssv_available.argtypes = [ctypes.c_int, ctypes.c_char_p]
    lib.ssv_create.restype = ctypes.c_void_p
    lib.ssv_create.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    lib.ssv_defaults.argtypes = [ctypes.c_int, ctypes.POINTER(Settings)]
    lib.ssv_speak.argtypes = [ctypes.c_void_p, ctypes.POINTER(Settings), ctypes.c_char_p, ctypes.c_int]
    lib.ssv_render.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_short)),
                               ctypes.POINTER(ctypes.c_int)]
    lib.ssv_cancel.argtypes = [ctypes.c_void_p]
    lib.ssv_destroy.argtypes = [ctypes.c_void_p]
    return lib


class Unit:
    def __init__(self, lib, vid):
        self.lib, self.vid, self.i = lib, vid, lib.ssv_find(vid.encode())
        err = ctypes.create_string_buffer(300)
        self.v = lib.ssv_create(self.i, os.fsencode(FW), None, err, 300)
        if not self.v:
            raise RuntimeError("%s: %s" % (vid, err.value.decode(errors="replace")))
        self.s = Settings()
        lib.ssv_defaults(self.i, ctypes.byref(self.s))
        self.pcm, self.done, self.out, self.blocks = ctypes.POINTER(ctypes.c_short)(), ctypes.c_int(1), [], 0

    def speak(self, text):
        self.out, self.blocks = [], 0
        self.done.value = 0 if self.lib.ssv_speak(self.v, self.s, text.encode("utf-8"), 0) >= 0 else 1

    @property
    def said(self):
        """the text was said to its end (not: the blocks ran out)"""
        return bool(self.done.value) and self.blocks < MAX_BLOCKS

    def block(self):
        """one 30 ms block; False once the text is said (or MAX_BLOCKS went by: said stays False)"""
        if self.done.value or self.blocks >= MAX_BLOCKS:
            return False
        n = self.lib.ssv_render(self.v, ctypes.byref(self.pcm), ctypes.byref(self.done))
        if n:
            self.out.append(ctypes.string_at(self.pcm, 2 * n))
        self.blocks += 1
        return True

    def say(self, text):
        self.speak(text)
        while self.block():
            pass
        return b"".join(self.out)

    def close(self):
        self.lib.ssv_destroy(self.v)


def libraries(root):
    return sorted(os.path.relpath(os.path.join(r, f), root).replace(os.sep, "/")
                  for r, _d, fs in os.walk(root) for f in fs if f.lower() == "ssi263speech.dll")


def main():
    if not os.path.isdir(SHARED):
        print("no %s: run nvda/build_ssi263.py first" % os.path.relpath(SHARED, REPO))
        return 1
    tmp = tempfile.mkdtemp(prefix="shared-library-")
    try:
        root = UNIFIED
        if BREAK == "copy":                  # 0.9.6's layout put back, in a copy of the folder's names
            root = os.path.join(tmp, "_ssi263_unified")
            for r, _d, fs in os.walk(UNIFIED):
                for f in fs:
                    if f.lower() == "ssi263speech.dll" or f.endswith(".py"):
                        dest = os.path.join(root, os.path.relpath(r, UNIFIED))
                        os.makedirs(dest, exist_ok=True)
                        shutil.copy2(os.path.join(r, f), dest)
            dest = os.path.join(root, "_ssi263_speakout", "bin", ARCH)
            os.makedirs(dest)
            shutil.copy2(os.path.join(SHARED, "bin", ARCH, "ssi263speech.dll"), dest)
        want = ["_ssi263_shared/bin/%s/ssi263speech.dll" % a for a in ("x64", "x86")]
        got = libraries(root)
        drivers = [f for f in sorted(os.listdir(root)) if f.endswith(".py") and f != "__init__.py"]
        elsewhere = []
        for f in drivers:                    # each unit's driver names the shared folder for its library
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                src = fh.read()
            if '_SHARED_DIR = os.path.join(_HERE, "_ssi263_shared")' not in src or "_SHARED_DIR" not in "".join(
                    ln for ln in src.splitlines() if ln.startswith("DLL = ")):
                elsewhere.append(f)
        check("one", got == want and not elsewhere and len(drivers) >= 3,
              "the library once per architecture, in the shared folder; %d drivers take it from there" % len(drivers)
              if got == want and not elsewhere else "libraries: %s; drivers taking it elsewhere: %s"
              % (", ".join(got), ", ".join(elsewhere) or "none"))

        # ... and the binding the drivers use (the built folder's own ssi263speech.py: ctypes only) names that file and
        # loads it once, whoever asks
        import importlib.util
        spec = importlib.util.spec_from_file_location("built_ssi263speech", os.path.join(SHARED, "ssi263speech.py"))
        binding = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(binding)
        path = binding.dll_path(SHARED)
        first, again = binding.load(path), binding.load(os.path.join(SHARED, ".", "bin", ARCH, "ssi263speech.dll"))
        check("one", os.path.isfile(path) and first is again and len(binding._libs) == 1
              and os.path.normcase(os.path.abspath(path)) == os.path.normcase(
                  os.path.join(SHARED, "bin", ARCH, "ssi263speech.dll")),
              "the binding names the shared folder's library and loads it once (%d loaded)" % len(binding._libs))

        lib = load(path)
        here = [v for v in VOICES if lib.ssv_find(v.encode()) >= 0
                and lib.ssv_available(lib.ssv_find(v.encode()), os.fsencode(FW))]
        for v in VOICES:
            if v not in here:
                print("skip %s: its firmware is not in the firmware folder" % v)
        if len(here) < 2:
            check("apart", False, "fewer than two voices' firmware here: nothing to hold apart")
        else:
            alone = {}
            for vid in here:                 # each alone: a unit of its own, nothing else alive
                u = Unit(lib, vid)
                u.say("Warm up.")
                alone[vid] = u.say(TEXT)
                if not u.said:               # (a text never said to its end is not a reference)
                    alone[vid] = b""
                u.close()
            units = [Unit(lib, vid) for vid in here]
            for u in units:
                u.say("Warm up.")
            for u in units:
                u.speak(TEXT)
            turn = 0
            while any([u.block() for u in units]):
                turn += 1
                if BREAK == "crosstalk" and turn == 5:
                    lib.ssv_cancel(units[0].v)           # the second unit's cancel, landing on the first
                    print("control: the cancel for %s landed on %s in turn %d" % (units[1].vid, units[0].vid, turn))
            for u in units:
                got_pcm = b"".join(u.out)
                same = bool(alone[u.vid]) and u.said and got_pcm == alone[u.vid]
                check("apart", same,
                      "%-26s %d samples beside %d other units, as alone" % (u.vid, len(got_pcm) // 2, len(units) - 1)
                      if same else
                      "%-26s %d samples beside the others, %d alone%s" % (
                          u.vid, len(got_pcm) // 2, len(alone[u.vid]) // 2,
                          "" if u.said and alone[u.vid] else " (a text not said to its end)"))
                u.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = results.count(False)
    print("shared library: %s" % ("all passed" if not bad else "%d FAILED" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
