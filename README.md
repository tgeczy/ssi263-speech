# ssi263-speech

I'm Tamas, and I spend a lot of my spare time getting old speech synthesizers talking
again. This one is a little different: instead of one synthesizer, it's the chip that
sat inside a whole family of them.

The Silicon Systems **SSI-263** (Votrax sold it as the SC-02, Aicom called it the AI901)
was the voice of a lot of blind people's computers in the late 80s and 90s. This project
is a register-level emulation of that chip, and around it, the original firmware of the
talking devices that drove it, running unchanged and driving the emulated chip, among them:

| Voice | Its own software | Runs in |
|---|---|---|
| **Blazie Braille Lite 2000** in speech-box mode, in 22 languages (the Slovak one is the Braille 'n Speak 2000's) | each language's own release of the firmware; the English one is of June 2003 | MAME's Z180 |
| **Speak-Out** talking box (GW Micro, 1995) | its NEC V40 firmware | MAME's V40 |
| **Sounding Board** speech card for the PC (GW Micro, 1988–96) | its DOS programs `SBLOAD.COM` and `SB.COM` (version 2.7), which carry the Speak-Out's rules | MAME's 8086 |
| **Aicom Accent-PC** | the card's own 8085 firmware and dictionary ROMs (1986–1989), driven through its serial port | MAME's 8085 |
| **Aicom Accent-mini** | Aicom's DOS device driver `SPKEMS.DVC` (Accent-EMS V4.5) | MAME's 8086, with emulated expanded memory |
| **Mockingboard** (Sweet Micro Systems), in two versions | its own text-to-speech program: version 1.1 of March 1985 from the Developers Toolkit, and the earlier one of Mockingboard disk 1 | Fake6502 |
| **Automated Functions SmarTalk** (1995), a small box on the parallel port | its DOS text-to-speech program `S_TALK.EXE` (version 1.21) | MAME's 8086 |
| **Artic SynPhonix**, a speech card inside the PC (Artic Technologies) | its DOS text-to-speech program `VEST.COM` (version 1.60, 1992) | MAME's 8086 |
| **Speech Systems Super Voice** (1984), a speech cartridge for the Tandy Color Computer | its text-to-speech program `SUPERTOK.BIN` (Del Software for Speech Systems), from the disk the Color Computer Archive keeps | MAME's 6809 |

The pronunciation rules, the number reading, the intonation and the timing are all the
devices' own. The chip model makes every sample: nothing is recorded or concatenated.

## Why the chip, and not a recording

Every one of these boxes wrote the same five registers. If the chip is right, every box
that ever drove it can talk again, and each one sounds like itself, because its own rules
are doing the talking. So the chip comes first. It's built from the evidence, not by ear
alone:

