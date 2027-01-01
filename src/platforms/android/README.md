# SSI-263 Speech for Android: every voice of the NVDA add-ons

An Android text-to-speech engine -- a system voice for TalkBack and every other app -- that speaks with emulated
SSI-263 hardware, with every voice the NVDA add-ons have (Tomi, 0.7.5: "all voices, no exceptions"):

| Voice (Android name) | How it comes | Firmware, emulated |
|---|---|---|
| Aicom Accent-PC (`en-US-accentsa`) | **built in** (Tomi, 2026-09-30); the default while no Braille Lite is imported | the card's 8085 firmware and dictionary ROMs (`u2`, `u3`, `u4`) on MAME's 8085 |
| Aicom Accent-mini (`en-US-accentmini`) | **built in** (0.7.5), when the build has `src/csrc/accentmini` | its DOS driver `SPKEMS.DVC` on an emulated PC, MAME's 8086 |
| Braille Lite 2000, English (`en-US-braillelite`) | **imported** by the user | the unit's June 2003 firmware on MAME's Z180 |
| Braille Lite 2000, Spanish (`es-ES-braillelite`) | **imported** by the user | ONCE's September 2000 firmware on MAME's Z180 |
| GW Micro Speak-Out (`en-US-speakout`) | **imported** by the user (0.7.5): GW Micro's `SPEAKOUT.HEX` | its V40 firmware on MAME's V40 |
| Mockingboard (Sweet Micro Systems) (`en-US-mockingboard`) | **built in** (0.8, the GitHub APK), or imported: `mockingboard-tts-1.1.bin` | Sweet Micro's text-to-speech 1.1 on a 6502 (Fake6502's instructions, via EchoTalk) |
| Mockingboard, early (Sweet Micro Systems) (`en-US-mockingboard-early`) | **built in** the same way, or imported: `mockingboard-tts-early.bin` | the earlier text-to-speech of Mockingboard disk 1, on the same 6502 |
| Braille Lite 2000, German (`de-DE-braillelite`) | **imported** by the user (0.8): the update disk's `Lite2000.BNS` | Blazie's September 2000 firmware on MAME's Z180 |
| Braille Lite 2000, Italian (`it-IT-braillelite`) | **imported** by the user (0.8): the update disk's `Lite2000.BNS` | Blazie's September 2000 firmware on MAME's Z180 |
| Braille 'n Speak 2000, Slovak (`sk-SK-braillenspeak`) | **imported** by the user (0.8): `BS2SLL.BNS` | the Slovak community's firmware on MAME's Z180 |

The data folder keeps 0.8's units under the NVDA add-on's flat names (`Lite2000_de.BNS` + `lite2000_de_fresh.state`,
`Lite2000_it.BNS` + `lite2000_it_fresh.state`, `BS2SLL.BNS` + `bs2sll_fresh.state`, as `sd_voices.c`): both update
disks call theirs `Lite2000.BNS`.

## Languages, as Android sees them

`SsiLanguages.kt` tells Android -- the system's text-to-speech settings, TalkBack's language list and its switching --
what it can speak, the way TGSpeechBox does (`TgsbTtsService.LANGUAGES`, `CheckVoiceData`): every voice's locale,
asked after in ISO 639-2/T and ISO 3166 alpha-3 (two-letter codes and `ger`/`slo` taken too), and a language offered
only while a voice of it can speak. English always (the Accents built in); Spanish, German, Italian and Slovak each
once its Blazie unit's firmware is imported -- until then `LANG_MISSING_DATA` (below zero: a screen reader's switch
to it fails and stays where it was; the settings' "install voice data" opens the import), absent from `onGetVoices`
and from CheckVoiceData's available list (in its unavailable one). A language no voice speaks is
`LANG_NOT_SUPPORTED`. `onGetLanguage` is the chosen voice's language; a request in Spanish, German, Italian or Slovak
gets that language's unit when it is here (the chosen voice when it is that unit), whatever "Use selected voice in all
apps" says; English requests the chosen voice, as before.

