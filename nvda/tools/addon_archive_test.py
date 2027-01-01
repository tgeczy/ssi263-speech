"""The 0.8 add-on's archive check (nvda/build_ssi263.py verify_archive, Astra's Reply 164) sees what it must: the
built archive clean, and copies of it changed one way each caught by name -- a byte of ssi263speech.dll, the
Mockingboard's firmware left out, a unit's driver changed, a disk image added, a second copy of a shared module or of
the library put in (0.9.8: the add-on holds each once, in _ssi263_shared).

    python addon_archive_test.py        # after a release build (nvda/build_ssi263.py); exit 0 when all hold
"""
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import build_ssi263 as b  # noqa: E402

results = []


def check(name, ok, detail):
    results.append(ok)
    print("%s %-14s %s" % ("ok  " if ok else "FAIL", name, detail))


def variant(tmp, name, change, add=None, add_data=b"a disk"):
    out = os.path.join(tmp, name + ".nvda-addon")
    with zipfile.ZipFile(b.OUT) as zi, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for item in zi.infolist():
            data = change(item.filename, zi.read(item.filename))
            if data is not None:
                zo.writestr(item, data)
        if add:
            zo.writestr(add, add_data)
    return b.verify_archive(out)


def main():
    if not os.path.isfile(b.OUT):
        print("no %s: run nvda/build_ssi263.py first" % b.OUT)
        return 1
    tmp = tempfile.mkdtemp(prefix="addon-archive-")
    try:
        clean = b.verify_archive(b.OUT)
        check("as_built", not clean, "; ".join(clean[:12]) + (" ... %d in all" % len(clean) if len(clean) > 12 else "")
              or "every file as its source")
        if clean:                            # not the add-on this tree builds: the changed copies would say nothing
            print("addon archive: 1 FAILED")
            return 1
        dll = b.S + "bin/x86/ssi263speech.dll"
        got = variant(tmp, "dll", lambda n, d: d[:-1] + bytes([d[-1] ^ 1]) if n == dll else d)
        check("dll_byte", got == ["differs from its source: " + dll], "; ".join(got) or "NOT caught")
        # nothing twice (0.9.8): the add-on as built holds no file's content a second time, and a copy put back where
        # 0.9.6 had one -- a shared module in a unit's folder, the library under another name -- is caught by content
        with zipfile.ZipFile(b.OUT) as z:
            flow, lib = z.read(b.S + "ssi263_flow.py"), z.read(dll)
            names = z.namelist()
        for n in names:
            base = n.rsplit("/", 1)[-1]
            if n.startswith(b.U) and not n.startswith(b.S) and (
                    base in b.SHARED_MODULES or base == "ssi263speech.dll" or "/licenses/LICENSE-MIT" in n):
                check("once", False, "outside the shared folder: " + n)
        copy = b.U + "_ssi263_speakout/ssi263_flow.py"
        got = variant(tmp, "copy", lambda n, d: d, add=copy, add_data=flow)
        check("second_module", got == ["a second copy of %s: %s" % (b.S + "ssi263_flow.py", copy)]
              or got == ["a second copy of %s: %s" % (copy, b.S + "ssi263_flow.py")], "; ".join(got) or "NOT caught")
        copy = b.U + "_ssi263_accent/bin/x86/engine.dll"
        got = variant(tmp, "copylib", lambda n, d: d, add=copy, add_data=lib)
        check("second_library", len(got) == 1 and got[0].startswith("a second copy of ") and copy in got[0]
              and dll in got[0], "; ".join(got) or "NOT caught")
        mb = b.U + "_ssi263_mockingboard/mockingboard-tts-1.1.bin"
        got = variant(tmp, "nomb", lambda n, d: None if n == mb else d)
        check("no_mockingboard", got == ["missing: " + mb], "; ".join(got) or "NOT caught")
        drv = b.U + "blazie.py"
        got = variant(tmp, "drv", lambda n, d: d + b"\n# changed\n" if n == drv else d)
        check("driver_changed", got == ["differs from its source: " + drv], "; ".join(got) or "NOT caught")
        got = variant(tmp, "dsk", lambda n, d: d, add=b.U + "_ssi263_mockingboard/toolkit.dsk")
        check("disk_image", any("disk image" in g for g in got), "; ".join(got) or "NOT caught")
        # the Super Voice's program, never carried (each user downloads or imports it): by its name, and -- with the
        # local copy -- by its content under another name
        got = variant(tmp, "svname", lambda n, d: d, add=b.U + "_ssi263_supervoice/SUPERTOK.BIN")
        check("supervoice_name", any("Super Voice" in g for g in got), "; ".join(got) or "NOT caught")
        sv = os.path.join(b.REPO, "firmware", "speech-systems-super-voice", "SUPERTOK.BIN")
        if os.path.isfile(sv):
            with open(sv, "rb") as f:
                got = variant(tmp, "svdata", lambda n, d: d, add=b.U + "_ssi263_blazie/notes.bin", add_data=f.read())
            check("supervoice_data", any("Super Voice" in g for g in got), "; ".join(got) or "NOT caught")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("addon archive: %s" % ("all passed" if all(results) else "%d FAILED" % results.count(False)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