- the phoneme ROM, read by Astra from [Visual6502.org's die shots](http://www.visual6502.org/images/pages/Silicon_Systems_SSI_263P_die_shots.html),
  and checked against Rob Elmer's Casso;
- the data sheet and the chip family's ISSCC paper;
- 63 minutes of my own Braille Lite 2000 recorded from its line out, used for development;
- a frozen hold-out set of other recordings that nothing is ever tuned on.

Where a measurement and my ears disagree, my ears win. So far they've been right every time.

## Getting it

[Download the latest release](https://github.com/tgeczy/ssi263-speech/releases/latest).
Every file there carries the same version, and NVDA, SAPI, Linux and Android have the same voices:

| For | The file | What it is |
|---|---|---|
| NVDA | `ssi263-speech-<version>.nvda-addon` | one add-on with every unit in it (below) |
| Any other Windows screen reader or program | `ssi263-sapi-<version>-setup.exe` | the voices as SAPI 5 voices ([sapi](sapi/README.md)) |
| Android | `ssi263-speech-<version>.apk` | a system text-to-speech engine for TalkBack and every app. The Accents, the Mockingboard, the SmarTalk and the SynPhonix speak as installed; you import the firmware of the others ([Android](src/platforms/android/README.md)) |
| Linux | `ssi263-speech-<version>-linux-x86_64.tar.gz` or `-aarch64` | a speech-dispatcher module, for Orca ([Linux](src/platforms/speechd/README-linux.md)) |
| Mac, iPhone and iPad | in testing: [join on TestFlight](https://testflight.apple.com/join/cJYhuDUf) | a system voice for VoiceOver; it carries no firmware, you import your own ([Apple](src/platforms/apple/README.md)) |
| The Blazie units themselves | `blazie-emu-<version>-windows.zip`, `-linux-x86_64`, `-linux-aarch64` or `-linux-armhf`; `blazie-emu-btspeak_<version>_arm64.deb` for a BT Speak | the whole Braille Lite, Braille 'n Speak or Type 'n Speak to use as a unit, not only its voice ([the emulator](src/apps/blazie/README.md)) |
| Python | the `ssi263speech` wheels | the chip, and a Braille Lite that drives it, from Python ([python](python/README.md)) |
| Music | the `SSInger` archives | a singing instrument plug-in built on the chip. Its downloads are AGPLv3, because of JUCE, the plug-in framework it is built with ([SSInger](SSInger/README.md)) |

`SHA256SUMS.txt` has every file's checksum.

### The NVDA add-on

It is one add-on and one synthesizer, "Votrax SC-02 / SSI-263 (emulated)". You choose the unit with **Firmware** and
its language with **Voice**; both are in the settings ring. Each firmware remembers its own settings, and each has
the settings its unit really had:

| Firmware | Its own settings |
|---|---|
| **Braille Lite 2000**, in 22 languages | rate 1–15, pitch 1–63, tone 0–26 as the variant, its voice inflection on or off; the unit's hiss or whine, and "Lift line starts" |
| **Speak-Out** | rate 0–9, pitch 0–9, tone A–Z as the variant |
| **Sounding Board (GW Micro)** | the Speak-Out's: the same rules and the same settings |
| **Accent-PC** and **Accent-mini** | the Accent's own commands: rate R0–H, pitch P0–9, voice V0–9 as the variant, inflection from monotone to full |
| **Mockingboard** and **Mockingboard, early** | rate 0–13, and pitch as its starting inflection, 0–26 |
| **SmarTalk** | rate 0–9, pitch 0–9, tone A–Z as the variant, its voice inflection on or off |
| **Artic SynPhonix** | VEST's own rate offset, 0–5, and pitch offset, six steps either way; its inflection on or off |
| **Speech Systems Super Voice** | rate 1–16, and pitch as its inflection level, 1–32. It appears once you have its program: **SSI-263 speech data** in the Tools menu downloads it |

That is ten choices under Firmware. They run on NVDA 2021.1 and later, 32- or 64-bit, on Windows 7 and later, and
on Windows on ARM. You don't need numpy or a Visual C++ runtime. Every unit supports
capital pitch change. All but the Speak-Out and the Sounding Board have an option to read numbers as words, because
the Accent reads 100 as "one zero zero" and the Braille Lite stops short of trillions. The add-on never checks for
updates by itself: "Check for updates..." is under Tools, "SSI-263 speech chip synthesizer...".

## BT Speak and BT Braille emulator

The [Blazie Mode frontend](src/platforms/btspeak/README.md) runs the original Blazie firmware, with a menu for the
installed Braille Lite 2000, Braille 'n Speak 2000, and Type 'n Speak models and languages,
with direct six-dot keyboard input and its SSI-263 voice. Build with `./build_linux.sh`, then run
`./build/linux/blazie_emu_bt` from a Blazie Mode terminal. M-chord with Dot 7 opens the host menu.
Braille Lite's own 18-cell output appears on BT Braille, with L2/R2 for back and L3/R3 for forward.
Speech-only models clear the cells; host menus use the device's normal speech and braille dialogs.

## About the firmware

The NVDA add-on, the SAPI installer and the Linux packages carry the devices' firmware, all
but the Super Voice's, because without it there's no voice. The Android app carries the
Accents', the Mockingboard's, the SmarTalk's and the SynPhonix's, and you import the rest; the
Apple apps carry none. It isn't ours. It's here so these machines can speak again, and any of
it will come down if its rights holders ask.

This repository keeps Aicom's software in the tree. Aicom stopped making the Accent
line around 2000, and by 2001 even its own customers couldn't find anyone to ask.
[`firmware/AICOM.txt`](firmware/AICOM.txt) has what we know and where each file came
from. The Braille Lite, Speak-Out, Sounding Board and Mockingboard firmware stay out of git:
to build with those voices yourself, put your own copies in `firmware/blazie/`,
`firmware/gw-micro-speakout/`, `firmware/gw-micro-sounding-board/` and
`firmware/sweet-micro-mockingboard/`. The README in each folder says which files, with their
checksums; for the Mockingboard that is [docs/mockingboard-firmware.md](docs/mockingboard-firmware.md).

The SmarTalk's software is in the tree as well, because it is freely
shareable by its makers' own words: the README on Automated Functions' SmarTalk 1.21 disk
says, "Please feel free to
share the new version of the SmarTalk software with anyone who needs it." So `S_TALK.EXE`
is here exactly as it is on that disk, never patched, under Automated Functions' own
copyright (1995, all rights reserved), not our MIT licence.
[`firmware/automated-functions-smartalk/README.txt`](firmware/automated-functions-smartalk/README.txt)
has its notice and checksum. The Android app from GitHub carries it; the Apple apps
don't: like every other device's software, you import it there yourself.

Artic's `VEST.COM`, the text-to-speech of its SynPhonix cards, is in the tree on the same
footing as Aicom's software. Artic sells nothing today and seems to have closed long ago,
and we tried to reach one of its founders, with no answer. Every copy of VEST carried the serial
number of the card it was sold with; ours has it set to 99999999, so it names no card and
no owner.
[`firmware/artic-synphonix/README.txt`](firmware/artic-synphonix/README.txt) has its
notice and checksum, and how to reach us if you hold its rights. The Apple apps don't
carry it either.

Speech Systems' Super Voice is the one voice whose firmware we deliberately don't carry or
mirror anywhere: not in the repository, not in any package. The
[Color Computer Archive](https://colorcomputerarchive.com) has kept its disk since 3 July 2016,
when it added Speech Systems' applications (EARS, Super Talking Heads, Super Voice and Voice
Control) together with their manuals ([its 2016 updates](https://colorcomputerarchive.com/updates/2016)).
That is where the disk lives, and we'd rather it stay clear that it comes from there than become
a second copy of it ourselves; its manual also asks that it not be reproduced. So each of you
gets it from the archive: in NVDA, **SSI-263 speech data** in the Tools menu downloads it (or
imports your own copy); the SAPI settings program does the same; on Linux, Android and the Apple
apps you import the disk. Only its program, `SUPERTOK.BIN`, is kept, and only when it is the known
one, by its checksum. [Speech Systems' Super Voice](docs/super-voice.md) has the disk's exact
links and checksums, and how each platform gets it.

## Documentation

- [How the SSI-263 learned to speak again](docs/history.md): the whole story, day by day,
  from the first ROM read to this release, and who found what along the way; and every
  device known to have used the SSI-263, from 1982 on.
- [Reading the chip off its die](docs/die.md): how the phoneme ROM was read three separate
  ways from Visual6502's photographs, and what those bits do and don't tell us.
- [Measuring a real SSI-263](docs/measurements.md): how my own Braille Lite 2000 was
  recorded and measured, and the lessons that cost the most to learn.
- [The chip engine](docs/engine.md): what the model does, part by part, and what it
  doesn't do yet.
- [The front ends](docs/front-ends.md): each device's own firmware, and the emulated
  machine it runs on.
- [Open questions](docs/open-questions.md): what we still don't know, where the
  answer would come from, and how you can help.
- [Sources and credits](docs/sources.md): every data sheet, paper, patent, program and
  person this work stands on.

## Layout

| Path | What it is |
|---|---|
| `src/ssi263/` | The chip. `chip.py` is the reference, `params.py` holds every uncertain constant tagged by its source, `native.py` is the same chip in C behind the same interface |
| `src/csrc/` | The chip in C99, the device boards, and the extracted MAME CPU cores with their BSD notices |
| `src/hosts/` | The firmware hosts and native-board bindings. MAME's cores run every device except the Mockingboard (Fake6502); old cores are development references only |
| `src/apps/` | The Blazie emulator apps: Windows, GTK and the Linux terminal |
| `src/platforms/` | Android, Apple, BT Speak and BT Braille, speech-dispatcher |
| `src/data/rom_bits.csv` | The phoneme ROM |
| `src/HOLDOUT.md` | The hold-out rules, and a log of every change to the chip and every look at the hold-out |
| `docs/` | The documentation (see above) |
| `tools/` | Research and check tools: comparisons against the recordings, the C/Python gate, renders; the Linux test suite |
| `nvda/` | The NVDA add-on: each unit's driver, what they share, their builds, and the Windows test suite |
| `sapi/` | The SAPI 5 engine and its installer |
| `python/` | The Python wheel |
| `SSInger/` | The singing plug-in |
| `firmware/` | Aicom's software, the SmarTalk's, Artic's VEST, and the places the other firmware goes (the Super Voice's for building from source only: no package carries it) |
| `third_party/casso/` | From Rob Elmer's Casso (MIT): the ROM extraction the die reading was checked against |

## Building

You'll need 64-bit and 32-bit Python 3.13, and w64devkit GCC in both its x86_64 and i686
builds. The research tools also want numpy, scipy, soundfile and librosa.

Nothing in the repository assumes where those live. Copy `paths.local.example` to
`paths.local` (it stays out of git) and fill in the keys you need, or set the same keys as
`SSI263_<KEY>` environment variables. A script that needs a missing key says which one.
`python tools/check_no_machine_paths.py` makes sure no one's own paths get committed.

```
python src/csrc/build_ssi263speech.py   # the native libraries, 64- and 32-bit, static
python nvda/build_ssi263.py             # the add-on; --dev builds without the Mockingboard's file
```

The add-on lands in `nvda/dist/`. `build_ssi263.py` runs `build_blazie.py`, `build_speakout.py`
and `build_accent.py` for its units, then reads the finished archive back against its sources.
Every shipping CPU but one uses the extracted MAME core: Z180, V40, 8086, 8085 and 6809; the
Mockingboard's 6502 is Fake6502. Packages include both Windows architectures and their
MIT/BSD notices. Unicorn, z180emu and the Python 8085 remain development comparison
references; they are not runtime payloads and no environment switch is needed for MAME.

On Linux it is `./build_linux.sh`. [AGENTS.md](AGENTS.md) has the rest: Android, Apple, and
how we work.

## Testing

| Command | What it checks |
|---|---|
| `python nvda/tools/run_tests.py` | The Windows suite: every check with its must-fail controls, on a desktop of its own, neither seen nor heard. `--quick` runs every check without the controls |
| `sh tools/linux_tests.sh <firmware folder>` | The Linux suite |
| `python tools/check_native_core.py` | The C chip against `chip.py`: internal state exact, PCM identical, under every parameter switch |
| `python tools/check_no_machine_paths.py` | No tracked file names a folder on anyone's own machine |
| `python nvda/tools/pitch_bug.py speakout\|blazie\|accent` | By hand: capital pitch is never left raised |

## Credits

- **Engine, hosts and drivers:** Tamas Geczy (tgeczy), with Claude.
- **Visual6502.org:** the [SSI-263P die shots](http://www.visual6502.org/images/pages/Silicon_Systems_SSI_263P_die_shots.html)
  that everything here was read from. Greg James photographed the die in 203 images, and
  Christian Sattler corrected and stitched them into one 17265 × 14313 picture, from chips
  an anonymous donor sent them. The same page keeps the SSI-263A data sheets and
  programming guide. Without it there would be no ROM, and no chip.
- **The die:** Astra read the SSI-263's phoneme ROM from those shots, reviews the engine,
  and found the Windows-on-ARM fix.
- **Casso:** Rob Elmer, MIT (`third_party/casso/LICENSE`).
- **MAME's CPU cores:** BSD-3-Clause, with each core's authors and pinned source recorded
  under `src/csrc/cpu/mame_*`. Their license notices accompany the add-ons.
- **JUCE:** the plug-in framework SSInger is built with, under its AGPLv3 licence.
- **Fake6502:** the Mockingboard's 6502 core, public domain, through EchoTalk (BSD-3-Clause).
- **Unicorn 2.1.4 and z180emu:** GPL development references for migration comparisons,
  in no release since 0.7.
- **The Accent-PC ROMs** were shared by spacepup.
- **The firmware belongs to its makers:** the Speak-Out to GW Micro (hardware by Daniel
  Weirich, software by Douglas Geoffray), as do the Sounding Board's programs (Douglas
  Geoffray's too), the Accent to Aicom Corporation,
  the Mockingboard's text-to-speech to Sweet Micro Systems, the SmarTalk to Automated
  Functions, Inc., who invited everyone to share its software, the SynPhonix's VEST to Artic
  Technologies, founded by Tim Gargagliano and Dale McDaniel, the Super Voice's program to
  Speech Systems and Del Software. The Braille Lite's firmware is shared with permission.
- The whole story, day by day and with who found what, is in [docs/history.md](docs/history.md).
- Thanks, Derek, for your contributions.
- And thanks to everyone listening, testing and telling me what sounds wrong. That's how
  a chip model turns into a voice you can read with.

## License

The code in this repository is MIT: see [LICENSE](LICENSE). That covers our code only.
The shipping CPU cores retain MAME's BSD-3-Clause terms; Casso retains its MIT notice.
Firmware and the unshipped Unicorn/z180emu development references keep their own terms.

SSInger is the one exception in what you download. Its source here is MIT like the rest, but
it is built with [JUCE](https://github.com/juce-framework/JUCE), the plug-in framework, which
we use under its AGPLv3 licence. JUCE's terms set the licence of the built plug-in, so the
SSInger downloads are AGPLv3 as a whole, in every format and on every system. Each one carries
its notices and names the commit it was built from, and that source is this repository.
[SSInger's third-party list](SSInger/third_party/README.md) has every piece and its licence.
None of this reaches the speech voices: the add-on, the SAPI engine, the apps and the Linux
packages have no JUCE and no GPL code in them.
