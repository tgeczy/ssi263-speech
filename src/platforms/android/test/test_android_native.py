"""The Android app's native part, proven without a phone: test_android_native.c (the app's front end, ssa_engine.c,
ssa_map.c and ssa_import.c, on the same chip, boards, hosts and voices), every case's PCM compared by hash.

- The Braille Lite: against bl_voice driven directly the way the speech-dispatcher module drives it
  (src/platforms/speechd/sd_ssi263.c: SSIP -100..100 through its to100), from the desktop library the NVDA add-on
  and Linux ship (bl.dll + ssi263.dll on Windows, libssi263speech.so on Linux), loaded with ctypes.  Lockstep, and
  with the EXPERIMENTAL run ahead on (blv_set_run_ahead, the app's setting), whose audio must also differ from the
  lockstep's (the run-ahead path taken).  And its number words ("Read numbers as words", the NVDA driver's "Custom
  number processing", on by default): "1,234,567", "3.5" and "$12.50" on the English unit and Spain's "1.234.567" and
  "3,5" on the Spanish one, on and off, each on a fresh unit, against bl_voice with blv_set_numbers(bl_numbers) and
  without -- from a library that has the number words (bl.dll has none): ssi263speech.dll on Windows
  (src/csrc/build_ssi263speech.py), libssi263speech.so on Linux.  On and off must also sound different (fresh units:
  by the setting alone).
- 0.8's Blazie units -- the German and Italian Braille Lite 2000, the Slovak Braille 'n Speak 2000; each one's cases
  run when its two files are in the firmware folder's german/, italian/ or bns2000/ -- under the app's flat names: a
  sentence with its accented letters and a number on a fresh unit at the app's defaults (number words on, which the
  units must not get: they read their own), and the import's probe, against bl_voice driven directly with each
  unit's code page (850; the Slovak unit's 852) and, for the Italian and Slovak units, the host's no_echo, as
  voices.c makes them.  Their import: each .BNS taken as its voice (7, 8, 9: the app's indexes, not bl_firmware.h's
  languages), written as it came; ssa_blazie_recipe gives each voice its state recipe (the C program's own check).
- The release voices (bl_languages.txt's rows with a voice key: Hungarian, Turkish, ...; their cases run for each
  language update in the firmware folder's bl2000/ with its state): each boots under its own file names and speaks
  the import's probe.  Their import: each .BNS taken as its voice (ssa_engine.h's from SSA_RELEASE_FIRST, in the
  table's order), written as it came; a release the emulator alone runs (Japanese) refused as one this app does not
  know, no file left.
- The GW Micro Speak-Out (imported; its cases run when firmware/gw-micro-speakout/SPEAKOUT.HEX is there): against
  so_voice driven directly (test_android_native --so-direct: sov_set, sov_speak, sov_render, sov_cancel on one kept
  unit, the settings computed here: the request's rate on the slider, the slider's pitch as the setting and the
  request's as a capital's PitchCommand offset, moved at least one of the box's ten steps).  so_voice itself is the
  NVDA driver byte for byte (nvda/tools/so_voice_equiv.py).  A capital's 150/120/75 % differ from 100 % and 100 %
  again is byte-identical.
- The Aicom Accent-mini (built in, Aicom's SPKEMS.DVC handed over in memory as the app does; its cases run when
  firmware/aicom-accent-mini/SPKEMS.DVC is there): against am_voice driven directly (test_android_native --am-direct:
  amv_set, amv_speak with the capital's offset, amv_render, amv_cancel on one kept unit), the settings computed here
  as the Accent-PC's are.  am_voice itself is the NVDA Accent driver's "mini" voice (nvda/tools/am_voice_equiv.py).
- The two Mockingboards (Sweet Micro Systems' firmware: mockingboard-tts-1.1.bin and mockingboard-tts-early.bin,
  built into the GitHub APK and importable; each one's cases run when its file is in
  firmware/sweet-micro-mockingboard): against mb_voice driven directly on the same file (test_android_native
  --mb-direct: mbv_set, mbv_speak with the capital's offset, mbv_render, mbv_cancel on one kept unit), the settings
  computed here as the Speak-Out's are, its inflection's steps (mbv_pitch_step) for the capital's move, and the
  number words from the settings: on and off must sound different.  Their built-in copies, handed over in memory: each
  speaks from its own with no import, an imported copy wins, neither takes the other's file.  Their import: each file
  taken by its sha256, as it is; with one byte changed, or cut short, refused.  And the disk images, when
  MOCKINGBOARD_DISKS (paths.local) has them (never in the repository; skipped, and said so, without them): the
  toolkit's gives the 1.1 file, Mockingboard disk 1's the early one, in DOS and ProDOS order and out of a zip; disk 2
  and a blank 140 KB disk refused with the disk reader's reason.
- Index marks (test_android_native --marks; ssa_start_marked, ssa_reached): a mark at every word's start, as the
  service sends them with "Tell Android which word is being spoken" on, on the Accent-PC and the Accent-mini, whose
  units have index marks of their own: each comes back once and in order with its frame in the utterance's audio,
  the same frames and audio whether it is pulled 250 samples at a time or 4096; with every voice made to estimate
  (voices.c's SSV_MARKS_ESTIMATE) none is reached and the audio is the unmarked one -- the app does not use the
  estimate, which renders the unit ahead of the listener.  The program judges these itself.
- The import: GW Micro's SPEAKOUT.HEX recognised by content (Intel HEX, then the known sha256) as it is, with LF
  line endings, with a DOS end-of-file mark, and out of a speakout.zip like GW Micro's; a HEX with one digit
  changed, one whose checksums were fixed after the change (another HEX), one cut short, and other files refused;
  a Braille Lite .BNS still the Braille Lite's.
- The Aicom Accent-PC (the built-in voice): against the NVDA Accent add-on's own driver, its "sa" voice on the
  desktop's C host (accent_reference.py; the built nvda/dist/accent-build and accentpc-lib), a fresh unit per case as
  the app has; the request's rate and pitch put on the driver's scales as ssa_map.c does, the pitch as a capital's
  PitchCommand.  Its front end's text (currencies, _clean, number words) is compared on TEXTS as well.  And a capital:
  a request's raised pitch (150 %, and 120 %, which ssa_accent_pitch moves to the next of the Accent's ten steps) and
  lowered one (75 %) must sound different from 100 %, and the next request at 100 % must be byte-identical to the
  first.

    python test_android_native.py                 build the desktop program, run it, compare
    python test_android_native.py --adb           also run build/android/<abi>/test_android_native on the attached
                                                  device (sh build_android.sh --test <abi> first; ANDROID_SERIAL picks
                                                  the device), pushed to /data/local/tmp and removed afterwards
    SSI263_ANDROID_TEST_BREAK=1                   the control: the program drops the request's rate (ssa_map.h), so
                                                  the "fast" cases must differ -- this run must FAIL
    SSI263_ANDROID_TEST_BREAK=accent-pitch        the Accent-PC's controls (ssa_engine.h's ssa_accent_break), each
                             accent-glide         must FAIL: the request's pitch dropped; the pitch sent as a setting,
                             accent-reuse         glided to (no snap_pitch); one unit kept across utterances; the
                             accent-step          plain pitch mapping (a 120 % request on the 100 % step; the
                                                  Speak-Out's too)
                             speakout-pitch       ssa_voice_break 1: the Speak-Out's request pitch dropped
                             speakout-settings    ssa_voice_break 2: its tone, join and short pauses dropped
                             run-ahead            ssa_voice_break 3: the Braille Lite's run ahead dropped
                             numbers              ssa_voice_break 4: its number words dropped (always off)
                             trillions            ssa_voice_break 17: the numbers setting withheld from the units
                                                  that read their own (#53): a folding one's trillion guard gone
                             mockingboard-pitch   ssa_voice_break 5: the Mockingboard's request pitch dropped
                             mockingboard-numbers ssa_voice_break 6: its number words dropped (always off)
                             mockingboard-import-ignored   7: the imported copy ignored (the built-in one used)
                             marks-frames         15: a mark's frame counted from its block, not the utterance
                             marks-estimate       16: marks sent to a voice that would estimate them
                             mockingboard-builtin-ignored  8: the built-in copies ignored (import only)
                             mockingboard-variant          9: either file taken for either voice
                             line-lift            ssa_voice_break 10: the Braille Lite's line-start lift dropped
                             lift-fresh           ssa_voice_break 23: a line not queued behind the last never said
                                                  so to the unit (lifted only after a cancel or a pause, as before)
                             import-hash          ssa_import_break: any well-formed Intel HEX taken as the Speak-Out,
                                                  any file of a Mockingboard file's size as that one
                             import-dsk           ssa_import_break 2: a disk image never tried (the .dsk cases fail)
                             import-release       ssa_import_break 4: the release table never tried (the release
                                                  voices' imports fail)
                             import-units         ssa_import_break 5: a release no voice speaks dropped, as before
                                                  0.8.5 (the unit screen's imports fail: Japanese, the 640s)
                             import-sb            ssa_import_break 6: the Sounding Board's drivers never known (its
                                                  imports fail)
                             import-st            ssa_import_break 7: the SmarTalk's S_TALK.EXE never known (its
                                                  import fails)
                             smartalk-pitch       ssa_voice_break 11: the SmarTalk's request pitch dropped
                             smartalk-numbers     ssa_voice_break 12: its number words dropped (always off)
                             smartalk-import-ignored   13: its imported copy ignored (the built-in one used)
                             smartalk-builtin-ignored  14: its built-in copy ignored (import only)
                             import-sp            ssa_import_break 8: the SynPhonix's VEST.COM never known (its
                                                  imports fail)
                             synphonix-pitch      ssa_voice_break 18: the SynPhonix's request pitch dropped
                             synphonix-numbers    ssa_voice_break 19: its number words dropped (always off)
                             synphonix-import-ignored  20: its imported copy ignored (the built-in one used)
                             synphonix-builtin-ignored 21: its built-in copy ignored (import only)
                             import-sv            ssa_import_break 9: the Super Voice's program and disk never
                                                  known (its imports fail)
                             supervoice-pitch     ssa_voice_break 22: the Super Voice's request pitch dropped

SSI263_ANDROID_TEST_ONLY=<blocks>, a comma list of bl (the Braille Lite in lockstep, its Spanish unit and the probe),
ra (run ahead), lift (the line-start lift), num (the number words), lang (0.8's German, Italian and Slovak units),
rel (the release voices),
accent (the Accent-PC and its text), so (the Speak-Out), mini (the
Accent-mini), mb (the Mockingboard), st (the SmarTalk), sp (the SynPhonix), sv (the Super Voice), import (every
import case): only those
blocks, on
both sides -- for the controls, so each runs what
its bug touches (the 3-minute gate).

Options: --firmware <folder> (default $SSI263_FIRMWARE, else firmware/blazie; the Spanish unit there or in its
spanish/ folder), --lib <reference library>, --chip <ssi263.dll bl.dll needs>, --numbers-lib <the number words'
reference library>, --abi <abi> (default arm64-v8a), --aicom <folder> (default firmware/aicom-accent-sa).
"""
import argparse
import ctypes
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, REPO)
from tools import repo_paths  # noqa: E402

SRC = os.path.join(REPO, "src", "csrc")
CPP = os.path.join(REPO, "src", "platforms", "android", "app", "src", "main", "cpp")
# One program for every run: the controls choose their bug at run time (SSI263_ANDROID_TEST_BREAK), so run_tests's
# dozen runs share one build -- the first to need it builds it under a lock, the others wait and reuse it (its key:
# every source it is built from, and this file's flags).
OUT = os.path.join(REPO, "build", "android-host")
WINDOWS = sys.platform == "win32"

HELLO = "Hello there. This is the Braille Lite, speaking on a phone."
LONG = ("This is a long message for the stop test, with a comma or two, that keeps going well past the moment the "
        "harness says stop. It has a second sentence as well.")