Aicom's files and Sweet Micro's are the only firmware the APK carries (`assets/aicom`, with `firmware/AICOM.txt`;
`assets/sweet-micro`, with Sweet Micro's notice); Blazie's and GW Micro's never ship -- each user imports their own,
through one "Import firmware…" that tells them apart by content.

The native part is the same C as the NVDA add-ons' libraries, the SAPI engine and the Linux speech-dispatcher module
(`src/csrc`), cross-built with the NDK; its voices are made through `src/csrc/voices.c`, the voice table the SAPI
engine speaks through, and its PCM is theirs, byte for byte (the tests below prove it on the desktop and on a phone).

The layout, the settings screen and its accessibility patterns come from outspoken's Android app; the stop handling
also borrows TGSpeechBox's.

## The Accents: built in

The Accent-PC's ROMs (u2 64 KB, u3 and u4 32 KB) are read from the APK's assets once and handed to the native side in
memory (`ssa_set_accent_roms`). Each utterance gets a unit of its own, booted as the NVDA driver boots one (2.4 ms on the
A024) and let go afterwards, so an utterance sounds the same whatever came before it: a capital's raised pitch cannot
linger, and a stop needs no flush. The next unit is booted as one is let go. The front end is the NVDA driver's, in C
(`as_voice.c`): its settings commands (ESC R, P, M), currencies, `_clean`, number words (`src/csrc/numwords.c`, the
driver's `ssi263_numwords.py`), the lead trim and the gain.

The Accent-mini's driver (`SPKEMS.DVC`, Aicom's: `firmware/aicom-accent-mini`) is staged beside the ROMs by
`build_android.sh` when `src/csrc/accentmini/am_voice.c` is in the tree, and handed over in memory the same way
(`ssa_set_accent_mini`); its voice is `am_voice.c`, the NVDA Accent driver's "mini" voice in C. It keeps one unit, as
the Speak-Out does, and takes a request's pitch as the driver takes a capital's (below).

The GitHub APK carries Aicom's content and Sweet Micro's (Tomi, 2026-10-10: until a Play Store flavor exists), and
the SmarTalk's S_TALK.EXE (Tomi, 2026-10-24) and the repository's copy of Artic's VEST.COM, its serial set to 99999999
(Tomi, 2026-11-23): `check_apk_no_firmware.py` lets exactly the three ROMs, the Accent-mini's driver, the two
Mockingboard files, S_TALK.EXE and that VEST.COM through, by sha256, each in its own folder with its notice, and
refuses any Blazie or Speak-Out firmware or state, any Apple II disk image, and any other copy of VEST (by its banner:
each holds a real card's serial).

## The Mockingboards: built in, or imported

The two Mockingboard files (Sweet Micro Systems', `mockingboard-tts-1.1.bin` and `mockingboard-tts-early.bin`) are
staged into the APK's `assets/sweet-micro` by `build_android.sh` from the local, gitignored
`firmware/sweet-micro-mockingboard/` -- never committed -- with Sweet Micro's notice
(`notices/Sweet-Micro-Mockingboard-notice.txt`: not ours, here so the card can speak again, removed if its rights
holders ask, not covered by the MIT license). A file not there at build time leaves its voice import only; the build
goes on. The app reads each once and hands it over in memory (`ssa_set_mockingboard`, which takes only that voice's
file, by `mbh_variant`); an imported copy in the data folder wins over it (`ssa_mockingboard_source`: 1 imported,
2 built in), and removing the imported firmware falls back to the built-in copy.

## The imported firmware: the Braille Lite's and the Speak-Out's, never shipped (and the Mockingboards', if wanted)

The APK carries no Braille Lite or Speak-Out firmware -- this app is the one place it cannot ship -- so each user
imports their own, as outspoken and Panthera take their engine data. Setup's one "Import firmware…" (or `am start -n
com.ssi263speech.tts/.SettingsActivity --es import <path|content: URI>`, which skips the confirm
dialog; `--ez removefirmware true` removes all of it) takes either unit's files, told apart by content (below). A
path under `/sdcard` is refused by scoped storage (EACCES); from adb, hand over the file's MediaStore URI with a grant
(push the file to the phone's Download folder first, and `adb shell content call --method scan_volume --uri
content://media --arg external_primary` if MediaStore has not seen it yet):

    adb shell "content query --uri content://media/external/file --projection _id --where \"_display_name='blt2000.exe'\""
    adb shell am start -n com.ssi263speech.tts/.SettingsActivity -d content://media/external/file/<id> \
        --grant-read-uri-permission --es import content://media/external/file/<id>

It takes:

- a zip, with the firmware in any of its folders -- GW Micro's `speakout.zip`, a Braille Lite update, the NVDA add-on
  (`.nvda-addon`), the Blazie emulator's download, the firmware collection, or anyone's own archive
  (`gwmicro/sb.zip`, `gwmicro/speakout.hex`, ...). Every file is judged by its content, never by its name or folder;
  a zip inside it is opened too (one level: a zip inside that one is named in the notes, not opened); a zip holding
  several units' files imports them all;
- one file: the Speak-Out's `SPEAKOUT.HEX`; a Mockingboard's `mockingboard-tts-1.1.bin` or
  `mockingboard-tts-early.bin`, or the disk image it comes from; a `.BNS`, or an update
  program (`.exe`/`.com`) holding the image, raw or as a zip behind its code (`blt2000.exe`), also inside a zip.
- GW Micro's Sounding Board (0.8.5): its two DOS drivers, `SBLOAD.COM` and `SB.COM` version 2.7, each known by its
  sha256 (`ssa_import_soundingboard`), imported only together -- `sb.zip` as GW Micro gave it out (the drivers at its
  top; its manual, viewer and the rest left out), or the two files picked at once. One alone is refused with why. The
  voice, **GW Micro Sounding Board (English)**, is the Speak-Out's voice on the card's own drivers (`sb_host.h` on the
  Accent-mini's 8086), listed only once both are imported. It sits right after the release voices
  (`SSA_SOUNDINGBOARD`, 27), so no voice saved before it moves; a release voice added to the table later would move it.
- Automated Functions' SmarTalk: its `S_TALK.EXE` 1.21. The voice, **SmarTalk (Automated Functions)**, is the box's
  own DOS text-to-speech on the Accent-mini's 8086 (`smartalk/st_voice.h`), after the Sounding Board
  (`SSA_SMARTALK`, 28). Its makers let the program be shared, so the GitHub APK carries it as it carries the
  Mockingboards' files (Tomi, 2026-10-24): `build_android.sh` stages the repository's copy in `assets/smartalk` with
  its notice (`assets/licenses/SmarTalk-software-notice.txt`), `ssa_set_smartalk` takes it in memory (by its sha256
  only), and an imported copy -- known by its sha256 (`ssa_import_smartalk`), from the SmarTalk's disk or the NVDA
  add-on (`_ssi263_smartalk/`) -- wins over it. `check_apk_no_firmware.py` lets exactly that file through, in
  `assets/smartalk` with its notice; the Apple apps carry none. The sliders set its rate, pitch and volume, the
  Inflection switch its inflection, and "Read numbers as words" its number words; its tone is the TSR's own, I.
- The Artic SynPhonix (0.9.5): Artic's `VEST.COM` 1.60. The voice, **Artic SynPhonix**, is the card's own DOS
  text-to-speech on the Accent-mini's 8086 (`synphonix/sp_voice.h`), after the SmarTalk (`SSA_SYNPHONIX`, 29). The
  GitHub APK carries the repository's copy, its serial set to 99999999 (Tomi, 2026-11-23): `build_android.sh` stages
  it in `assets/synphonix` with its notice (`assets/licenses/Artic-VEST-notice.txt`), and `ssa_set_synphonix` takes
  it in memory (by its sha256 only). An imported copy wins over it, and is known by its content, never a hash, since
  every copy holds its own card's serial: VEST 1.60's banner and the serial check the host reads the card's key from
  (`ssa_import_synphonix`, `sph_card_key`), from a Business Vision or SynPhonix disk or the NVDA add-on
  (`_ssi263_synphonix/`). The sliders set its rate, pitch and volume (VEST's own offsets, thirteen pitch steps), the
  Inflection switch its inflection (off: VEST's flat), and "Read numbers as words" its number words. The Apple apps
  carry none.
- Speech Systems' Super Voice (0.9.5): the Color Computer cartridge's own text-to-speech, `SUPERTOK.BIN`, on MAME's
  6809 (`supervoice/sv_voice.h`), after the SynPhonix (`SSA_SUPERVOICE`, 30). **Imported only** (Tomi, 2026-11-23: the
  Color Computer Archive keeps its disk; no APK carries it, and `check_apk_no_firmware.py` refuses the program and the
  disk): the archive's zip, its `SUPERV.DSK`, or the program itself, read by the library's own `sv_firmware_from`
  (`ssa_import_supervoice`); only the program is kept. The sliders set its rate, pitch (the program's inflection
  levels, `svv_pitch_step`) and volume; its numbers are its own (it reads money and numbers up to the trillions), so
  "Read numbers as words" does not reach it.

### The Mockingboards: Sweet Micro's text-to-speech, one file each

`mockingboard-tts-1.1.bin` is the Mockingboard Developers Toolkit disk's six DOS 3.3 files back to back, and
`mockingboard-tts-early.bin` Mockingboard disk 1's four (the earlier text-to-speech, its own rules)
(`tools/mockingboard_firmware.py` makes either from its disk image). Each is known by content alone (`ssa_import.c`):
its sha256 -- `88e1e90f…` and `c7c049b1…`, `src/csrc/mockingboard/mb_host.h`'s `mbh_variant`, the only two files its
host runs. It is written as it is, under its own name; like the Speak-Out's it has no state to make, so it is
checked once (`ssa_probe` says "Hello.") and moved into place, where it wins over the APK's copy. A disk image (a
143,360-byte `.dsk`/`.do` in DOS order or `.po` in ProDOS order, alone or in a zip, in any of its folders)
is taken too: `mb_dsk.h`'s `mb_firmware_from_dsk` reads the files out of it -- the toolkit's give the 1.1 file, disk
1's the early one -- and the file is written exactly as a `.bin` import writes it; another disk is refused with the
disk reader's reason ("a Mockingboard disk, but not the text-to-speech version 1.1 this voice runs", "not a DOS 3.3
disk"). Both voices take the app's rate, pitch (a capital's as an offset, at least one of its inflection steps),
volume and "Read numbers as words" (`mb_voice.h`).

**Finding the disks.** The 1.1 voice's disk is Sweet Micro Systems' *Mockingboard Developers Toolkit* (1984). Two
images of it are known, and both hold the same six files (checked 2026-10-09 against every Mockingboard disk in the
archives below):

| Disk image (as archived) | sha256 |
|---|---|
| `Sweet Micro Systems Mockingboard Developers toolkit 1984.dsk` | `7b2930489cfe8952d0338d2d8751cef3bdca004075161050481da8301d0136a2` |
| `Mockingboard - Developer's Toolkit.dsk`, also archived as `MNBTOOLKIT for IIc.DSK` | `15cfb639ce5d9ca38bb650c8cb9662bcaf2b83282b0822fb2bfcd14463817cad` |

The early voice's is Mockingboard disk 1 (`mockingboard1.dsk`, `0d646bd4…`). They are preserved in the public Apple
II archives: the Asimov archive and its mirrors (its Mockingboard folder, under the sound hardware images) and
ReActiveMicro's Mockingboard software downloads. The other Mockingboard disks there -- the demonstration disks, the
1982 Sound and Speech I and Speech Development System disks, `mockingboard2.dsk` (disk 1's program with other
rules) -- are refused. The app itself names no source: it asks for your own copy of the disk.

### The Speak-Out: GW Micro's SPEAKOUT.HEX

Known by content (`app/src/main/cpp/ssa_import.c`), never by name: an Intel HEX file -- every line a record with a
right checksum, ending with its end-of-file record -- whose text is the known firmware's, sha256 `1c6930c8…`
(`firmware/gw-micro-speakout/README.txt`'s; the same hash `check_apk_no_firmware.py` refuses in an APK). The same text
with its lines ending in LF alone, or with a DOS end-of-file mark after it, is the same firmware and is taken; the file
is then written exactly as GW Micro's. Anything else in Intel HEX form is refused in words: a HEX with a damaged record
("an Intel HEX file, but damaged: line 6's checksum or length is wrong"), one cut short, or another HEX ("not GW
Micro's SPEAKOUT.HEX: its contents are not the Speak-Out firmware this app knows"), each followed by "Only GW Micro's
SPEAKOUT.HEX, as it came, can be imported for the Speak-Out." It has no state to make: the box is checked once
(`ssa_probe` says "Hello.") and moved into place as `SPEAKOUT.HEX` beside the Braille Lite's files.

### The Braille Lite: the releases on the list

Files are known by content, never by name (`src/csrc/blazie/bl_firmware.c`): the ROM image (`F3 C3 xx xx FF
"COPYRIGHT"`) anywhere in a file, and only the releases on the list, by the sha256 of their image (Tomi,
2026-09-30) -- each one booted through its state recipe and heard before it was listed:

| Release | Found on | Image sha256 |
|---|---|---|
| English, June 5, 2003 revision | "FS june2003": `blt2000.exe` and its `BL2ENG.BNS` | `ff8f30ec…` |
| English, ONCE's September 20, 2000 revision | ONCE's "braillehablado" disk: `blite2000/BL2ENG.BNS` | `c840112f…` |
| Spanish, ONCE's September 20, 2000 revision | ONCE's "braillehablado" disk: `blite2000/BL2SPA.BNS` | `eedd606e…` |
| German, the September 20, 2000 revision (0.8) | Blazie's update disk: `Lite2000.BNS` | `9594b476…` |
| Italian, the September 20, 2000 revision (0.8) | Blazie's update disk: `Lite2000.BNS` | `40bf2ad9…` |
| Braille 'n Speak 2000, Slovak (0.8) | `BS2SLL.BNS` | `445203a8…` |

`bl_firmware.h` gives each release's language (`BLV_FW_*`); `ssa_import.c` turns it into the app's voice
(`ssa_blazie_voice`: German 7, Italian 8, Slovak 9 -- the languages' own 2, 3, 4 are the Accent-PC's, the Speak-Out's
and the Accent-mini's indexes) and back into the state recipe (`ssa_blazie_recipe`, `blv_firmware_recipe`: German's
and Italian's the English runs with their own yes, the Slovak unit's the English one), which `nativeMakeState` takes.

Any other image is refused in words: a Braille Lite 2000 release not on the list (another country's may lay its
memory out differently, and its recipe is not known), and another Blazie unit's firmware (Braille 'n Speak, Type 'n
Speak, Braille Lite 18 and 40), which `bl_create`'s firmware sites also refuse. A unit's state (786432 bytes at first;
1310720, 2359296 or 2883584 once its files reach past the RAM's first 256 KB or the flash's first 512 KB; each alone or
with the emulator's clock after it; whatever its name) is never imported, alone or in a zip: the app always makes its
own. Picked alone, it is refused with "This
is a state file, not firmware. Please import only firmware files, or zips containing them, with this tool." (Tomi's
words); in a zip beside firmware (the add-on), it is left out and said so. Refusals are shown in a dialog, kept on
the Setup page and announced to TalkBack.

A unit already here is left as it is (0.9.5): its firmware the same bytes as the copy kept (or, none imported, as the
copy built into the APK), and a Blazie unit's state there and the one its release makes (`blv_state_check`). So the
add-on imported a second time prepares nothing again; the confirmation names only what is new, and when nothing is,
"Everything in ... is already here, unchanged" says so. Another release, or another card's VEST.COM, replaces the one
here; a missing or wrong state is prepared again.

The unit's battery-backed state (it holds what the firmware wrote, so it cannot ship either) is made on the phone
from the firmware (`bl_state.c`): the bns.c runs that made the shipped states, replayed on MAME's Z180, and checked
on the phone against the list's hash for that release (MAME-made: the same bytes on the phone, the desktop and Linux;
the desktop's shipped states, made on z180emu, differ by the recipe's timing and are refused). English, German, Italian and Slovak take a few seconds (150 million instructions), Spanish about a minute
(1150 million Z180 instructions; 71 s for both on the A024); the progress bar moves every 10 million instructions and
TalkBack hears every fifth of the way, no closer than 5 s apart. Then the unit speaks once (`ssa_probe`) and only then
do the files replace what was there, in device-protected storage. Until then the service reports its languages as
missing data and CheckVoiceData fails.

## The Blazie Engineering unit screen

The settings' third button, **Blazie eng. unit** (read out in full: "Blazie Engineering unit"), opens a Blazie unit running in real time on the firmware already
imported for the voices -- one app, no second firmware picker, as Apple's unit tab. Its units are the emulator's own
catalog over the data folder (`emc_list`, `src/apps/blazie/emu_catalog.c`, the list every emulator shell reads): every
unit whose firmware is imported, never one without. A release unit's first start makes its state by its own recipe
(`emc_make_factory`, with its progress shown).

Since 0.8.5 the same import also keeps a release no voice speaks yet -- the Braille 'n Speak 640, the Japanese Braille
Lite, the betas (the release table's rows with no voice) -- for this screen alone, as Apple's: the native side
returns it as `SSA_FW_RELEASE` (100) plus its row (`ssa_import_voice`), the confirmation says it is for the unit
screen, and it lands as `units/<id>.BNS` with its `.label` in the data folder, with no state and no probe (the screen
makes its state on first start). It is never offered or named to the phone's voices. The 640's firmware is never
bundled: only a person's own copy, imported (`check_apk_no_firmware.py` refuses any Blazie image in an APK). The Type
'n Speak's `.TNS` is not taken, on Apple either: no import identifies one by its content yet. Each unit's memory is the app's own (`files/units/`), saved when it is
switched off or the screen is left; the voices' states are only read. The screen never runs a unit unseen.

The keyboard field holds the display as Unicode braille (empty for a unit with none) and takes a hardware keyboard's
keys as they go down and come up, by their places -- Android's scan codes are Linux's input key codes, so
`evdev_key_of` (`src/apps/blazie/evdev_linux.c`, the BT Speak's table) names them, and another layout's keyboard chords
the same; a key with no scan code goes by the character it types. The Braille Lite (and Braille 'n Speak): F D S J K L
dots 1 to 6, the space bar, ; the advance bar and A the back bar, the chord sent when its last key comes up
(`chords.c`), the keys held passed to the unit as they move (so i-chord held through a restart is the cold reset). The
Type 'n Speak: every key its own key event, down and up, Shift, Ctrl and Alt keys of their own (`tns_term.c`); its
first start shows the setup's seven questions. The Back key leaves the screen; keys the unit has no use for are the
screen's. A keyboard connected or put away does not restart the unit (`configChanges`). The sound is an AudioTrack
at 22050 Hz fed 20 ms at a time, beside TalkBack and never in its place. Quick key response is the desktop's.

"Load programs and files into flash" is the Windows, GTK and Apple shells' (`ssa_unit_add_files`, on
`bl_files_xfer.h`'s `blx_add_cp`): the unit switched off and saved, the files chosen in Android's own picker (any
kind, several at once), added to its flash startup folder in one batch, all or nothing, with their times; names it
already has are replaced only when the person says so (the default is not to); the memory as it was kept as
`<state>.before-import`; the unit switched on again if it was on. A unit never started has no memory of its own yet,
and is asked to be switched on once first. The Braille 'n Speak 640 has no file flash: it is refused with the reason.

Whether TalkBack sends the field to a braille display, and how many keys a keyboard reports down at once, are for
testers. Tested on a Nothing Phone (Android 16) with a keyboard made in software (`test/uhid_keys.c`: real scan codes,
two keys down at once) and with scrcpy's `--keyboard=uhid` (a PC's keyboard as the phone's): chords reach the unit,
its options menu opens, its display shows "mini help file".

## Build

    sh build_android.sh                                   # at the repository root
    cd src/platforms/android && ./gradlew assembleDebug assembleRelease
    python src/platforms/android/test/check_apk_no_firmware.py app/build/outputs/apk/release/app-release.apk

`build_android.sh` needs the NDK (`ANDROID_NDK_HOME`, or the newest under `$ANDROID_HOME/ndk`). MAME's Z180, 8085, V40
and 8086 cores are C++17 (no exceptions, no RTTI),
built with the NDK's clang++; libc++ is linked statically into the one `libssi263speech.so` and kept inside it (the
build checks that the library needs nothing beyond libc, libm, libdl and liblog). It writes the libraries to
`app/src/main/jniLibs/<abi>/` and everything else the APK carries to `build/android/assets/` at the repository root
-- the Accent-PC's ROMs (from `firmware/aicom-accent-sa`), the Accent-mini's driver (`firmware/aicom-accent-mini`,
when its voice is in the tree), the two Mockingboard files (from the local `firmware/sweet-micro-mockingboard`, each
when it is there), the licences (the project's MIT, Aicom's notice, MAME's BSD-3-Clause notices for the Z180, 8085,
V40 and 8086 cores, and with the Mockingboard's sources in the tree its 6502's credits: Fake6502's `PINNED.txt` and
EchoTalk's BSD-3-Clause, and Sweet Micro's notice with its files). None of that is committed. A developer build may
carry the firmware, by asking: `SSI263_ANDROID_BUNDLE_FIRMWARE=1` (with `SSI263_FIRMWARE`, default `firmware/blazie`,
the Spanish unit there or in `spanish/`, 0.8's in `german/`, `italian/` and `bns2000/`, under the app's flat names);
never distribute one. Gradle then needs `-Pssi263BundleFirmware=1` too:
without it, staged firmware stops the build (a leftover once rode into a plain `assembleDebug`); and staged
Mockingboard files without Sweet Micro's notice stop it too. `check_apk_no_firmware.py` looks inside an APK (and any
archive in it): Aicom's three ROMs, the Accent-mini's driver and the two Mockingboard files (in `assets/sweet-micro`
only) pass by sha256 and nothing else does -- a Braille Lite ROM image or a unit's state by content, the Speak-Out's
HEX by its hash and any Intel HEX by content, any Apple II disk image by name or content (143,360 or 232,960 bytes,
a WOZ or 2IMG header), firmware, state or ROM files by name, anything else in `assets/aicom` or `assets/sweet-micro`.
`--control <BL2ENG.BNS> <apk>` adds the firmware under a bland name beside the Aicom ROMs and must fail, as must
`--control <bl2_2003_warm.state>`, `--control <SPEAKOUT.HEX>`, `--control <mockingboard-tts-1.1.bin>` (outside its
folder), `--control <a disk image>`, `--control-aicom-flipped` (u2 with one byte changed),
`--control-mockingboard-flipped` and `--control-no-sweet-notice`; `--synthetic` in place of the APK checks an
APK-like zip made on the spot (run_tests uses it). It also checks the licences: MIT (ours and Casso's), the four MAME
notices, Aicom's and the distribution notice present, Sweet Micro's with its files, and no z180emu, GPL text or
Unicorn anywhere, the native libraries included (`tools/check_no_gpl.py`); `--control-gpl` adds z180emu's GPL text
among the licences and must fail.

Release signing reads `signing.properties` beside `settings.gradle.kts` (gitignored), as outspoken's and
TGSpeechBox's builds: `STORE_FILE`, `STORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`. Without it a release stays unsigned.

The app is MIT (Tomi, 0.7: every unit on MAME's cores); MAME's Z180, 8085, V40 and 8086 cores keep their BSD-3-Clause notices,
shipped in the APK. The Setup page's "Licenses and source" shows them all and points to the source on GitHub.

## Test

    python src/platforms/android/test/test_unit_native.py                 # desktop: the unit screen's C (+ its control)
    sh build_android.sh --unit-test arm64-v8a                             # ... for the phone: push it and the firmware,
                                                                          #     run test_unit_native FW_DIR SCRATCH_DIR
    python src/platforms/android/test/test_android_native.py              # desktop: the app's C against the references
    sh build_android.sh --test arm64-v8a
    python src/platforms/android/test/test_android_native.py --adb        # ... and on the attached phone
    SSI263_ANDROID_TEST_BREAK=1 python src/platforms/android/test/test_android_native.py   # control: must FAIL
    SSI263_ANDROID_TEST_BREAK=accent-pitch|accent-glide|accent-reuse|accent-step ...      # the Accents': must FAIL
    SSI263_ANDROID_TEST_BREAK=speakout-pitch|speakout-settings|run-ahead|import-hash ...  # the 0.7.5 ones: must FAIL
    SSI263_ANDROID_TEST_BREAK=line-lift|lift-fresh ...                                     # the line-start lift's: must FAIL
    SSI263_ANDROID_TEST_BREAK=mockingboard-pitch|mockingboard-numbers|import-dsk ...      # the Mockingboards': must FAIL
    SSI263_ANDROID_TEST_BREAK=mockingboard-import-ignored|mockingboard-builtin-ignored|mockingboard-variant ...
    SSI263_ANDROID_TEST_BREAK=smartalk-pitch|smartalk-numbers|import-st ...              # the SmarTalk's: must FAIL
    SSI263_ANDROID_TEST_BREAK=smartalk-import-ignored|smartalk-builtin-ignored ...       # its built-in copy's: FAIL
    SSI263_ANDROID_TEST_BREAK=synphonix-pitch|synphonix-numbers|import-sp ...            # the SynPhonix's: must FAIL
    SSI263_ANDROID_TEST_BREAK=synphonix-import-ignored|synphonix-builtin-ignored ...     # its built-in copy's: FAIL
    python src/platforms/android/test/test_volume_headroom.py              # the default volume, every voice
    python src/platforms/android/test/test_device_service.py [--rate 2.0] [--aloud]
    python src/platforms/android/test/test_import_recreate.py              # on the phone: the screen rebuilt mid-check (#49)
    python src/platforms/android/test/test_import_recreate.py --control    # control (--ez recreatebreak): must FAIL
    python src/platforms/android/test/test_engine_stop_owner.py            # on the phone: a stop ends only its owner's utterance (#51)
    python src/platforms/android/test/test_engine_stop_owner.py --control  # control (--ez stopbreak): must FAIL
    python src/platforms/android/test/test_unit_background.py              # on the phone: a unit never comes on unseen (#52)
    python src/platforms/android/test/test_unit_background.py --control    # control (--ez bgbreak): must FAIL
    python src/platforms/android/test/test_voice_status.py                 # on the phone: Setup names the voice chosen (#55)
    python src/platforms/android/test/test_voice_status.py --control       # control (--ez voicebreak): must FAIL
    python src/platforms/android/test/test_hooks_rebuild.py                # on the phone: the intent runs once, not on a rebuild (P40)
    python src/platforms/android/test/test_hooks_rebuild.py --control      # control (--ez hooksbreak): must FAIL
    python src/platforms/android/test/test_preview_leave.py                # on the phone: Speak stops when the screen is left (P54)
    python src/platforms/android/test/test_preview_leave.py --control      # control (--ez previewbreak): must FAIL
    python src/platforms/android/test/test_device_lift.py                  # on the phone: lift line starts, its three choices
    python src/platforms/android/test/test_device_lift.py --control        # control (--ez liftbreak): must FAIL
                                  [--voice accent|braillelite|speakout|accentmini|mockingboard|both|all]
    python src/platforms/android/test/test_import_native.py               # the import's native part, and the states
    SSI263_IMPORT_TEST_BREAK=1 python src/platforms/android/test/test_import_native.py     # control: must FAIL
    SSI263_IMPORT_TEST_BREAK=hash python src/platforms/android/test/test_import_native.py  # control: must FAIL
    cd src/platforms/android && ./gradlew testDebugUnitTest               # the import's layouts and words, on the JVM
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=1                     # control: the layout cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=state                 # control: the state cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=state-sizes           # control: the larger states' cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=speakout              # control: the Speak-Out cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=mockingboard          # control: the Mockingboard cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=release               # control: the release voices' cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=lift-one              # control: a move where a read's pieces come must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=lift-queued           # control: the system's queued request must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=units                 # control: the unit screen's releases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=soundingboard         # control: the Sounding Board's cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=smartalk              # control: the SmarTalk's cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=synphonix             # control: the SynPhonix's cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=same                  # control: a unit already here taken again: must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=supervoice            # control: the Super Voice's cases must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=flash                 # control: the unit screen's large file must FAIL (#50)
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=dosnames              # control: the DOS-named zips must FAIL (#54)
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=hooks                 # control: the exported screens' hooks must FAIL (P40)
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=voice-order           # control: the Sounding Board under the Speak-Out must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=export                # control: the exported WAV's case must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=unopened              # control: a zip in a zip dropped in silence: must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=words                 # control: the marked words' UTF-8 offsets must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=owner                 # control: the stale stop's case must FAIL
    ./gradlew testDebugUnitTest -Pssi263ImportBreak=preview               # control: the three early-stop cases must FAIL

`test_import_native.py` makes every fixture at test time from the files in the firmware folder (`--firmware`, default
`$SSI263_FIRMWARE`, else `firmware/blazie`, with `spanish/`, `tns/` and `once2000/` -- ONCE's September 2000
`BL2ENG.BNS`, its cases skipped when absent; `german/`, `italian/`, `bns2000/` -- 0.8's units, each made into a state
with its language's recipe and checked against the list and the folder's own, then made to speak, skipped when
absent): the listed releases written as they came, the list, its labels and each language's recipe, an
update program and the 1998 layout, two unknown releases refused, TNSENG.TNS refused, states and noise not firmware;
the states made from the firmware alone must be the listed ones byte for byte (the shipped z180emu-made ones are
refused), speak every case of the Android test within a few samples of the shipped ones, and report their progress every 10 million instructions, steadily. Its controls hold the
wrong chord at the English warm reset, and drop the list (the unknown releases are then taken). The JVM tests
(`app/src/test`) play the native side with a fake and check the zip layouts (top, any folders down, the add-on and the
unified 0.8 add-on's `synthDrivers/_ssi263_unified/_ssi263_blazie/`, the emulator's download, the firmware
collection, an archive of one's own folders with zips and the add-on in it, an
update program inside a zip, `speakout.zip`, both units in one zip), the refusals' words (unknown releases, other
units, a damaged HEX alone and beside firmware, states alone, in a zip and beside firmware) and the choices between
releases; `SsiLanguagesTest.kt` what Android is told about each language with and without each unit imported.

0.8's units in `test_android_native.py` (block `lang`; each when its files are in the firmware folder): a sentence with
its accented letters and "1.234" on a fresh unit at the app's defaults -- number words on, which the unit must not get
(voices.c drops them: it reads its own) -- and the import's probe ("Hallo.", "Ciao.", "Ahoj."), against bl_voice with
the unit's code page (850; Slovak 852) and, for the Italian and Slovak units, the host's `no_echo`; their `.BNS`
judged as voices 7, 8, 9 (`--import`); `ssa_blazie_voice` and `ssa_blazie_recipe` checked in the C program.

`test_android_native.py` also covers 0.7.5's voices and settings. The Braille Lite with run ahead on (its setting,
`blv_set_run_ahead`) against bl_voice running ahead -- and its audio must not be the lockstep's. Its number words
("Read numbers as words", on by default; `blv_set_numbers` with `bl_numbers`), on and off, each on a fresh unit:
"1,234,567", "3.5" and "$12.50" in English, Spain's "1.234.567" and "3,5" in Spanish, against bl_voice with and
without them from a library that has them (`build/win/<arch>/ssi263speech.dll` from `build_ssi263speech.py`, or
`build/linux/libssi263speech.so`; the block is skipped, and said so, without it) -- on and off must differ. The Speak-Out
(`firmware/gw-micro-speakout/SPEAKOUT.HEX`; skipped, and said so, without it) against so_voice driven directly
(`--so-direct`: one kept unit, the settings computed in Python: the request's rate on the slider, the slider's pitch
as the setting and the request's as a capital's offset, the tone, join and short pauses) on 14 cases: rates,
sliders, its own settings, the capitals at 150/75/120 %, a stop and the utterance after it, volume 150, 11 kHz.
The Accent-mini (`firmware/aicom-accent-mini/SPKEMS.DVC`) against am_voice driven directly (`--am-direct`) on 9.
so_voice and am_voice are themselves the NVDA drivers byte for byte (`nvda/tools/so_voice_equiv.py`,
`am_voice_equiv.py`). And the import's native part on the real HEX: as it is, with LF line endings, with a DOS
end-of-file mark, renamed, out of a `speakout.zip` like GW Micro's (its other members not firmware); a digit changed,
the same with its checksum put right (another HEX), one cut short, a text file, all refused; `BL2ENG.BNS` still the
Braille Lite's. Its controls: the Speak-Out's request pitch dropped (`speakout-pitch`), its own settings dropped
(`speakout-settings`), run ahead dropped (`run-ahead`), the number words dropped (`numbers`: always off, as before),
the sha256 check dropped (`import-hash`: another HEX taken).

The Mockingboards (0.8; `firmware/sweet-micro-mockingboard/mockingboard-tts-1.1.bin` and
`mockingboard-tts-early.bin`, never committed: each skipped, and said so, without it), copied into the data folder as
an import leaves them, against mb_voice driven directly on the same file (`--mb-direct`: one kept unit, the settings
computed in Python as the Speak-Out's, the capital's offset at least one of `mbv_pitch_step`'s steps) on 15 cases
each (`mb-`, `mbe-`): rates, sliders, the capitals at 150/75/120 %, the number words on and off (which must differ),
a stop and the utterance after it, volume 150, 11 kHz; and each import's probe. The built-in copies, handed over in
memory as the app does: each voice's "Hello." from its own with no import (`mb-builtin`, `mbe-builtin`: the probe's
PCM), an imported copy winning over it, and neither voice taking the other's file. Its import: each file as it is,
renamed, out of a zip, taken; one byte changed, or cut short, refused. With `MOCKINGBOARD_DISKS` in `paths.local`
(the disk images are never committed; skipped, and said so, without them): the toolkit's `.dsk`, the same in ProDOS
order and in a zip give the 1.1 file; disk 1's the early one (also in ProDOS order, and from a zip's folder); a blank
140 KB disk and `mockingboard2.dsk` are refused with the reader's reason. Its controls: the request's pitch dropped
(`mockingboard-pitch`), the number words dropped (`mockingboard-numbers`), the imported copy ignored
(`mockingboard-import-ignored`), the built-in copies ignored (`mockingboard-builtin-ignored`), either file taken for
either voice (`mockingboard-variant`), the disk image never tried (`import-dsk`); `import-hash` also takes the changed
files. The JVM tests play them with a fake too (each alone, beside the other units one folder down, two folders
down, both disks in one zip; `-Pssi263ImportBreak=mockingboard` must fail those).

The Braille Lite's reference in both is the desktop library the NVDA add-on and Linux ship (`bl.dll` + `ssi263.dll`
from `build_board.py` / `build_native.py`, or `build/linux/libssi263speech.so`), driven the way `sd_ssi263.c` maps
SSIP: the board on MAME's Z180, as the app's -- a library carrying z180emu is refused as a reference. The Accent-PC's is the NVDA Accent add-on's driver itself (`accent_reference.py`: the built
`nvda/dist/accent-build` under the stand-in NVDA of `nvda/tools/fake_nvda_driver_test.py`, its "sa" voice on the
desktop's C host, `accent_pc.dll`), a fresh unit per case, the request's rate and pitch mapped as the app maps them
and the pitch said as a capital's PitchCommand; and its text (currencies, `_clean`, number words) on 22 texts. The
capitals: a request's 150 %, 120 % and 75 % must differ from 100 %, and 100 % again must be byte-identical to the
first. The controls put one bug back each: the request's rate dropped (`1`); its pitch dropped (`accent-pitch`); the
pitch sent as a setting, glided to without snap_pitch (`accent-glide`); one Accent unit kept across utterances
(`accent-reuse`); the plain pitch mapping, 120 % on 100 %'s step (`accent-step`). `test_device_service.py` chooses
each voice through SettingsActivity's `setvoice` hook (and puts the device's choice back) and checks the Accent-PC's
sentence and its capitals through the platform TTS against the NVDA driver, the Braille Lite's against bl_voice --
lockstep, then with run ahead on through the `setrunahead` hook (put back afterwards) -- the Speak-Out's sentence
and capitals against so_voice driven directly from the device's own imported HEX, and the Accent-mini's against
am_voice, at the app's default volume. The Braille Lite's reference runs the device's own unit files (its firmware and the
state it made, read with run-as): a 0.7 import makes MAME's state, an earlier one z180emu's, and the two speak a few
samples apart (Spanish's sentence differs), so a reference from the repository's shipped (z180emu-made) state
(`--firmware-from-repo`) fails on a phone imported on 0.7.

## Settings: rate, pitch, volume, and each unit's own

The app's sliders use the NVDA drivers' scales (rate and pitch 0-100, 50 = the unit's factory rate and pitch: the
Braille Lite's 11 and 16, the Accents' 5 and 5, the Speak-Out's 5 and 3; engine volume 0-200, default 135 (150 before engine v0.16's fuller F1), every
voice: `so_voice` and `am_voice` take up to 200 as `as_voice` and `bl_voice` do, and `test_volume_headroom.py` holds
each voice's loudest line under -0.5 dBFS at the default). Each unit's own settings are its NVDA add-on's, with its
defaults:

| Voice | Settings (Voice settings page) |
|---|---|
| Braille Lite, Braille 'n Speak | tone 0-26 (7); short pauses (on); read numbers as words (on: the driver's custom number processing, English and Spain's Spanish; the German, Italian and Slovak units read their own); run the unit ahead (**experimental**, off; needs short pauses; English and Spanish), as in NVDA, SAPI and Linux; lift line starts (Off, Predictive or Always, as on Apple; off by default; heard on the English unit. Predictive is close to the unit: a text moved to is lifted, a continuous read is not after its first two pieces. Android tells an engine of a stop only while it is still rendering, so the service goes by when each request comes, against the end of the last one's sound: `LineLift.kt`, `test_device_lift.py`. Always lifts every text. 0.9.6's switch, on, is read as Predictive); idle sound off/hiss/whine; voice inflection (on) |
| Speak-Out | tone A-Z (I, the box's own); join phrases (on); shorten pauses between sentences (on) |
| Accents | voice inflection (on: full intonation; off: monotone) |

One difference from the NVDA add-on and SAPI is left: the Braille Lite's "custom number processing" (`bl_numbers`)
is off here, as before 0.7.5 (its desktop reference, `bl.dll`, has no number words); the Accents' number words are on,
as in NVDA. An app's request carries rate and pitch as percentages (100 = normal); they go onto SSIP's scale at 50
per doubling, through `sd_ssi263.c`'s `to100`, and on top of the slider (`cpp/ssa_map.c`). Android applies the
request's volume to its own audio track, so the engine's volume is the slider alone.

The Accent-PC then takes them as the NVDA Accent driver does: rate 0-100 onto ESC R 0-H, pitch onto ESC P 0-9,
inflection on or off onto ESC M0 or M1, the volume as the gain (volume / 100, `SSA_ACCENT_LEVEL` 100: at the
default it peaks at -2.5 dBFS on `test_volume_headroom.py`'s lines, within a decibel of the Braille Lite). Every
pitch is said as the driver says a capital's -- snap_pitch, then ESC P -- so it jumps rather than glides from a
fresh unit's power-up pitch. TalkBack asks for a capital with a raised pitch on the letter's own request; the
Accent's ten pitch steps are coarse, so a request other than 100 % always moves it at least one step
(`ssa_accent_pitch`): 110-120 % would otherwise land on the slider's own step and go unheard.

The Speak-Out and the Accent-mini keep one unit each and take the request's pitch as their NVDA driver takes a
capital's: the slider's pitch as the setting, the difference as `PitchCommand`'s offset, snapped to for the utterance
and restored after it by the voice itself (`sov_speak`, `amv_speak`), moved at least one of the box's ten steps
(`ssa_speakout_pitch`, `ssa_accent_pitch`). The Braille Lite takes it as its pitch setting (32 steps of its own).

**Tell Android which word is being spoken** (Voice settings page, off by default). An Android request carries no
index marks, but an engine can tell the framework which part of the text is being spoken
(`SynthesisCallback.rangeStart`), and TalkBack takes that. With the setting on, the service gives the unit a mark
at every word's start (`SsiWords.kt`: each word's place in UTF-16 for Android and in UTF-8 for the native side)
and reports each word at the frame of the audio where the unit passed its mark (`ssa_start_marked`,
`ssa_reached`). Only a unit's own index marks are used: the English, Danish, Norwegian and Swedish Braille Lite,
the Speak-Out, the Sounding Board, the Accents and the SmarTalk. On the other voices the marks would be estimated
from the utterance's length, which means rendering the unit ahead of the listener; a phone may not have the speed
for it, so those voices speak as before and report no words. It is off by default because a mark at every word
moves some units' pauses (`docs/index-marks.md`), and nobody has listened to it on a phone yet.

## Files

| File | What it does |
|---|---|
| `build.gradle.kts`, `settings.gradle.kts`, `gradle.properties` | The Gradle project (AGP 8.7, Kotlin 2.0), as outspoken's |
| `gradlew`, `gradlew.bat`, `gradle/wrapper/` | The Gradle wrapper (8.13) |
| `.gitignore` | Build output, `jniLibs/`, `local.properties`, `signing.properties` and keystores stay out of git |
| `app/build.gradle.kts` | The app: id `com.ssi263speech.tts`, minSdk 26, three ABIs; takes `build/android/assets` as its assets and refuses to build without the libraries and the staged files; release signing; JUnit for `src/test`, and the tests' control property |
| `app/src/main/AndroidManifest.xml` | The TTS service (direct-boot aware), the settings screen (also the framework's INSTALL_TTS_DATA), the two activities the TTS framework asks, and the file picker it may ask |
| `app/src/main/res/values/strings.xml` | The app's and the engine's names |
| `app/src/main/res/xml/tts_engine.xml` | Tells the framework which screen holds the engine's settings |
| `app/src/main/cpp/ssa_map.h`, `ssa_map.c` | An Android request's rate and pitch onto the voice's scales, the way `sd_ssi263.c` maps SSIP; the test's control switch |
| `app/src/main/cpp/ssa_engine.h`, `ssa_engine.c` | The front end in plain C over `src/csrc/voices.h` (the voices' engines and defaults, units made with `ssv_create_from`): the app's voices and where their files are (the imported ones by path, the Aicom ROMs and driver in memory; the Accent-PC a unit per utterance), the settings and the request's rate and pitch, the boot settings, start, pull in chunks, stop (any thread) and cancel; `ssa_accent_pitch`, `ssa_speakout_pitch`; `ssa_probe`, the import's last check; the tests' controls |
| `app/src/main/cpp/ssa_import.h`, `ssa_import.c` | The import's judgement by content: the Blazie units' (`bl_firmware.h`, each language as the app's voice and back to its state recipe), then the Speak-Out's `SPEAKOUT.HEX` (Intel HEX, the known sha256); the test's control |
| `app/src/main/cpp/ssa_jni.c` | The thin JNI bridge to `ssa_engine` (the Aicom ROMs and driver handed over), and to the import's native part (`ssa_import.h`, `bl_state.h`) |
| `app/src/main/cpp/ssa_unit.h`, `ssa_unit.c` | The unit screen's one running unit, portable C: `emu_unit` behind one lock (the sound thread and the keys), the catalog's units present, a release unit's first state, keys.h keys as Braille Lite chords or Type 'n Speak key events, the display, its memory saved (.new, then put in place); the test's control |
| `app/src/main/cpp/ssa_unit_jni.c` | The thin JNI bridge to `ssa_unit`; a key's scan code named by `evdev_key_of`, else its character |
| `app/src/main/kotlin/com/ssi263speech/tts/SsiNative.kt` | The JNI declarations |
| `.../UnitNative.kt` | The unit screen's JNI declarations |
| `.../UnitActivity.kt` | The Braille Lite unit screen: the units, Switch on and off (and on in one-handed or two-handed mode: dot 6 or dot 3 held, `ssa_unit_hold_at_start`; not for the Type 'n Speak), quick key response, the keyboard field (the display's braille, the keys down and up), the sound on an AudioTrack thread; a debug build logs the keys (`adb logcat -s SsiUnit`); the adb test hook (`--es unit bl-en --ez autostart true`) |
| `.../SsiData.kt` | The units' files: the Accents' ROMs and driver from the APK's assets; the Braille Lite's and the Speak-Out's in device-protected storage -- which voices are imported and as what, the import's move into place, removal; a developer build's bundled firmware |
| `.../FirmwareImport.kt` | What a source holds (no Android in it, so the JVM tests run it): zip layouts, the add-on, update programs, the Speak-Out's HEX, single files; the refusals in words |
| `.../SsiImport.kt` | The import on the phone: the source's bytes, the native judgement, the Braille Lite's states made and checked, each unit made to speak, the files moved into place |
| `.../SsiSettings.kt` | The settings, in device-protected storage, read once per utterance |
| `.../SsiEngine.kt` | The one engine in the process: opens it, lists the voices (the Accents built in, the Braille Lite and the Speak-Out once imported), the default voice, owns it for one utterance at a time |
| `.../EngineOwner.kt` | Who owns the engine's utterance, and the stop that ends only its owner's: the check and the stop one step under a small lock (no Android in it, so the JVM tests run it) |
| `.../SsiTtsService.kt` | The `TextToSpeechService`: voices and languages, the request's voice, rate and pitch, audio streamed block by block, the words reported as they are spoken (when the setting is on), stop |
| `.../SsiWords.kt` | A request's words for the unit's index marks: each one's place as Android counts it and as the native side does |
| `.../SsiLanguages.kt` | What Android is told about each language (no Android context in it, so the JVM tests run it): availability, the voice for a request's language, CheckVoiceData's tags |
| `.../SettingsActivity.kt` | The screen: Setup (the voices, the firmware's import -- the Braille Lite's and the Speak-Out's -- and removal with progress, status, a preview and its export to WAV, the system TTS settings, licences and source) and Voice settings (every voice's own); the adb test hooks (`autospeak`, `ttstest`, `setvoice`, `setrunahead`, `import`, `removefirmware`) |
| `.../Updates.kt` | "Check for updates" (Panthera Speech's): by hand only, the newest `ssi263-speech-<version>.apk` across the recent releases by its own file name (not the tag; drafts and pre-releases skipped), handed to the browser -- the app asks for no install permission. The only use of the INTERNET permission |
| `.../SettingsWidgets.kt` | Headings, the accessible slider, radio buttons and check boxes, from outspoken |
| `.../PreviewPlayer.kt` | The preview: rendered through the engine, played on an AudioTrack, kept as `last-render.wav`; "Export to WAV…" is the same render written to the file chosen in the system's save dialog |
| `.../PreviewRequests.kt` | The screen's Speaks and exports, each with its own stop, set from the click on and never cleared: Stop ends them all, leaving the screen the Speaks (no Android in it, so the JVM tests run it) |
| `.../WavExport.kt` | What the export writes (no Android in it, so the JVM tests run it): the suggested name, `speakout-20261018-164533.wav`, and the 16-bit mono WAV |
| `.../TtsSelfTest.kt` | The service through Android's own client, bound by package name (the default engine untouched): a file render, or a stop |
| `.../CheckVoiceDataActivity.kt` | Answers the framework's voice-data check: English always (the Accent-PC), Spanish, German, Italian and Slovak once their firmware is imported |
| `app/src/test/kotlin/.../FirmwareImportTest.kt` | The JVM tests of `FirmwareImport`, with a fake native side |
| `app/src/test/kotlin/.../UpdatesTest.kt` | The JVM tests of `Updates`: the version read after `ssi263-speech-` (never the 263), the newest APK not the newest tag, drafts and other projects' APKs passed over (org.json's real library for the JVM) |
| `app/src/test/kotlin/.../WavExportTest.kt` | The JVM tests of `WavExport`: the suggested names (the unit, another language's tag, the time) and the file read back as a WAV |
| `app/src/test/kotlin/.../EngineOwnerTest.kt` | The JVM tests of `EngineOwner`: a stop ends its owner's utterance only, also one checked before the next owner's start |
| `app/src/test/kotlin/.../PreviewRequestsTest.kt` | The JVM tests of `PreviewRequests`: the screen left before a Speak's worker or render ran, an export begun after a Stop, Stop and leaving the screen |
| `app/src/test/kotlin/.../SsiLanguagesTest.kt` | The JVM tests of `SsiLanguages`: each language with and without its unit |
| `.../GetSampleTextActivity.kt` | The sample sentence the system's TTS settings speak |
| `licenses/DISTRIBUTION.txt` | The distribution notice the licences dialog shows first (MIT, MAME's cores, the source, Aicom's ROMs and driver, no Braille Lite or Speak-Out firmware) |
| `licenses/Kotlin-LICENSE.txt`, `Kotlin-NOTICE.txt` | The Kotlin runtime's licence (the project's and Casso's MIT licences and MAME's notices are added by `build_android.sh`) |
| `test/test_android_native.c` | The host-side test program: the app's C on the same chip, boards, hosts and voices, each case's PCM hashed; `--texts` (the Accent-PC's text), `--level` (the volume test's measure), `--so-direct` and `--am-direct` (so_voice and am_voice driven directly, the references), `--import` (the import's judgement) |
| `test/test_android_native.py` | Builds and runs it on the desktop (and over adb), and compares with `bl_voice` driven as `sd_ssi263` drives it (lockstep and run ahead), with the NVDA Accent driver, and with so_voice and am_voice driven directly; the capitals; the Speak-Out import; the controls |
| `test/accent_reference.py` | The Accent-PC's reference: the NVDA Accent add-on's driver under the stand-in NVDA, a fresh unit per case |
| `test/test_volume_headroom.py` | The default engine volume keeps headroom, for every voice, with controls |
| `test/test_import_native.py` | The import's native part: the list of releases, the refusals, and the states made on the device, against the listed ones, with their progress |
| `test/test_unit_native.c`, `test_unit_native.py` | The unit screen's native part on real firmware, on the desktop (and the phone: `build_android.sh --unit-test`): keys to the chords and Type 'n Speak events `emu_unit` gets, sample for sample against the unit keyed directly; a chord answered; the others left to the screen; its memory saved and started again; files loaded into flash (an existing name asked, replaced on request, the memory before kept, the unit started from the new one); a release unit's first state; a release kept as units/<id>.BNS (the 640) listed and started; the controls (dots 1 and 4 swapped; the files never written) |
| `test/uhid_keys.c` | A USB keyboard made in software over adb (`/dev/uhid`, the shell user's, no root): a script of keys down and up, real scan codes, several at once -- the device test's keyboard |
| `test/check_apk_no_firmware.py` | An APK carries no firmware but Aicom's three ROMs and the Accent-mini's driver (by sha256): no Blazie or Speak-Out firmware or state, by content and by name; its controls |
| `test/test_device_service.py` | The installed app's TTS service on the phone, every voice and their capitals, the Braille Lite with run ahead, its files' PCM against the same references |
