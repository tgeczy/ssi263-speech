"""The must-fail controls for bl_board.c's idle: the board's consent to SLEEP slots taken in one piece (cpu.h's
cpu_bus.idle, CONTRACT.md 2), with one clause made wrong in a scratch copy, built into test_bl_steps and run.

    python src/csrc/blazie/idle_control.py <firmware .bns> <state> ar|key|double     exit 0 when it failed as it must

    ar      the A/R stand-in: one boundary too many before the chip asks again      sliced must end "runs DIFFER"
    key     a scheduled key: one boundary too many before it is pressed             sliced must end "runs DIFFER"
    double  double speed: consent given on a unit that may run at it                double must end with slots
                                                                                     taken in one piece

z180_set_reference's control 7 (the consent ignored altogether) cannot see one clause off by one; these do.  The
board's other objects are the build's: Windows nvda/dist/blazie-lib/obj_mame (32-bit, as build_board.py makes the
board's test programs), Linux build/linux/obj.  Where they are not (a packed build carries no objects: Astra's
review), they are compiled here from the sources.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CSRC = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(CSRC))
sys.path.insert(0, REPO)
DEPS = (("flash29", "c"), ("bl_clock", "c"), ("bl_gauge", "c"), ("bl_rtc6242", "c"), ("bl_serial", "c"), ("z180_mame", "cpp"),
        ("z180_asci", "cpp"))
# clause -> (idle's code, the same code made wrong, test_bl_steps' scenario, the line it must end with)
CLAUSES = {
    "ar": ("        n = (u->ssi_ready_at - now + 2) / 3;\n", "        n = (u->ssi_ready_at - now + 2) / 3 + 1;\n",
           "sliced", r"^runs DIFFER at run \d+ "),
    "key": ("        if (k - s - 1 < n)\n            n = k - s - 1;\n", "        if (k - s < n)\n            n = k - s;\n",
            "sliced", r"^runs DIFFER at run \d+ "),
    "double": ("    if (u->x1_ok || u->x1 || u->clk || !u->instr_pc)\n", "    if (u->clk || !u->instr_pc)\n",
               "double", r"^SLEEP slots were taken in one piece on a unit that may run at double speed$"),
}


def main():
    if len(sys.argv) < 4 or sys.argv[3] not in CLAUSES:
        sys.exit("usage: idle_control.py <firmware .bns> <state> %s" % "|".join(CLAUSES))
    old, new, scenario, mark = CLAUSES[sys.argv[3]]
    if os.name == "nt":
        from tools import repo_paths
        bindir = repo_paths.bin_dir("W64DEVKIT_X86", path_fallback=False)
        gcc, gxx = os.path.join(bindir, "gcc.exe"), os.path.join(bindir, "g++.exe")
        objdir = os.path.join(REPO, "nvda", "dist", "blazie-lib", "obj_mame")
        flags, link = ["-msse2", "-mfpmath=sse"], ["-static", "-static-libstdc++", "-static-libgcc"]
        env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"])
    else:
        gcc, gxx, objdir, flags, link, env = "gcc", "g++", os.path.join(REPO, "build", "linux", "obj"), [], [], None
    tmp = tempfile.mkdtemp(prefix="bl_idle_control_")
    try:
        inc = ["-I" + HERE, "-I" + os.path.join(CSRC, "cpu"), "-I" + CSRC]
        deps = [os.path.join(objdir, d + ".o") for d, _ in DEPS]
        if not all(os.path.isfile(d) for d in deps):
            print("idle control: the build's objects are not there; compiling them")
            deps = []
            for d, ext in DEPS:
                src = os.path.join(HERE if ext == "c" else os.path.join(CSRC, "cpu"), d + "." + ext)
                cc = ([gcc, "-O2", "-std=gnu89", "-w", "-DBL_Z180_MAME"] if ext == "c" else
                      [gxx, "-O2", "-std=c++17", "-fno-exceptions", "-fno-rtti", "-w"])
                subprocess.run(cc + flags + inc + ["-c", "-o", os.path.join(tmp, d + ".o"), src], check=True, env=env)
                deps.append(os.path.join(tmp, d + ".o"))
        board = open(os.path.join(HERE, "bl_board.c"), encoding="utf-8").read().replace("\r\n", "\n")
        if board.count(old) != 1:
            print("FAIL  idle control: the clause's code moved (bl_board.c, idle)")
            return 1
        with open(os.path.join(tmp, "bl_board.c"), "w", encoding="utf-8") as f:
            f.write(board.replace(old, new))
        objs = []
        for src in (os.path.join(tmp, "bl_board.c"), os.path.join(HERE, "test_bl_steps.c")):
            o = os.path.join(tmp, os.path.basename(src)[:-2] + ".o")
            subprocess.run([gcc, "-O2", "-std=gnu89", "-w", "-DBL_Z180_MAME"] + flags + inc + ["-c", "-o", o, src],
                           check=True, env=env)
            objs.append(o)
        exe = os.path.join(tmp, "test_bl_steps")
        subprocess.run([gxx, "-o", exe] + objs + deps + link + ["-lm"], check=True, env=env)
        r = subprocess.run([exe, sys.argv[1], sys.argv[2], scenario], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode(errors="replace").replace("\r\n", "\n")
        sys.stdout.write("\n".join(l[:200] for l in out.splitlines()[-3:]) + "\n")
        failed = r.returncode == 1 and bool(re.search(mark, out, re.M)) and bool(re.search(r"^FAILED$", out, re.M))
        print("idle control (%s): %s" % (sys.argv[3], "failed as it must" if failed else "did NOT fail as it must"))
        return 0 if failed else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