SPANISH = "Mañana, ¿qué tal? Él está aquí."
# (name, text, SSIP rate, SSIP pitch, blocks before a cancel or None) -- the same order as the C program, one unit
# for the English cases: the unit's state carries from one utterance to the next on both sides
CASES = [
    ("default", HELLO, 0, 0, None),
    ("default-97", HELLO, 0, 0, None),
    ("fast", HELLO, 50, 0, None),          # Android 200% rate = SSIP 50
    ("slow-low", HELLO, -40, -50, None),   # the app's rate slider at 30 = SSIP -40; Android 50% pitch = SSIP -50
    ("stopped", LONG, 0, 0, 5),
    ("after-stop", "Next message.", 0, 0, None),
]
# the Braille Lite with run ahead on, on a unit of its own (the C program's ra- cases, in the same order)
RA_CASES = [
    ("ra-default", HELLO, 0, 0, None),
    ("ra-fast", HELLO, 50, 0, None),
    ("ra-stopped", LONG, 0, 0, 5),
    ("ra-after-stop", "Next message.", 0, 0, None),
]
# the number words (the C program's num- cases): each language's text on and off, each on a fresh unit
NUM_TEXTS = {"en": "It is 1,234,567 steps, 3.5 miles and $12.50.", "es": "Son 1.234.567 pasos y 3,5 kilos."}
FILES = {"en": ("BL2ENG.BNS", "bl2_2003_warm.state"), "es": ("BL2SPA.BNS", "bl2spa_fresh.state"),
         "de": ("Lite2000_de.BNS", "lite2000_de_fresh.state"), "it": ("Lite2000_it.BNS", "lite2000_it_fresh.state"),
         "sk": ("BS2SLL.BNS", "bs2sll_fresh.state")}
# 0.8's units in the firmware folder (their folder, the .BNS, the state), copied under the app's flat names above
LANG_SOURCES = {"de": ("german", "Lite2000.BNS", "lite2000_de_fresh.state"),
                "it": ("italian", "Lite2000.BNS", "lite2000_it_fresh.state"),
                "sk": ("bns2000", "BS2SLL.BNS", "bs2sll_fresh.state")}
ENCODING = {"en": 0, "es": 13, "de": 1, "it": 14, "sk": 7}   # bl_voice.h's BLV_LATIN1, _CP850ES, _CP850, _CP850IT, _CP852SK
NO_ECHO = ("it", "sk")                                         # voices.c's bl_no_echo
# test_android_native.c's LANGS, in the same order: (language, the sentence, the import's probe -- SsiImport.kt's)
LANGS = [("de", "Guten Tag. Grüß Gott, es kostet 1.234 Euro.", "Hallo."),
         ("it", "Buongiorno. Perché no? Costa 1.234 euro.", "Ciao."),
         ("sk", "Dobrý deň. Čo sa deje? Stojí to 1.234 eur.", "Ahoj.")]
# ssa_import_firmware's codes for the Blazie releases: the app's voices (ssa_engine.h), not bl_firmware.h's languages
BLAZIE_VOICE = {"en": 0, "es": 1, "de": 7, "it": 8, "sk": 9}
# the release voices: bl_languages.txt's rows with a voice key, in its order, from ssa_engine.h's SSA_RELEASE_FIRST
sys.path.insert(0, os.path.join(REPO, "src", "csrc", "blazie"))
import gen_languages  # noqa: E402
RELEASE_FIRST = 10
RELEASE_ROWS = [r for r in gen_languages.rows()[0] if r["voice"].startswith("blazie_")]
AICOM = os.path.join(REPO, "firmware", "aicom-accent-sa")
SPEAKOUT_HEX = os.path.join(REPO, "firmware", "gw-micro-speakout", "SPEAKOUT.HEX")
MINI_DVC = os.path.join(REPO, "firmware", "aicom-accent-mini", "SPKEMS.DVC")
# the Mockingboards' files: local copies (never committed), imported here as the app's data folder has them, and the
# same folder handed over as the built-in copies (the APK's assets/sweet-micro)
MB_BUILTIN = os.path.join(REPO, "firmware", "sweet-micro-mockingboard")
# the SmarTalk's TSR: in the repository under its own notice (never in the APK), so its cases always run
ST_EXE = os.path.join(REPO, "firmware", "automated-functions-smartalk", "S_TALK.EXE")
# the SynPhonix's VEST.COM: the repository's copy (its serial 99999999), so its cases always run; imported here as the
# app's data folder has it, and the same file handed over as the built-in copy (the APK's assets/synphonix)
SP_COM = os.path.join(REPO, "firmware", "artic-synphonix", "VEST.COM")
# the Super Voice's program: a local copy (never committed, never in the APK: imported only), imported here as the
# app's data folder would have it
SV_BIN = os.path.join(REPO, "firmware", "speech-systems-super-voice", "SUPERTOK.BIN")
MB_BIN = os.path.join(MB_BUILTIN, "mockingboard-tts-1.1.bin")
MB_BIN_EARLY = os.path.join(MB_BUILTIN, "mockingboard-tts-early.bin")
MB_SHA256 = "88e1e90f1e76b7afa2f370db3c3bf34892c9621b5360304359242570b41bdfae"    # mb_host.h's MB_SHA256
MB_SHA256S = {5: MB_SHA256, 6: "c7c049b1b61792719e21e461a2a8c25fc32c12882c81305814a3dc67af6e5835"}  # ... _EARLY
# the disk images in MOCKINGBOARD_DISKS (run_tests.py's names): the toolkit (1.1), Mockingboard disks 1 (the early
# text-to-speech) and 2 (the same program, other rules: refused)
MB_DISK_NAMES = ("Sweet Micro Systems Mockingboard Developers toolkit 1984.dsk", "mockingboard1.dsk",
                 "mockingboard2.dsk")
SPEAKOUT_SHA256 = "1c6930c8c6aed0550bc267c14032f9195b450ed95de606f2fa9727e2b7eb1eb1"   # its README's

# The Accent-mini's cases: test_android_native.c's mini_cases, in the same order -- (name, text, the app's rate and
# pitch sliders, the request's rate and pitch percentages, volume, inflection, blocks before a stop).  One unit kept.
HELLO_M = "Hello there. This is the Accent-mini, speaking on a phone."
MINI_CASES = [
    ("m-default", HELLO_M, 50, 50, 100, 100, 100, 1, 0),
    ("m-fast", HELLO_M, 50, 50, 200, 100, 100, 1, 0),
    ("m-sliders", HELLO_M, 70, 80, 100, 100, 150, 1, 0),
    ("m-pitch-100", "B", 50, 50, 100, 100, 100, 1, 0),
    ("m-pitch-150", "B", 50, 50, 100, 150, 100, 1, 0),
    ("m-pitch-75", "B", 50, 50, 100, 75, 100, 1, 0),
    ("m-stopped", LONG, 50, 50, 100, 100, 100, 1, 8),
    ("m-after-stop", "Next message, $3.50.", 50, 50, 100, 100, 100, 1, 0),
    ("m-monotone", HELLO_M, 50, 50, 100, 100, 100, 0, 0),
]

# The Speak-Out's cases: test_android_native.c's speakout_cases, in the same order -- (name, text, the app's rate and
# pitch sliders, the request's rate and pitch percentages, volume, tone, join, short pauses, sample rate, pull size,
# blocks before a stop).  One unit across them, as the app keeps one.
HELLO_S = "Hello there. This is the Speak-Out, speaking on a phone."
SETTINGS_S = "One. Two, three! Four? Five, $3.50."
SPEAKOUT_CASES = [
    ("s-default", HELLO_S, 50, 50, 100, 100, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-default-97", HELLO_S, 50, 50, 100, 100, 100, 8, 1, 1, 22050, 97, 0),
    ("s-fast", HELLO_S, 50, 50, 200, 100, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-sliders", HELLO_S, 70, 80, 100, 100, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-settings", SETTINGS_S, 50, 50, 100, 100, 100, 0, 0, 0, 22050, 4096, 0),
    ("s-pitch-100", "B", 50, 50, 100, 100, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-pitch-150", "B", 50, 50, 100, 150, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-pitch-75", "B", 50, 50, 100, 75, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-pitch-120", "B", 50, 50, 100, 120, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-pitch-100-again", "B", 50, 50, 100, 100, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-stopped", LONG, 50, 50, 100, 100, 100, 8, 1, 1, 22050, 4096, 8),
    ("s-after-stop", "Next message.", 50, 50, 100, 100, 100, 8, 1, 1, 22050, 4096, 0),
    ("s-volume-150", HELLO_S, 50, 50, 100, 100, 150, 8, 1, 1, 22050, 4096, 0),
    ("s-11k", HELLO_S, 50, 50, 100, 100, 100, 8, 1, 1, 11025, 4096, 0),
]
ROMS = ("u2.BIN", "u3.BIN", "u4.BIN")

# The Mockingboard's cases: test_android_native.c's mb_cases, in the same order -- (name, text, the app's rate and
# pitch sliders, the request's rate and pitch percentages, volume, numbers, sample rate, pull size, blocks before a
# stop).  One unit across them, as the app keeps one.
HELLO_MB = "Hello there. This is the Mockingboard, speaking on a phone."
MB_CASES = [
    ("mb-default", HELLO_MB, 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("mb-default-97", HELLO_MB, 50, 50, 100, 100, 100, 1, 22050, 97, 0),
    ("mb-fast", HELLO_MB, 50, 50, 200, 100, 100, 1, 22050, 4096, 0),
    ("mb-sliders", HELLO_MB, 70, 80, 100, 100, 100, 1, 22050, 4096, 0),
    ("mb-pitch-100", "B", 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("mb-pitch-150", "B", 50, 50, 100, 150, 100, 1, 22050, 4096, 0),
    ("mb-pitch-75", "B", 50, 50, 100, 75, 100, 1, 22050, 4096, 0),
    ("mb-pitch-120", "B", 50, 50, 100, 120, 100, 1, 22050, 4096, 0),
    ("mb-pitch-100-again", "B", 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("mb-num", NUM_TEXTS["en"], 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("mb-num-off", NUM_TEXTS["en"], 50, 50, 100, 100, 100, 0, 22050, 4096, 0),
    ("mb-stopped", LONG, 50, 50, 100, 100, 100, 1, 22050, 4096, 8),
    ("mb-after-stop", "Next message.", 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("mb-volume-150", HELLO_MB, 50, 50, 100, 100, 150, 1, 22050, 4096, 0),
    ("mb-11k", HELLO_MB, 50, 50, 100, 100, 100, 1, 11025, 4096, 0),
]

# The SmarTalk's cases: test_android_native.c's st_cases, in the same order, as the Mockingboard's.  One unit across
# them, as the app keeps one.
HELLO_ST = "Hello there. This is the SmarTalk, speaking on a phone."
ST_CASES = [
    ("st-default", HELLO_ST, 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("st-default-97", HELLO_ST, 50, 50, 100, 100, 100, 1, 22050, 97, 0),
    ("st-fast", HELLO_ST, 50, 50, 200, 100, 100, 1, 22050, 4096, 0),
    ("st-sliders", HELLO_ST, 70, 80, 100, 100, 100, 1, 22050, 4096, 0),
    ("st-pitch-100", "B", 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("st-pitch-150", "B", 50, 50, 100, 150, 100, 1, 22050, 4096, 0),
    ("st-pitch-75", "B", 50, 50, 100, 75, 100, 1, 22050, 4096, 0),
    ("st-pitch-120", "B", 50, 50, 100, 120, 100, 1, 22050, 4096, 0),
    ("st-pitch-100-again", "B", 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("st-num", NUM_TEXTS["en"], 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("st-num-off", NUM_TEXTS["en"], 50, 50, 100, 100, 100, 0, 22050, 4096, 0),
    ("st-stopped", LONG, 50, 50, 100, 100, 100, 1, 22050, 4096, 8),
    ("st-after-stop", "Next message.", 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("st-volume-150", HELLO_ST, 50, 50, 100, 100, 150, 1, 22050, 4096, 0),
    ("st-11k", HELLO_ST, 50, 50, 100, 100, 100, 1, 11025, 4096, 0),
]

# The SynPhonix's cases: test_android_native.c's sp_cases, in the same order, as the SmarTalk's.  One unit across them.
HELLO_SP = "Hello there. This is the Artic SynPhonix, speaking on a phone."
SP_CASES = [(c[0].replace("st-", "sp-", 1), HELLO_SP if c[1] == HELLO_ST else c[1]) + tuple(c[2:]) for c in ST_CASES]

# The Accent-PC's cases: test_android_native.c's accent_cases, in the same order -- (name, text, the app's rate and
# pitch sliders, the request's rate and pitch percentages, the engine volume, inflection, sample rate, pull size,
# blocks before a stop).  Each is a unit of its own on both sides.
HELLO_A = "Hello there. This is the Accent SA, speaking on a phone."
LONG_A = ("This is a long message for the stop test, with a comma or two, that keeps going well past the moment the "
          "harness says stop. It has a second sentence as well.")
NUMBERS_A = "You owe $1234.50 for 3 items: 100 percent, the 21st of 1,000,000 and -2.5 degrees."
TEXT_A = "It\u2019s \u201cquoted\u201d \u2013 see ~/code\u2026 \u00a32.63, 5 \u20ac and caf\u00e9\tend \U0001F389"
CAP_A = "B"
ACCENT_CASES = [
    ("a-default", HELLO_A, 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("a-default-97", HELLO_A, 50, 50, 100, 100, 100, 1, 22050, 97, 0),
    ("a-fast", HELLO_A, 50, 50, 200, 100, 100, 1, 22050, 4096, 0),
    ("a-slow-low", HELLO_A, 30, 50, 100, 50, 100, 1, 22050, 4096, 0),
    ("a-sliders", HELLO_A, 70, 80, 100, 100, 100, 1, 22050, 4096, 0),
    ("a-numbers", NUMBERS_A, 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("a-text", TEXT_A, 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("a-pitch-100", CAP_A, 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("a-pitch-150", CAP_A, 50, 50, 100, 150, 100, 1, 22050, 4096, 0),
    ("a-pitch-75", CAP_A, 50, 50, 100, 75, 100, 1, 22050, 4096, 0),
    ("a-pitch-120", CAP_A, 50, 50, 100, 120, 100, 1, 22050, 4096, 0),     # a raise that would land on the same step
    ("a-pitch-100-again", CAP_A, 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("a-stopped", LONG_A, 50, 50, 100, 100, 100, 1, 22050, 4096, 5),
    ("a-after-stop", "Next message.", 50, 50, 100, 100, 100, 1, 22050, 4096, 0),
    ("a-volume-150", HELLO_A, 50, 50, 100, 100, 150, 1, 22050, 4096, 0),
    ("a-monotone", HELLO_A, 50, 50, 100, 100, 100, 0, 22050, 4096, 0),
    ("a-11k", HELLO_A, 50, 50, 100, 100, 100, 1, 11025, 4096, 0),
]
# The front end's text, against the driver's (currencies, _clean, strip, _numbers): numbers and money in every shape
# the regexes treat differently, and the characters _clean maps
TEXTS = [
    "100", "1,234,567.", "3.5.", "192.168.0.1", "1st 2nd 3rd 4th 11th 12th 21st 22nd 101st 1000000th 3RD", "-5 and 5-3",
    "1,2345 and 1234,567", "1,234,567.x", "1,234.56a", "0.5 .5 00012 0", "12345678901234567890 and 1,000,000,000,000",
    "$5 $1234.50 $1,234,567.89 $.50 $5, $0012 $1234567890123456 $12,34", "room 12a b12 12_3 x.5 5.x",
    "\u00a32.63 \u20ac5 5 \u20ac 50\u00a2 \u00a51000 a\u00a33 \u00a3 alone", "caf\u00e9 \u00f1 \u00e7a \u00fc\u00f6 \u00e0\u00e8\u00e1",
    "tabs\tand\nnewlines\x07 and ~tilde~ \x7f", "  leading and trailing  ", "", "...", "\u2014 \u2013 \u2018q\u2019 \u201cw\u201d \u2026 \u00bf\u00a1",
    "The 3rd of May, 2026 at 10:30, 99.9% of 7,000 people.", "Version 2.0.1, 3.14159 and 1,000.5",
]


def fnv(data):
    h = 1469598103934665603
    for b in data:
        h = ((h ^ b) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return "%016x" % h


def to100(ssip):                                    # sd_ssi263.c's to100
    return max(0, min(100, (ssip + 100) // 2))


def ssip_from_percent(p):                           # ssa_map.c's
    return 0 if p <= 0 or p == 100 else max(-100, min(100, int(math.floor(50.0 * math.log2(p / 100.0) + 0.5))))


def on_top(slider, percent):                        # ssa_map.c's ssa_rate / ssa_pitch: the request on the slider
    return max(0, min(100, max(0, min(100, slider)) + to100(ssip_from_percent(percent)) - 50))


def accent_step(p):                                 # as_voice.c's accent_pitch: the driver's _accent_pitch
    p = max(0, min(100, p))
    return int(p * 5 / 50 + 0.5) if p <= 50 else 5 + int((p - 50) * 4 / 50 + 0.5)


def accent_pitch(slider, percent):                  # ssa_engine.c's ssa_accent_pitch: at least one step moved
    p, base = on_top(slider, percent), accent_step(slider)
    if percent > 100:
        while p < 100 and accent_step(p) == base:
            p += 1
    elif 0 < percent < 100:
        while p > 0 and accent_step(p) == base:
            p -= 1
    return p


def speakout_step(p):                               # so_voice.c's box_pitch: the driver's _box_pitch
    p = max(0, min(100, p))
    return int(p * 3 / 50.0 + 0.5) if p <= 50 else 3 + int((p - 50) * 6 / 50.0 + 0.5)


def step_pitch(slider, percent, step):              # ssa_engine.c's ssa_step_pitch: at least one step moved
    p, base = on_top(slider, percent), step(max(0, min(100, slider)))
    if percent > 100:
        while p < 100 and step(p) == base:
            p += 1
    elif 0 < percent < 100:
        while p > 0 and step(p) == base:
            p -= 1
    return p


def accent_level():
    """SSA_ACCENT_LEVEL, from ssa_engine.h (one place)"""
    m = re.search(r"#define SSA_ACCENT_LEVEL (\d+)", open(os.path.join(CPP, "ssa_engine.h"), encoding="utf-8").read())
    return int(m.group(1))


# ---- the reference: bl_voice, as sd_ssi263 drives it --------------------------------------------------------------
class Ref:
    def __init__(self, lib, data, lang, run_ahead=0, numbers_fn=None):
        """lang: FILES's key -- the unit made as voices.c makes it (its code page; the host's no_echo for it/sk).
        True / False: Spanish / English, as before 0.8 (test_wheel.py and test_volume_headroom.py call it so)."""
        if isinstance(lang, bool):
            lang = "es" if lang else "en"
        fw, st = FILES[lang]
        err = ctypes.create_string_buffer(256)
        self.lib = lib
        self.run_ahead = run_ahead
        self.numbers_fn = numbers_fn            # bl_numbers, from a library that has it: say(numbers=...) sets it
        self.v = lib.blv_create(os.path.join(data, fw).encode(), os.path.join(data, st).encode(), ENCODING[lang],
                                22050.0, 1, 0, err, 256)
        if not self.v:
            sys.exit("reference boot failed: %s" % err.value)
        if lang in NO_ECHO:
            lib.bh_set_int(lib.blv_host(self.v), b"no_echo", 1)

    def say(self, text, rate, pitch, blocks, volume=100, numbers=None):
        lib = self.lib
        lib.blv_set(self.v, to100(rate), to100(pitch), 7, volume, 1)
        lib.blv_set_run_ahead(self.v, self.run_ahead)
        if numbers is not None:
            lib.blv_set_numbers(self.v, self.numbers_fn if numbers else None)
        lib.blv_speak(self.v, text.encode("utf-8"))
        pcm, done, out, n_blocks = ctypes.POINTER(ctypes.c_short)(), ctypes.c_int(0), [], 0
        while not done.value:
            n = lib.blv_render(self.v, ctypes.byref(pcm), ctypes.byref(done))
            if n:
                out.append(ctypes.string_at(pcm, 2 * n))
                n_blocks += 1
                if blocks is not None and n_blocks == blocks and not done.value:
                    lib.blv_cancel(self.v)
                    break
        return b"".join(out)


def load_reference(lib_path, chip_path):
    """The desktop reference library.  It must be the shipping kind -- the Braille Lite on MAME's Z180 -- never a
    z180emu build (a legacy bl.dll left in nvda/dist would compare the app's MAME engine with the old core)."""
    from tools import check_no_gpl
    hits = check_no_gpl.check(lib_path)[0]
    if hits:
        sys.exit("the reference library is not the shipping MAME build: %s" % hits[0])
    if chip_path:
        ctypes.CDLL(chip_path)                      # bl.dll imports ssi263.dll: load that copy first
    lib = ctypes.CDLL(lib_path)
    lib.blv_create.restype = ctypes.c_void_p
    lib.blv_create.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_double, ctypes.c_int,
                               ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    lib.blv_set.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 5
    lib.blv_speak.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.blv_render.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_short)),
                               ctypes.POINTER(ctypes.c_int)]
    lib.blv_cancel.argtypes = [ctypes.c_void_p]
    lib.blv_destroy.argtypes = [ctypes.c_void_p]
    lib.blv_set_run_ahead.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.blv_host.restype = ctypes.c_void_p
    lib.blv_host.argtypes = [ctypes.c_void_p]
    lib.bh_set_int.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    return lib


ONLY = [b for b in os.environ.get("SSI263_ANDROID_TEST_ONLY", "").split(",") if b]


def block(name):
    """The block runs: every block, unless SSI263_ANDROID_TEST_ONLY names some."""
    return not ONLY or name in ONLY


def has_lang(data, lang):
    return all(os.path.isfile(os.path.join(data, f)) for f in FILES[lang])


def reference(lib, data, run_ahead=True, pcms=None):
    """{case: (samples, fnv)}; with pcms (a dict), each case's PCM bytes are kept there too (test_import_native.py
    compares the speech itself, not only its length)"""
    ref = Ref(lib, data, "en")
    got = {}

    def keep(name, pcm):
        got[name] = (len(pcm) // 2, fnv(pcm))
        if pcms is not None:
            pcms[name] = pcm
    for name, text, rate, pitch, blocks in CASES if block("bl") else ():
        keep(name, ref.say(text, rate, pitch, blocks))
    lib.blv_destroy(ref.v)
    # 0.8's units, each on fresh units: the sentence (no number words: they read their own) and the import's probe
    for lang, text, probe in LANGS if block("lang") else ():
        if not has_lang(data, lang):
            continue
        for name, said in ((lang, text), (lang + "-probe", probe)):
            unit = Ref(lib, data, lang)
            keep(name, unit.say(said, 0, 0, None))
            lib.blv_destroy(unit.v)
    ra = Ref(lib, data, "en", run_ahead=1) if run_ahead and block("ra") else None
    for name, text, rate, pitch, blocks in RA_CASES if ra else ():
        keep(name, ra.say(text, rate, pitch, blocks))
    if ra:
        lib.blv_destroy(ra.v)
    if block("bl") and has_lang(data, "es"):
        es = Ref(lib, data, "es")
        keep("spanish", es.say(SPANISH, 0, 0, None))
        lib.blv_destroy(es.v)
    return got


def numbers_reference(lib_path, data):
    """The num- cases: bl_voice with the number words on and off, each on a fresh unit -- from lib_path, which
    must carry bl_numbers beside bl_voice (the whole reference from that one library: bl_voice frees what bl_numbers
    returns).  None when it is not there."""
    if not os.path.isfile(lib_path):
        return None
    lib = load_reference(lib_path, None)
    if not hasattr(lib, "bl_numbers"):
        return None
    lib.blv_set_numbers.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    fn = ctypes.cast(lib.bl_numbers, ctypes.c_void_p)
    got = {}
    for lang in ("en", "es"):
        if not all(os.path.isfile(os.path.join(data, f)) for f in FILES[lang]):
            continue
        for name, on in (("num-" + lang, 1), ("num-%s-off" % lang, 0)):
            ref = Ref(lib, data, lang, numbers_fn=fn)
            pcm = ref.say(NUM_TEXTS[lang], 0, 0, None, numbers=on)
            got[name] = (len(pcm) // 2, fnv(pcm))
            lib.blv_destroy(ref.v)
    return got


def trillions_heard(label, got):
    """The trillion guard (#53): a folding unit (German, Hungarian) says 13 digits as the guard's digit-at-a-time text,
    with "Read numbers as words" on; the Russian unit, which reads trillions, the same on and off.  Each when here."""
    bad = 0
    for lang, other, what in (("de", "digits", "the German unit"), ("hu", "digits", "the Hungarian unit"),
                              ("ru", "off", "the Russian unit (reads trillions)")):
        on, against = got.get("trill-%s-on" % lang), got.get("trill-%s-%s" % (lang, other))
        if on is None and against is None:
            print("skip  %-8s %s: not here" % (label, what))
            continue
        ok = on is not None and against is not None and on == against
        print("%-5s %-8s trill-%s-on = trill-%s-%s (%s: 1001000000000 %s)" % (
            "ok" if ok else "FAIL", label, lang, lang, other, what,
            "a digit at a time" if other == "digits" else "its own reading, guard or not"))
        bad += not ok
    return bad


def numbers_heard(label, got):
    """The number words heard: on and off (each on a fresh unit) sound different, in each language spoken."""
    bad = 0
    for lang in ("en", "es"):
        on, off = got.get("num-" + lang), got.get("num-%s-off" % lang)
        if lang == "es" and on is None and off is None:
            continue
        ok = on is not None and off is not None and on[1] != off[1]
        print("%-5s %-8s num-%s differs from num-%s-off (the number words heard)" % ("ok" if ok else "FAIL", label,
                                                                                     lang, lang))
        bad += not ok
    return bad


# ---- the Accent-PC's reference: the NVDA driver (accent_reference.py) -----------------------------------------------
def accent_reference():
    level = accent_level()
    speech = []
    for name, text, rate, pitch, req_rate, req_pitch, volume, inflection, sample_rate, chunk, stop in ACCENT_CASES:
        speech.append(dict(name=name, text=text, rate=on_top(rate, req_rate), offset=accent_pitch(pitch, req_pitch) - 50,
                           inflection=100 if inflection else 0, volume=volume * level // 100,
                           sample_rate=sample_rate, blocks=stop))
    tmp = tempfile.mkdtemp(prefix="ssi263-accent-ref-")
    try:
        path = os.path.join(tmp, "cases.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"speech": speech, "texts": TEXTS}, f)
        env = dict(os.environ, SSI263_ACCENT_SA_CORE="c", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, os.path.join(HERE, "accent_reference.py"), path], capture_output=True,
                           text=True, env=env)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode:
        sys.exit("accent_reference.py failed (%d): %s" % (r.returncode, (r.stdout + r.stderr).strip()[-2000:]))
    got = parse(r.stdout)
    texts = {int(k): v for k, v in re.findall(r"^text (\d+) ([0-9a-f]*)$", r.stdout, re.M)}
    return got, texts


# ---- the Speak-Out's reference: so_voice driven directly ---------------------------------------------------------
def speakout_settings(rate, pitch, req_rate, req_pitch):
    """The app's mapping, computed here: (so_voice's rate, its pitch setting, the capital's offset)."""
    return on_top(rate, req_rate), pitch, step_pitch(pitch, req_pitch, speakout_step) - max(0, min(100, pitch))


def speakout_reference(exe, cases=None):
    lines = []
    for name, text, rate, pitch, rr, rp, volume, tone, join, short, sr, chunk, stop in cases or SPEAKOUT_CASES:
        r, p, off = speakout_settings(rate, pitch, rr, rp)
        lines.append("%s %d %d %d %d %d %d %d %d %d %s\n" % (name, sr, r, p, tone, volume, join, short, off, stop,
                                                           text.encode("utf-8").hex()))
    out = subprocess.run([exe, "--so-direct", SPEAKOUT_HEX], input="".join(lines), capture_output=True, text=True)
    if out.returncode:
        sys.exit("test_android_native --so-direct failed (%d): %s" % (out.returncode, out.stderr.strip()))
    return parse(out.stdout)


# ---- the Accent-mini's reference: am_voice driven directly ---------------------------------------------------------
def mini_reference(exe):
    level, lines = accent_level(), []
    for name, text, rate, pitch, rr, rp, volume, infl, stop in MINI_CASES:
        slider = max(0, min(100, pitch))
        lines.append("%s %d 22050 %d %d %d %d 1 5 %d %d %s\n" % (
            name, infl, on_top(rate, rr), slider, 100 if infl else 0, volume * level // 100,
            accent_pitch(pitch, rp) - slider, stop, text.encode("utf-8").hex()))
    out = subprocess.run([exe, "--am-direct", MINI_DVC], input="".join(lines), capture_output=True, text=True)
    if out.returncode:
        sys.exit("test_android_native --am-direct failed (%d): %s" % (out.returncode, out.stderr.strip()))
    return parse(out.stdout)


def mini_capitals(label, got):
    """The Accent-mini's capital (one kept unit, as the Speak-Out's: its return is the reference's, compared above)."""
    bad = 0
    for name in ("m-pitch-150", "m-pitch-75"):
        ok = got.get(name) is not None and got.get(name)[1] != (got.get("m-pitch-100") or (0, None))[1]
        print("%-5s %-8s %s sounds different from m-pitch-100" % ("ok" if ok else "FAIL", label, name))
        bad += not ok
    return bad


# ---- the Mockingboard's reference: mb_voice driven directly ------------------------------------------------------
def mb_step(p):                                     # mb_voice.c's mbv_pitch_step: its inflection 0-26 (50 = 8)
    p = max(0, min(100, p))
    return int(p * 8 / 50.0 + 0.5) if p <= 50 else 8 + int((p - 50) * 18 / 50.0 + 0.5)


def mb_reference(exe, data, cases=None, prefix="mb"):
    """The app's mapping, computed here as the Speak-Out's: the request's rate on the slider, the slider's pitch as the
    setting and the request's as a capital's offset, moved at least one of the inflection's steps.  data: the voice's
    firmware file; prefix "mbe" names the early voice's cases."""
    lines = []
    for name, text, rate, pitch, rr, rp, volume, numbers, sr, chunk, stop in cases or MB_CASES:
        slider = max(0, min(100, pitch))
        lines.append("%s %d %d %d %d %d %d %d %s\n" % (prefix + name[2:], sr, on_top(rate, rr), slider, volume,
                                                     numbers, step_pitch(pitch, rp, mb_step) - slider, stop,
                                                     text.encode("utf-8").hex()))
    out = subprocess.run([exe, "--mb-direct", data], input="".join(lines), capture_output=True, text=True)
    if out.returncode:
        sys.exit("test_android_native --mb-direct failed (%d): %s" % (out.returncode, out.stderr.strip()))
    return parse(out.stdout)


# ---- the SmarTalk's reference: st_voice driven directly ----------------------------------------------------------
def st_step(p):                                     # st_voice.c's stv_step: the TSR's pitch digit 0-9 (50 = 5)
    p = max(0, min(100, p))
    return int(p * 5 / 50.0 + 0.5) if p <= 50 else 5 + int((p - 50) * 4 / 50.0 + 0.5)


def st_reference(exe, cases=None):
    """The app's mapping, computed here as the Mockingboard's: the request's rate on the slider, the slider's pitch as
    the setting and the request's as a capital's offset, moved at least one of the TSR's ten steps; the TSR's own
    tone (I, 8) and its inflection on (the app's Inflection, on by default)."""
    lines = []
    for name, text, rate, pitch, rr, rp, volume, numbers, sr, chunk, stop in cases or ST_CASES:
        slider = max(0, min(100, pitch))
        lines.append("%s %d %d %d 8 %d 1 %d %d %d %s\n" % (name, sr, on_top(rate, rr), slider, volume, numbers,
                                                          step_pitch(pitch, rp, st_step) - slider, stop,
                                                          text.encode("utf-8").hex()))
    out = subprocess.run([exe, "--st-direct", ST_EXE], input="".join(lines), capture_output=True, text=True)
    if out.returncode:
        sys.exit("test_android_native --st-direct failed (%d): %s" % (out.returncode, out.stderr.strip()))
    return parse(out.stdout)


def st_heard(label, got):
    """The SmarTalk's capitals (one kept unit, checked as the Mockingboard's) and its number words: on and off sound
    different."""
    bad = capitals(label, got, "st")
    on, off = got.get("st-num"), got.get("st-num-off")
    ok = on is not None and off is not None and on[1] != off[1]
    print("%-5s %-8s st-num differs from st-num-off (the number words heard)" % ("ok" if ok else "FAIL", label))
    bad += not ok
    # the built-in copy (the GitHub APK's assets/smartalk): used with no import, an imported one over it, and a changed
    # copy refused; its "Hello." is compared with the probe's above (want["st-builtin"])
    out = got.get("_out", "")
    src = re.search(r"^st-source (\d) (\d)$", out, re.M)
    ok = bool(src) and src.groups() == ("2", "1")
    print("%-5s %-8s st: its built-in copy used with no import, an imported one over it (source %s)" % (
        "ok" if ok else "FAIL", label, " then ".join(src.groups()) if src else "not reported"))
    bad += not ok
    ref = re.search(r"^st-refused (\d)$", out, re.M)
    ok = bool(ref) and ref.group(1) == "1"
    print("%-5s %-8s st: a copy with one byte changed refused as its built-in copy" % ("ok" if ok else "FAIL", label))
    return bad + (not ok)


def st_import_cases(exe, tmp):
    """The SmarTalk's S_TALK.EXE known by its sha256 (SSA_SMARTALK, 28) and written as it came; one byte changed, not"""
    bad = 0
    out = os.path.join(tmp, "st.out")
    data = open(ST_EXE, "rb").read()
    for label, b, code in (("S_TALK.EXE", data, 28), ("S_TALK.EXE, one byte changed", data[:100] +
                                                      bytes([data[100] ^ 1]) + data[101:], None)):
        src = os.path.join(tmp, "st.in")
        open(src, "wb").write(b)
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", src, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        got = int(m.group(1)) if m else None
        ok = got == code and open(out, "rb").read() == data if code is not None else bool(m) and got != 28
        print("%-5s import   %s (the SmarTalk's): %s" % ("ok" if ok else "FAIL", label,
                                                         m.group(0) if m else r.stdout + r.stderr))
        bad += not ok
    return bad


# ---- the Super Voice's reference: sv_voice driven directly ---------------------------------------------------------
HELLO_SV = "Hello there. This is the Speech Systems Super Voice, speaking on a phone."
# test_android_native.c's sv_cases, in the same order: the SynPhonix's, less its number cases (the program reads its
# own numbers: the app sends it no number words)
SV_CASES = [(c[0].replace("sp-", "sv-", 1), HELLO_SV if c[1] == HELLO_SP else c[1]) + tuple(c[2:]) for c in SP_CASES
            if c[0] != "sp-num-off"]


def sv_step(p):                                     # sv_voice.c's svv_pitch_step: the inflection level, ^IT 1-32
    p = max(0, min(100, p))
    return 1 + int(p * 13 / 50.0 + 0.5) if p <= 50 else 14 + int((p - 50) * 18 / 50.0 + 0.5)


def sv_reference(exe, cases=None):
    """The app's mapping, as the SynPhonix's: the request's rate on the slider, the slider's pitch as the setting and
    the request's as a capital's offset, moved at least one of the program's inflection levels; its numbers its own."""
    lines = []
    for name, text, rate, pitch, rr, rp, volume, _numbers, sr, chunk, stop in cases or SV_CASES:
        slider = max(0, min(100, pitch))
        lines.append("%s %d %d %d %d 0 %d %d %s\n" % (name, sr, on_top(rate, rr), slider, volume,
                                                      step_pitch(pitch, rp, sv_step) - slider, stop,
                                                      text.encode("utf-8").hex()))
    out = subprocess.run([exe, "--sv-direct", SV_BIN], input="".join(lines), capture_output=True, text=True)
    if out.returncode:
        sys.exit("test_android_native --sv-direct failed (%d): %s" % (out.returncode, out.stderr.strip()))
    return parse(out.stdout)


def sv_import_cases(exe, tmp):
    """The Super Voice's program known (SSA_SUPERVOICE, 30) from itself and from a Color Computer disk holding it
    (tools/check_sv_voice.py make_disk), the program alone written; a changed program, and the SynPhonix's VEST.COM,
    not"""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    from check_sv_voice import make_disk
    bad = 0
    out = os.path.join(tmp, "sv.out")
    prog = open(SV_BIN, "rb").read()
    for label, b, code in (("SUPERTOK.BIN", prog, 30), ("SUPERV.DSK (a disk holding it)", make_disk(prog, [33, 34, 5, 60, 41]), 30),
                           ("SUPERTOK.BIN with a byte changed", prog[:9] + bytes([prog[9] ^ 1]) + prog[10:], None),
                           ("VEST.COM (not the Super Voice)", open(SP_COM, "rb").read(), None)):
        src = os.path.join(tmp, "sv.in")
        open(src, "wb").write(b)
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", src, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        got = int(m.group(1)) if m else None
        ok = got == code and open(out, "rb").read() == prog if code is not None else bool(m) and got != 30
        print("%-5s import   %s (the Super Voice's): %s" % ("ok" if ok else "FAIL", label,
                                                            m.group(0) if m else r.stdout + r.stderr))
        bad += not ok
    return bad


# ---- the SynPhonix's reference: sp_voice driven directly --------------------------------------------------------
def sp_step(p):                                     # sp_voice.c's spv_pitch_offset: VEST's step, 6 each way (50 = 0)
    p = max(0, min(100, p))
    return int((p - 50) * 6 / 50.0 + 0.5) if p >= 50 else -int((50 - p) * 6 / 50.0 + 0.5)


def sp_reference(exe, cases=None):
    """The app's mapping, computed here as the SmarTalk's: the request's rate on the slider, the slider's pitch as the
    setting and the request's as a capital's offset, moved at least one of VEST's thirteen steps; its inflection on
    (the app's Inflection, on by default)."""
    lines = []
    for name, text, rate, pitch, rr, rp, volume, numbers, sr, chunk, stop in cases or SP_CASES:
        slider = max(0, min(100, pitch))
        lines.append("%s %d %d %d %d 1 %d %d %d %s\n" % (name, sr, on_top(rate, rr), slider, volume, numbers,
                                                        step_pitch(pitch, rp, sp_step) - slider, stop,
                                                        text.encode("utf-8").hex()))
    out = subprocess.run([exe, "--sp-direct", SP_COM], input="".join(lines), capture_output=True, text=True)
    if out.returncode:
        sys.exit("test_android_native --sp-direct failed (%d): %s" % (out.returncode, out.stderr.strip()))
    return parse(out.stdout)


def sp_heard(label, got):
    """The SynPhonix's capitals and number words, as the SmarTalk's; its built-in copy used with no import, an
    imported one over it, and a changed copy refused (only the repository's is built in)."""
    bad = capitals(label, got, "sp")
    on, off = got.get("sp-num"), got.get("sp-num-off")
    ok = on is not None and off is not None and on[1] != off[1]
    print("%-5s %-8s sp-num differs from sp-num-off (the number words heard)" % ("ok" if ok else "FAIL", label))
    bad += not ok
    out = got.get("_out", "")
    src = re.search(r"^sp-source (\d) (\d)$", out, re.M)
    ok = bool(src) and src.groups() == ("2", "1")
    print("%-5s %-8s sp: its built-in copy used with no import, an imported one over it (source %s)" % (
        "ok" if ok else "FAIL", label, " then ".join(src.groups()) if src else "not reported"))
    bad += not ok
    ref = re.search(r"^sp-refused (\d)$", out, re.M)
    ok = bool(ref) and ref.group(1) == "1"
    print("%-5s %-8s sp: a copy with one byte changed refused as its built-in copy" % ("ok" if ok else "FAIL", label))
    return bad + (not ok)


def sp_import_cases(exe, tmp):
    """The SynPhonix's VEST.COM known by its content (SSA_SYNPHONIX, 29) and written as it came: the repository's copy
    and a copy with another card's serial alike; a copy whose banner is not VEST 1.60's, and the SmarTalk's TSR, not"""
    bad = 0
    out = os.path.join(tmp, "sp.out")
    data = open(SP_COM, "rb").read()
    # another card's copy as it really differs: its ENCODED serial -- what the card check reads (sp_host.c sph_card_key)
    # -- changed as tools/check_synphonix_host.py's other_copy does, and the banner's printed serial too.  The banner
    # alone, as this was, never changed what the import keys on (the 0.9.5 audit)
    sys.path.insert(0, os.path.join(REPO, "src", "hosts"))
    import synphonix
    image = bytearray(data)
    at = synphonix._find_serial(image)
    image[at] = (((image[at] - 0xA7 - 0x30 + 1) % 10) + 0x30 + 0xA7) & 0xFF
    other = bytes(image).replace(b"S/N 999999", b"S/N 123456")
    for label, b, code in (("VEST.COM", data, 29), ("VEST.COM with another card's serial", other, 29),
                           ("VEST.COM, its banner another version's", data.replace(b"VEST Ver 1.60", b"VEST Ver 1.50"),
                            None),
                           ("S_TALK.EXE (not VEST)", open(ST_EXE, "rb").read(), None)):
        src = os.path.join(tmp, "sp.in")
        open(src, "wb").write(b)
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", src, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        got = int(m.group(1)) if m else None
        ok = got == code and open(out, "rb").read() == b if code is not None else bool(m) and got != 29
        print("%-5s import   %s (the SynPhonix's): %s" % ("ok" if ok else "FAIL", label,
                                                          m.group(0) if m else r.stdout + r.stderr))
        bad += not ok
    return bad


def mb_voices():
    """The Mockingboard voices whose file is here: [(the file, the cases' prefix, ssa_engine.h's index)]."""
    return [(f, p, v) for f, p, v in ((MB_BIN, "mb", 5), (MB_BIN_EARLY, "mbe", 6)) if os.path.isfile(f)]


def mb_want(exe):
    """Every Mockingboard voice's cases from mb_voice itself, each from a folder holding its file alone; its probe (a
    fresh unit's "Hello."), which its built-in copy must also say."""
    want = {}
    for f, p, v in mb_voices():
        want.update(mb_reference(exe, f, prefix=p))
        probe = mb_reference(exe, f, [("mb-probe", "Hello.", 50, 50, 100, 100, 100, 1, 22050, 4096, 0)], p)
        want[p + "-probe"] = want[p + "-builtin"] = probe[p + "-probe"]
    return want


def mb_heard(label, got, out=""):
    """Each Mockingboard's capitals (one kept unit, as the Speak-Out's: the same text twice in a row differs by the
    unit's own timing, so the pitch coming back is the reference's, compared above) and its number words: on and off
    sound different.  And the built-in copies (out: the program's output): each voice speaks from its own with no
    imported copy, an imported copy wins over it, and neither voice takes the other's file."""
    bad = 0
    for f, p, v in mb_voices():
        bad += capitals(label, got, p)
        on, off = got.get(p + "-num"), got.get(p + "-num-off")
        ok = on is not None and off is not None and on[1] != off[1]
        print("%-5s %-8s %s-num differs from %s-num-off (the number words heard)" % ("ok" if ok else "FAIL", label,
                                                                                    p, p))
        bad += not ok
        src = re.search(r"^mb-source %d (\d) (\d)$" % v, out, re.M)
        ok = bool(src) and src.groups() == ("2", "1")
        print("%-5s %-8s %s: its built-in copy used with no import, an imported one over it (source %s)" % (
            "ok" if ok else "FAIL", label, p, " then ".join(src.groups()) if src else "not reported"))
        bad += not ok
        ref = re.search(r"^mb-refused %d (\d)$" % v, out, re.M)
        ok = bool(ref) and ref.group(1) == "1"
        print("%-5s %-8s %s: the other Mockingboard's file refused as its built-in copy" % ("ok" if ok else "FAIL",
                                                                                           label, p))
        bad += not ok
    return bad


def mb_disks():
    """The Mockingboard disk images in MOCKINGBOARD_DISKS (paths.local; never in the repository): (the toolkit, disk 1,
    disk 2), each None when it is not there."""
    folder = repo_paths.lookup("MOCKINGBOARD_DISKS") or ""
    found = [os.path.join(folder, n) for n in MB_DISK_NAMES]
    return tuple(p if folder and os.path.isfile(p) else None for p in found)


def to_prodos(dos):
    """A DOS-order disk image in ProDOS order (mb_dsk.c's PRODOS_HALVES, test_mb_dsk.c's to_prodos)."""
    halves = ((0, 14), (13, 12), (11, 10), (9, 8), (7, 6), (5, 4), (3, 2), (1, 15))
    po = bytearray(len(dos))
    for t in range(35):
        for b in range(8):
            for h in range(2):
                at, frm = (t * 8 + b) * 512 + h * 256, (t * 16 + halves[b][h]) * 256
                po[at:at + 256] = dos[frm:frm + 256]
    return bytes(po)


def mb_import_cases(exe, tmp):
    """Each Mockingboard file as a user may bring it: taken by its sha256 (5: the 1.1 file, 6: the early one), written
    as it is; changed or cut, refused.  And the disk images, when MOCKINGBOARD_DISKS has them: the toolkit's gives the
    1.1 file, Mockingboard disk 1's the early one (DOS or ProDOS order, alone or in a zip, at its root or in a folder),
    written as a .bin import writes it; disk 2 and a blank disk refused with the disk reader's reason."""
    import hashlib
    import io
    import zipfile
    bad = 0

    def zipped(name, blob):
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(name, blob)
        with zipfile.ZipFile(io.BytesIO(zbuf.getvalue())) as z:
            return z.read(name)
    cases = []
    for path, code, label in ((MB_BIN, 5, "mockingboard-tts-1.1.bin"), (MB_BIN_EARLY, 6, "mockingboard-tts-early.bin")):
        if not os.path.isfile(path):
            continue
        data = open(path, "rb").read()
        flipped = bytearray(data)
        flipped[0x800] ^= 0x01
        cases += [(label, data, code, True),
                  ("a renamed copy of %s (speech.dat)" % label, data, code, True),
                  ("a zip's %s" % label, zipped("mb/" + label, data), code, True),
                  ("%s with one byte changed" % label, bytes(flipped), -1, None),
                  ("%s cut short" % label, data[:-1], -1, None)]
    toolkit, disk1, disk2 = mb_disks()
    if toolkit:
        dsk = open(toolkit, "rb").read()
        cases += [("the toolkit's .dsk", dsk, 5, True),
                  ("the toolkit's .dsk in ProDOS order (.po)", to_prodos(dsk), 5, True),
                  ("a zip's toolkit .dsk", zipped("toolkit.dsk", dsk), 5, True),
                  ("a blank 140 KB disk", bytes(len(dsk)), -7, None)]
    else:
        print("skip  the Mockingboard's disk import: no toolkit .dsk in MOCKINGBOARD_DISKS (paths.local)")
    if disk1:
        dsk = open(disk1, "rb").read()
        cases += [("Mockingboard disk 1's .dsk", dsk, 6, True),
                  ("Mockingboard disk 1's .dsk in ProDOS order (.po)", to_prodos(dsk), 6, True),
                  ("a zip's Mockingboard disk 1 .dsk, in a folder", zipped("apple/mockingboard1.dsk", dsk), 6, True)]
    if disk2:
        cases.append(("Mockingboard disk 2 (%s)" % os.path.basename(disk2), open(disk2, "rb").read(), -7, None))
    for name, blob, code, want in cases:
        src, out = os.path.join(tmp, "import.in"), os.path.join(tmp, "import.out")
        with open(src, "wb") as f:
            f.write(blob)
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", src, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        got = int(m.group(1)) if m else None
        written = open(out, "rb").read() if os.path.exists(out) else None
        ok = got == code
        if ok and want:                      # the known file of that voice, whatever its source
            ok = written is not None and hashlib.sha256(written).hexdigest() == MB_SHA256S[code]
        if ok and code < 0:
            ok = written is None
        print("%-5s import   %s: %s" % ("ok" if ok else "FAIL", name, m.group(2) if m else r.stdout + r.stderr))
        bad += not ok
    return bad


# ---- the import: GW Micro's SPEAKOUT.HEX by content -----------------------------------------------------------------
SB_DIR = os.path.join(REPO, "firmware", "gw-micro-sounding-board")


def sb_import_cases(exe, tmp):
    """GW Micro's Sounding Board (0.8.5): its two drivers each known by sha256 (SSA_FW_SBLOAD 90, SSA_FW_SB 91) and
    written as they came; one byte changed, neither"""
    bad = 0
    out = os.path.join(tmp, "sb.out")
    for name, want in (("SBLOAD.COM", 90), ("SB.COM", 91)):
        data = open(os.path.join(SB_DIR, name), "rb").read()
        for label, b, code in ((name, data, want), (name + ", one byte changed", data[:100] + bytes([data[100] ^ 1]) +
                                                    data[101:], None)):
            src = os.path.join(tmp, "sb.in")
            open(src, "wb").write(b)
            if os.path.exists(out):
                os.remove(out)
            r = subprocess.run([exe, "--import", src, out], capture_output=True, text=True)
            m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
            got = int(m.group(1)) if m else None
            ok = got == code and open(out, "rb").read() == data if code is not None else \
                bool(m) and got not in (90, 91)
            print("%-5s import   %s (the Sounding Board's): %s" % ("ok" if ok else "FAIL", label,
                                                                m.group(0) if m else r.stdout + r.stderr))
            bad += not ok
    return bad


def import_cases(exe, tmp):
    """(name, bytes, the code wanted, the bytes wanted in out or None): what a user may bring."""
    import hashlib
    import io
    import zipfile
    bad = 0
    hexdata = open(SPEAKOUT_HEX, "rb").read()
    lines = hexdata.split(b"\r\n")
    # one data digit changed (its checksum now wrong), and the same with the checksum put right: another HEX
    k = next(i for i, ln in enumerate(lines) if ln.startswith(b":20") and len(ln) > 20)
    rec = bytearray(lines[k])
    rec[12] = ord("0") if rec[12] != ord("0") else ord("1")
    flipped = b"\r\n".join(lines[:k] + [bytes(rec)] + lines[k + 1:])
    body = bytes.fromhex(rec[1:-2].decode())
    fixed = bytes(rec[:-2]) + b"%02X" % ((-sum(body)) & 0xFF)
    other = b"\r\n".join(lines[:k] + [fixed] + lines[k + 1:])
    cut = b"\r\n".join(lines[:len(lines) // 2]) + b"\r\n"
    # GW Micro's speakout.zip: the HEX among the package's other files; each member judged as the app judges it
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.TXT", b"Speak-Out firmware update.\r\n")
        z.writestr("SPEAKOUT.HEX", hexdata)
        z.writestr("UPDATE.EXE", b"MZ" + bytes(5000))
    with zipfile.ZipFile(io.BytesIO(zbuf.getvalue())) as z:
        members = {n: z.read(n) for n in z.namelist()}
    bns = open(os.path.join(tmp, "BL2ENG.BNS"), "rb").read()
    cases = [("SPEAKOUT.HEX", hexdata, 3, hexdata),
             ("the HEX with LF line endings", hexdata.replace(b"\r\n", b"\n"), 3, hexdata),
             ("the HEX with a DOS end-of-file mark", hexdata + b"\x1a", 3, hexdata),
             ("a renamed copy (firmware.txt)", hexdata, 3, hexdata),
             ("speakout.zip's SPEAKOUT.HEX", members["SPEAKOUT.HEX"], 3, hexdata),
             ("speakout.zip's README.TXT", members["README.TXT"], -1, None),
             ("speakout.zip's UPDATE.EXE", members["UPDATE.EXE"], -1, None),
             ("a HEX with one digit changed (its checksum wrong)", flipped, -5, None),
             ("another HEX (the change with its checksum put right)", other, -5, None),
             ("a HEX cut short", cut, -5, None),
             ("a text file", b"Hello there.\r\nNot firmware.\r\n", -1, None),
             ("BL2ENG.BNS (the Braille Lite's)", bns, 0, None)]
    for name, data, code, want in cases:
        src, out = os.path.join(tmp, "import.in"), os.path.join(tmp, "import.out")
        with open(src, "wb") as f:
            f.write(data)
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", src, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        got = int(m.group(1)) if m else None
        ok = got == code
        written = open(out, "rb").read() if os.path.exists(out) else None
        if ok and want is not None:
            ok = written == want and hashlib.sha256(written).hexdigest() == SPEAKOUT_SHA256
        if ok and code < 0:
            ok = written is None
        print("%-5s import   %s: %s" % ("ok" if ok else "FAIL", name, m.group(2) if m else r.stdout + r.stderr))
        bad += not ok
    return bad


# ---- the program ------------------------------------------------------------------------------------------------
def source_key():
    """What the program is built from: every C/C++ file under src/csrc and the app's cpp folder, the test program and
    this file (its flags)."""
    import hashlib
    h = hashlib.sha256()
    files = [os.path.abspath(__file__), os.path.join(HERE, "test_android_native.c")]
    for top in (SRC, CPP):
        for d, dirs, names in os.walk(top):
            dirs.sort()
            files += [os.path.join(d, n) for n in sorted(names)
                      if os.path.splitext(n)[1].lower() in (".c", ".h", ".cpp", ".hpp", ".ipp", ".hxx", ".inc")]
    for f in files:
        h.update(f.encode("utf-8", "replace"))
        with open(f, "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()


def build_desktop():
    """test_android_native, built once for every run (see OUT): reused when its key matches, else built under a lock."""
    import time
    exe = os.path.join(OUT, "test_android_native" + (".exe" if WINDOWS else ""))
    stamp, lock = os.path.join(OUT, "key.txt"), OUT + ".lock"
    key = source_key()

    def built():
        try:
            return os.path.isfile(exe) and open(stamp).read() == key
        except OSError:
            return False
    if built():
        return exe
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    deadline = time.time() + 600
    while True:
        try:
            os.mkdir(lock)                         # atomic: one builder at a time
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > 600:
                    os.rmdir(lock)                 # a builder that died
                    continue
            except OSError:
                pass
            if time.time() > deadline:
                sys.exit("waited 10 minutes for %s" % lock)
            time.sleep(0.5)
    try:
        if not built():                            # another run may have built it meanwhile
            if os.path.exists(stamp):
                os.remove(stamp)
            build_into(exe)
            with open(stamp, "w") as f:
                f.write(key)
    finally:
        os.rmdir(lock)
    return exe


def build_into(exe):
    """test_android_native with the desktop compiler, the flags of build_linux.sh / build_board.py."""
    if WINDOWS:
        bindir = repo_paths.bin_dir("W64DEVKIT")
        cc, cxx = os.path.join(bindir, "gcc.exe"), os.path.join(bindir, "g++.exe")
        env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"])
    else:
        cc, cxx, env = os.environ.get("CC", "cc"), os.environ.get("CXX", "c++"), None
    os.makedirs(OUT, exist_ok=True)
    chip = ["-O2", "-std=c99", "-ffp-contract=off"]
    # the Braille Lite's board on MAME's Z180, as the shipping libraries (bl.dll, libssi263speech.so, the app's)
    board = ["-O3", "-std=gnu89", "-ffp-contract=off", "-w", "-DBL_Z180_MAME", "-I" + os.path.join(SRC, "blazie"),
             "-I" + os.path.join(SRC, "cpu"), "-I" + SRC]
    z180 = ["-O3", "-std=c++17", "-fno-exceptions", "-fno-rtti", "-ffp-contract=off", "-I" + os.path.join(SRC, "cpu"),
            "-I" + SRC]
    front = ["-O2", "-std=c99", "-ffp-contract=off", "-Wall", "-I" + SRC, "-I" + CPP]
    mame = ["-O2", "-std=c++17", "-fno-exceptions", "-fno-rtti", "-ffp-contract=off", "-Wall", "-Wno-sign-compare",
            "-I" + os.path.join(SRC, "cpu"), "-I" + SRC]
    accent = ["-O2", "-std=gnu89", "-ffp-contract=off", "-Wall", "-I" + os.path.join(SRC, "cpu"),
              "-I" + os.path.join(SRC, "accentpc"), "-I" + SRC]
    speakout = ["-O2", "-std=gnu89", "-ffp-contract=off", "-Wall", "-I" + os.path.join(SRC, "cpu"),
                "-I" + os.path.join(SRC, "speakout"), "-I" + SRC]
    asa, spk = os.path.join(SRC, "accentpc"), os.path.join(SRC, "speakout")
    units = [(chip, os.path.join(SRC, "ssi263.c")), (chip, os.path.join(SRC, "ssi263dsp.c")),
             (z180, os.path.join(SRC, "cpu", "z180_mame.cpp")), (z180, os.path.join(SRC, "cpu", "z180_asci.cpp"))] + \
            [(board, os.path.join(SRC, "blazie", n + ".c")) for n in ("bl_board", "flash29", "bl_serial", "bl_idle", "bl_clock", "bl_gauge", "bl_rtc6242",
                                                                     "bl_host", "bl_voice", "bl_firmware", "bl_state")] + [
             (mame, os.path.join(SRC, "cpu", "i8085_mame.cpp")), (accent, os.path.join(asa, "as_board.c")),
             (accent, os.path.join(asa, "as_usart.c")), (accent, os.path.join(asa, "as_host.c")),
             (front, os.path.join(asa, "as_voice.c")), (front, os.path.join(SRC, "numwords.c")),
             (front, os.path.join(SRC, "accent_text.c")),
             (mame, os.path.join(SRC, "cpu", "v40_mame.cpp"))] + \
            [(speakout, os.path.join(spk, n + ".c")) for n in ("so_board", "so_icu", "so_scu", "so_hex", "so_host")] + [
             (front, os.path.join(spk, "so_voice.c")),
             (front + ["-I" + os.path.join(SRC, "blazie")], os.path.join(SRC, "blazie", "bl_numbers.c")),
             (front, os.path.join(SRC, "numwords_es.c")),
             (front, os.path.join(CPP, "ssa_map.c")), (front, os.path.join(HERE, "test_android_native.c"))]
    # the voices' table (src/csrc/voices.c) with the engines in the tree, as build_android.sh builds it (and the app's
    # engine and import with them: its Mockingboard pitch steps, its disk reader)
    have = ["-DSSV_HAVE_SPEAKOUT"]
    if os.path.isfile(os.path.join(SRC, "accentmini", "am_voice.c")):
        have.append("-DSSV_HAVE_ACCENTMINI")
        am = accent + ["-I" + os.path.join(SRC, "pc86")]
        units += [(mame, os.path.join(SRC, "cpu", "i86_mame.cpp")), (am, os.path.join(SRC, "pc86", "pc86.c")),
                  (am, os.path.join(SRC, "accentmini", "am_host.c")), (am, os.path.join(SRC, "accentmini", "am_voice.c"))]
        if os.path.isfile(os.path.join(SRC, "soundingboard", "sb_host.c")):   # the Sounding Board (0.8.5), on pc86
            have += ["-DSSV_HAVE_SOUNDINGBOARD", "-DSO_HAVE_SOUNDINGBOARD"]
            units += [(am, os.path.join(SRC, "soundingboard", "sb_host.c"))]
            units = [(flags + ["-DSO_HAVE_SOUNDINGBOARD"], s) if s.endswith(os.path.join("speakout", "so_voice.c"))
                     else (flags, s) for flags, s in units]
        if os.path.isfile(os.path.join(SRC, "smartalk", "st_voice.c")):        # the SmarTalk, on the same pc86
            have.append("-DSSV_HAVE_SMARTALK")
            st = front + ["-I" + os.path.join(SRC, "cpu"), "-I" + os.path.join(SRC, "pc86")]
            units += [(st, os.path.join(SRC, "smartalk", n + ".c")) for n in ("st_host", "st_voice")]
        if os.path.isfile(os.path.join(SRC, "synphonix", "sp_voice.c")):      # the SynPhonix, on the same pc86
            have.append("-DSSV_HAVE_SYNPHONIX")
            sp = front + ["-I" + os.path.join(SRC, "cpu"), "-I" + os.path.join(SRC, "pc86")]
            units += [(sp, os.path.join(SRC, "synphonix", n + ".c")) for n in ("sp_host", "sp_voice")]
    if os.path.isfile(os.path.join(SRC, "supervoice", "sv_voice.c")):          # the Super Voice, on MAME's 6809
        have.append("-DSSV_HAVE_SUPERVOICE")
        sv = front + ["-I" + os.path.join(SRC, "cpu")]
        units += [(mame, os.path.join(SRC, "cpu", "m6809_mame.cpp"))] + \
                 [(sv, os.path.join(SRC, "supervoice", n + ".c")) for n in ("sv_host", "sv_voice", "sv_dsk")]
    if os.path.isfile(os.path.join(SRC, "mockingboard", "mb_voice.c")):
        have.append("-DSSV_HAVE_MOCKINGBOARD")
        mb = ["-O2", "-std=gnu99", "-ffp-contract=off", "-w", "-I" + os.path.join(SRC, "cpu"),
              "-I" + os.path.join(SRC, "mockingboard"), "-I" + SRC]
        units += [(mb, os.path.join(SRC, "cpu", "m6502.c"))] + \
                 [(mb, os.path.join(SRC, "mockingboard", n + ".c")) for n in ("mb_board", "mb_host", "mb_voice",
                                                                                         "mb_dsk")]
    units += [(front + have, os.path.join(SRC, "voices.c")), (front + have, os.path.join(CPP, "ssa_engine.c")),
              (front + have, os.path.join(CPP, "ssa_import.c"))]

    def compile_one(unit):
        flags, src = unit
        obj = os.path.join(OUT, os.path.splitext(os.path.basename(src))[0] + ".o")
        r = subprocess.run([cxx if src.endswith(".cpp") else cc] + flags + ["-c", "-o", obj, src], env=env,
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit("compiling %s failed:\n%s" % (os.path.basename(src), (r.stdout + r.stderr)[-3000:]))
        return obj
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:   # every unit at once: the gate's minutes
        objs = list(pool.map(compile_one, units))
    link = ["-static", "-static-libstdc++", "-static-libgcc"] if WINDOWS else ["-lm"]
    subprocess.run([cxx, "-o", exe] + objs + link, check=True, env=env)
    return exe


def parse(text):
    got = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] != "text":
            got[parts[0]] = (int(parts[1]), parts[2])
    return got


def run_desktop(exe, data, aicom):
    # the data folder holds the Mockingboards' files as imported ones, and is also where the built-in copies are read
    r = subprocess.run([exe, data, aicom, MINI_DVC if os.path.isfile(MINI_DVC) else "-"] +
                       ([data] if mb_voices() else []), capture_output=True, text=True)
    if r.returncode:
        sys.exit("test_android_native failed (%d): %s" % (r.returncode, r.stderr.strip()))
    got = parse(r.stdout)
    got["_out"] = r.stdout
    return got


def marks_cases(exe, aicom):
    """Index marks through the app's front end (test_android_native --marks, which judges them itself): a mark at
    every word's start on the Accent-PC and the Accent-mini comes back once, in order, at its frame in the
    utterance's audio, however the audio is pulled; with every voice made to estimate, none, and the audio is the
    unmarked one (the app does not use the estimate: it renders the unit ahead of the listener)."""
    r = subprocess.run([exe, "--marks", aicom, MINI_DVC if os.path.isfile(MINI_DVC) else "-"], capture_output=True,
                       text=True)
    lines = re.findall(r"^marks (\S+) (ok|FAIL) (.*)$", r.stdout, re.M)
    for name, verdict, what in lines:
        print("%-4s desktop  marks-%s: %s" % (verdict, name, what))
    bad = sum(1 for _, verdict, _ in lines if verdict != "ok")
    if not lines or (r.returncode and not bad):
        print("FAIL desktop  marks: the program gave no verdict (%d): %s" % (r.returncode, r.stderr.strip()[:200]))
        bad += 1
    return bad


def run_texts(exe):
    # the reference (accent_reference.py) is 0.7.0's driver, which dropped a number's leading zeros; since #65 the C
    # number words say them digit by digit (nvda/tools/leading_zeros.py holds that): against 0.7.0 the native side
    # reads them as it did (numwords.c's switch); and a number past 18 digits, "large number" in 0.7.0, digit by digit
    # since 0.9.5 (long_numbers.py): as it was, the same way
    r = subprocess.run([exe, "--texts"], input="".join(t.encode("utf-8").hex() + "\n" for t in TEXTS),
                       capture_output=True, text=True,
                       env=dict(os.environ, NUMWORDS_ZERO_BREAK="1", NUMWORDS_LARGE_BREAK="1"))
    if r.returncode:
        sys.exit("test_android_native --texts failed (%d): %s" % (r.returncode, r.stderr.strip()))
    return {int(k): v for k, v in re.findall(r"^text (\d+) ([0-9a-f]*)$", r.stdout, re.M)}


def run_adb(abi, data, aicom):
    adb = shutil.which("adb") or os.path.join(os.environ.get("ANDROID_HOME", ""), "platform-tools", "adb")
    exe = os.path.join(REPO, "build", "android", abi, "test_android_native")
    if not os.path.isfile(exe):
        sys.exit("no %s: sh build_android.sh --test %s" % (exe, abi))
    where = "/data/local/tmp/ssi263-android-test"
    subprocess.run([adb, "shell", "rm -rf %s && mkdir -p %s" % (where, where)], check=True)
    try:
        for f in [exe] + [os.path.join(data, n) for n in os.listdir(data)]:
            subprocess.run([adb, "push", f, where + "/"], check=True, capture_output=True)
        subprocess.run([adb, "shell", "mkdir -p %s/aicom" % where], check=True)
        for n in ROMS:
            subprocess.run([adb, "push", os.path.join(aicom, n), where + "/aicom/"], check=True, capture_output=True)
        mini = " -"
        if os.path.isfile(MINI_DVC):
            subprocess.run([adb, "push", MINI_DVC, where + "/aicom/"], check=True, capture_output=True)
            mini = " aicom/SPKEMS.DVC"
        brk = os.environ.get("SSI263_ANDROID_TEST_BREAK", "")
        r = subprocess.run([adb, "shell", "cd %s && chmod 755 test_android_native && SSI263_ANDROID_TEST_BREAK=%s "
                            "./test_android_native . aicom%s%s" % (where, brk, mini, " ." if mb_voices() else "")],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit("on the device, test_android_native failed (%d): %s" % (r.returncode, r.stderr.strip()))
        got = parse(r.stdout)
        got["_out"] = r.stdout
        return got
    finally:
        subprocess.run([adb, "shell", "rm -rf %s" % where], capture_output=True)


def data_folder(firmware, tmp):
    """The units' files in one folder, as the app has them (English, Spanish when both of its files exist, and the
    Speak-Out's HEX and the Mockingboard's file when they are in the repository's firmware folder)."""
    for f in FILES["en"]:
        shutil.copy2(os.path.join(firmware, f), tmp)
    for f in (SPEAKOUT_HEX, MB_BIN, MB_BIN_EARLY, ST_EXE, SP_COM, SV_BIN):
        if os.path.isfile(f):
            shutil.copy2(f, tmp)
    for d in (firmware, os.path.join(firmware, "spanish")):
        if all(os.path.isfile(os.path.join(d, f)) for f in FILES["es"]):
            for f in FILES["es"]:
                shutil.copy2(os.path.join(d, f), tmp)
            break
    for lang, (sub, bns, state) in LANG_SOURCES.items():   # 0.8's units, under the app's flat names
        src = [os.path.join(firmware, sub, f) for f in (bns, state)]
        if all(os.path.isfile(f) for f in src):
            for f, name in zip(src, FILES[lang]):
                shutil.copy2(f, os.path.join(tmp, name))
    for row in RELEASE_ROWS:                                 # the release voices, under their own names
        src = [os.path.join(firmware, "bl2000", f) for f in release_files(row)]
        if all(os.path.isfile(f) for f in src):
            for f in src:
                shutil.copy2(f, tmp)
    return tmp


def release_files(row):
    """A release voice's files in the app's folder (ssa_voice_file): the file a person brings, its state by its id."""
    return row["file"], row["id"] + ".state"


def release_heard(label, data, got):
    """Every release voice whose files are here booted and spoke the import's probe (ssa_probe), none missed."""
    here = [RELEASE_FIRST + i for i, row in enumerate(RELEASE_ROWS)
            if all(os.path.isfile(os.path.join(data, f)) for f in release_files(row))]
    if not here:
        print("skip  the release voices: no bl2000/ language updates with their states in the firmware folder")
        return 0
    spoke = [v for v in here if (got.get("rel-%d-probe" % v) or (0,))[0] > 0]
    ok = spoke == here and (got.get("rel-voices-here") or (0,))[0] == len(here)
    print("%-5s %-8s the release voices: %d of %d here spoke the import's probe" % ("ok" if ok else "FAIL", label,
                                                                                  len(spoke), len(here)))
    return not ok


def lang_skips(data):
    """Say which of 0.8's units have no cases: their files are not in the firmware folder."""
    for lang, (sub, bns, state) in LANG_SOURCES.items():
        if not has_lang(data, lang):
            print("skip  the %s unit: no %s/%s + %s in the firmware folder" % (lang, sub, bns, state))


def compare(label, got, want):
    bad = 0
    for name in want:
        g = got.get(name)
        ok = g == want[name]
        print("%-5s %-8s %-17s %s" % ("ok" if ok else "FAIL", label, name,
                                     "%d samples %s" % want[name] if ok else "got %s, reference %s" % (g, want[name])))
        bad += not ok
    return bad


def capitals(label, got, p="a"):
    """A capital's pitch (TalkBack raises the request's pitch for its own utterance): heard, and gone after it.  The
    Speak-Out ("s") keeps one unit, as the NVDA driver keeps one box: the same text twice in a row already differs a
    little (the box's own timing carries over), so its pitch coming back is the reference's -- so_voice itself, given
    no offset -- matched byte for byte above, not a repeat of the first.  The Mockingboard ("mb") keeps one unit too,
    and is checked the same way, as is the early one ("mbe")."""
    bad = 0
    base, again = got.get(p + "-pitch-100"), got.get(p + "-pitch-100-again")
    for name, other in (("-pitch-150", "-pitch-100"), ("-pitch-75", "-pitch-100"), ("-pitch-150", "-pitch-75"),
                        ("-pitch-120", "-pitch-100")):
        name, other = p + name, p + other
        ok = got.get(name) is not None and got.get(name)[1] != (got.get(other) or (0, None))[1]
        print("%-5s %-8s %s sounds different from %s" % ("ok" if ok else "FAIL", label, name, other))
        bad += not ok
    if p in ("s", "mb", "mbe", "st", "sp", "sv"):
        return bad
    ok = base is not None and base == again
    print("%-5s %-8s %s-pitch-100-again = %s-pitch-100, byte for byte (the pitch came back)" % (
        "ok" if ok else "FAIL", label, p, p))
    return bad + (not ok)


def run_ahead_taken(label, got):
    """The run-ahead cases took the run-ahead path: their audio is not the lockstep's."""
    ok = got.get("ra-default") is not None and got.get("ra-default") != got.get("default")
    print("%-5s %-8s ra-default differs from default (run ahead taken, not the lockstep)" % ("ok" if ok else "FAIL",
                                                                                              label))
    return not ok


def lift_heard(label, got):
    """The line-start lift reached the unit: a fresh unit's first line, lifted, is not the same line unlifted.  (On
    the English unit: on 0.8's German, Italian and Slovak units bl_voice's own lift is byte-identical on and off, so
    the sound cannot tell whether the setting arrived.)"""
    ok = got.get("lift-on") is not None and got.get("lift-on") != got.get("lift-off")
    print("%-5s %-8s lift-on differs from lift-off (the line-start lift reached bl_voice)" % ("ok" if ok else "FAIL",
                                                                                             label))
    bad = not ok
    # a word moved to, with no stop told (Android tells of none once an utterance is rendered): lifted when the
    # service says it was not queued behind the last (ssa_fresh) -- as one that comes after a long pause, and not as
    # one with the setting off; one that was queued is as with the setting off
    # ... and the same with the unit run ahead, where a lift asked for was spent on the unit's last writes for the
    # text before (bl_host.c's lift_next): neither the pause nor ssa_fresh lifted anything
    for pre, how in (("lift-", ""), ("lift-ra-", ", run ahead")):
        fresh, queued, flat, pause = (got.get(pre + k) for k in ("fresh", "queued", "flat", "pause"))
        ok = None not in (fresh, flat, pause) and pause != flat and fresh == pause
        print("%-5s %-8s a line not queued behind the last is lifted%s (%sfresh %s %spause, the pause %s)" % (
            "ok" if ok else "FAIL", label, how, pre, "as" if fresh == pause else "NOT as", pre,
            "lifted" if pause != flat else "NOT lifted either"))
        bad += not ok
        ok = queued is not None and queued == flat
        print("%-5s %-8s a line queued behind the last is not%s (%squeued %s %sflat)" % (
            "ok" if ok else "FAIL", label, how, pre, "as" if queued == flat else "NOT as", pre))
        bad += not ok
    return bad


def blazie_import_cases(exe, data, firmware):
    """Each Blazie unit's .BNS, as ssa_import_firmware judges it: taken as the app's voice (7, 8, 9 for 0.8's units:
    not bl_firmware.h's languages 2, 3, 4, which are the Accent-PC's, the Speak-Out's and the Accent-mini's indexes)
    and written as it came."""
    bad = 0
    for lang, (fw, _) in FILES.items():
        path = os.path.join(data, fw)
        if not os.path.isfile(path):
            continue
        blob = open(path, "rb").read()
        src, out = os.path.join(data, "import.in"), os.path.join(data, "import.out")
        with open(src, "wb") as f:
            f.write(blob)
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", src, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        ok = bool(m) and int(m.group(1)) == BLAZIE_VOICE[lang] and os.path.isfile(out) and \
            open(out, "rb").read() == blob
        print("%-5s import   %s (%s): %s" % ("ok" if ok else "FAIL", fw, lang, m.group(0) if m else r.stdout + r.stderr))
        bad += not ok
    # the release voices (bl_languages.txt's rows with a voice key: Hungarian, Turkish, ...): each language update's
    # .BNS taken as its voice, ssa_engine.h's from SSA_RELEASE_FIRST in the table's order, and written as it came
    out = os.path.join(data, "import.out")
    seen = 0
    for i, row in enumerate(RELEASE_ROWS):
        path = os.path.join(firmware, "bl2000", row["file"])
        if not os.path.isfile(path):
            continue
        seen += 1
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", path, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        ok = bool(m) and int(m.group(1)) == RELEASE_FIRST + i and os.path.isfile(out) and \
            open(out, "rb").read() == open(path, "rb").read()
        print("%-5s import   bl2000/%s (%s, voice %d): %s" % ("ok" if ok else "FAIL", row["file"], row["voice"],
                                                          RELEASE_FIRST + i, m.group(0) if m else r.stdout + r.stderr))
        bad += not ok
    if not seen:
        print("skip  the release voices' imports: no bl2000/ language updates in the firmware folder")
    # a release the table lists for the unit screen only (no voice: Japanese, the Braille 'n Speak 640s): never a voice
    # (never offered, never named to the phone's voices), but kept -- SSA_FW_RELEASE 100 + its row, the file written
    # as it came, for the app to keep under units/ (0.8.5, as Apple's)
    for rel in (os.path.join("bl2000", "BL2JPN.BNS"), os.path.join("bns640", "june2003", "BSPENG.BNS"),
                os.path.join("bns640", "issue15", "BSPENG.BNS")):
        mute = os.path.join(firmware, rel)
        if not os.path.isfile(mute):
            print("skip  import of a release the unit screen's only: no %s in the firmware folder" % rel)
            continue
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([exe, "--import", mute, out], capture_output=True, text=True)
        m = re.match(r"^import (-?\d+) (.*)$", r.stdout.strip())
        ok = bool(m) and int(m.group(1)) >= 100 and os.path.isfile(out) and \
            open(out, "rb").read() == open(mute, "rb").read()
        print("%-5s import   %s (the unit screen's only, kept): %s" % (
            "ok" if ok else "FAIL", rel.replace(os.sep, "/"), m.group(0) if m else r.stdout + r.stderr))
        bad += not ok
    for f in ("import.in", "import.out"):
        if os.path.exists(os.path.join(data, f)):
            os.remove(os.path.join(data, f))
    return bad


def compare_texts(got, want):
    bad = 0
    for i, t in enumerate(TEXTS):
        ok = got.get(i) == want.get(i)
        if not ok:
            print("FAIL text     %r: C %r, driver %r" % (t, bytes.fromhex(got.get(i, "")).decode("latin-1"),
                                                       bytes.fromhex(want.get(i, "")).decode("latin-1")))
        bad += not ok
    print("%-5s text     %d of %d texts as the driver sends them" % ("ok" if not bad else "FAIL", len(TEXTS) - bad,
                                                                    len(TEXTS)))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firmware", default=os.environ.get("SSI263_FIRMWARE") or os.path.join(REPO, "firmware", "blazie"))
    arch = "x64" if struct.calcsize("P") == 8 else "x86"
    ap.add_argument("--lib", default=os.path.join(REPO, "nvda", "dist", "blazie-lib", arch, "bl.dll") if WINDOWS
                    else os.path.join(REPO, "build", "linux", "libssi263speech.so"))
    ap.add_argument("--chip", default=os.path.join(REPO, "src", "ssi263", "_bin", arch, "ssi263.dll") if WINDOWS
                    else None)
    ap.add_argument("--numbers-lib", default=os.path.join(REPO, "build", "win", arch, "ssi263speech.dll") if WINDOWS
                    else os.path.join(REPO, "build", "linux", "libssi263speech.so"))
    ap.add_argument("--adb", action="store_true")
    ap.add_argument("--abi", default="arm64-v8a")
    ap.add_argument("--aicom", default=AICOM)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="ssi263-android-test-")
    try:
        data = data_folder(a.firmware, tmp)
        if block("lang"):
            lang_skips(data)
        want = reference(load_reference(a.lib, a.chip), data) if block("bl") or block("ra") or block("lang") else {}
        if block("bl"):
            want["probe"] = want["default"]        # ssa_probe: a fresh unit speaks the first case as it did
        numbers = block("num") and numbers_reference(a.numbers_lib, data)
        if numbers:
            want.update(numbers)
        elif block("num"):
            print("skip  the number words: no bl_numbers in %s (python src/csrc/build_ssi263speech.py)" % a.numbers_lib)
        accent_want, text_want = accent_reference() if block("accent") else ({}, {})
        want.update(accent_want)
        exe = build_desktop()
        speakout = os.path.isfile(SPEAKOUT_HEX)
        if speakout and block("so"):
            want.update(speakout_reference(exe))
            # ssa_probe on the Speak-Out: a fresh unit says the import's "Hello." at the defaults
            want["s-probe"] = speakout_reference(exe, [("s-probe", "Hello.", 50, 50, 100, 100, 100, 8, 1, 1, 22050,
                                                        4096, 0)])["s-probe"]
        elif not speakout:
            print("skip  the Speak-Out: no firmware/gw-micro-speakout/SPEAKOUT.HEX")
        mini = os.path.isfile(MINI_DVC)
        if mini and block("mini"):
            want.update(mini_reference(exe))
        elif not mini:
            print("skip  the Accent-mini: no firmware/aicom-accent-mini/SPKEMS.DVC")
        mb = bool(mb_voices())
        if mb and block("mb"):
            want.update(mb_want(exe))
        smartalk = os.path.isfile(ST_EXE)
        if smartalk and block("st"):
            want.update(st_reference(exe))
            # ssa_probe on the SmarTalk: a fresh unit says the import's "Hello." at the defaults
            want["st-probe"] = want["st-builtin"] = st_reference(exe, [("st-probe", "Hello.", 50, 50, 100, 100, 100,
                                                                        1, 22050, 4096, 0)])["st-probe"]
        elif not smartalk:
            print("skip  the SmarTalk: no firmware/automated-functions-smartalk/S_TALK.EXE")
        synphonix = os.path.isfile(SP_COM)
        if synphonix and block("sp"):
            want.update(sp_reference(exe))
            # ssa_probe on the SynPhonix: a fresh unit says the import's "Hello." at the defaults
            want["sp-probe"] = want["sp-builtin"] = sp_reference(exe, [("sp-probe", "Hello.", 50, 50, 100, 100, 100,
                                                                        1, 22050, 4096, 0)])["sp-probe"]
        elif not synphonix:
            print("skip  the SynPhonix: no firmware/artic-synphonix/VEST.COM")
        supervoice = os.path.isfile(SV_BIN)
        if supervoice and block("sv"):
            want.update(sv_reference(exe))
        elif not supervoice:
            print("skip  the Super Voice: no firmware/speech-systems-super-voice/SUPERTOK.BIN")
        for f, what in ((MB_BIN, "Mockingboard"), (MB_BIN_EARLY, "early Mockingboard")):
            if not os.path.isfile(f):
                print("skip  the %s: no firmware/sweet-micro-mockingboard/%s" % (what, os.path.basename(f)))

        def checks(label, got):
            bad = compare(label, got, want)
            if block("accent"):
                bad += capitals(label, got)
            if block("bl") and block("ra"):
                bad += run_ahead_taken(label, got)
            if numbers:
                bad += numbers_heard(label, got)
            if block("trill"):
                bad += trillions_heard(label, got)
            if block("lift"):
                bad += lift_heard(label, got)
            if speakout and block("so"):
                bad += capitals(label, got, "s")
            if mini and block("mini"):
                bad += mini_capitals(label, got)
            if mb and block("mb"):
                bad += mb_heard(label, got, got.get("_out", ""))
            if smartalk and block("st"):
                bad += st_heard(label, got)
            if synphonix and block("sp"):
                bad += sp_heard(label, got)
            if supervoice and block("sv"):
                bad += capitals(label, got, "sv")
            if block("rel"):
                bad += release_heard(label, data, got)
            return bad
        bad = 0
        if want:
            bad += checks("desktop", run_desktop(exe, data, a.aicom))
        if block("accent"):
            bad += compare_texts(run_texts(exe), text_want)
        if block("marks"):
            bad += marks_cases(exe, a.aicom)
        if block("import"):
            bad += blazie_import_cases(exe, data, a.firmware)
        if speakout and block("import"):
            bad += import_cases(exe, data)
        if all(os.path.isfile(os.path.join(SB_DIR, f)) for f in ("SBLOAD.COM", "SB.COM")) and block("import"):
            bad += sb_import_cases(exe, data)
        if os.path.isfile(ST_EXE) and block("import"):
            bad += st_import_cases(exe, data)
        if os.path.isfile(SP_COM) and os.path.isfile(ST_EXE) and block("import"):
            bad += sp_import_cases(exe, data)
        if os.path.isfile(SV_BIN) and os.path.isfile(SP_COM) and block("import"):
            bad += sv_import_cases(exe, data)
        if (mb or any(mb_disks())) and block("import"):
            bad += mb_import_cases(exe, data)
        if a.adb:
            bad += checks("device", run_adb(a.abi, data, a.aicom))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("FAILED: %d case(s) differ" % bad if bad else "the app's native part speaks as the reference, byte for byte")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
