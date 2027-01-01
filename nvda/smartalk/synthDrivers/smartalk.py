# -*- coding: utf-8 -*-
"""NVDA synthesizer driver: Automated Functions' SmarTalk talking through an emulated SSI-263.

The SmarTalk (1995) was a five-ounce box on the parallel port with an SSI-263 in it; its text-to-speech ran on the PC,
in Automated Functions' DOS program S_TALK.EXE (version 1.21).  Here that program runs on MAME's 8086 inside NVDA's
process, in ssi263speech.dll (src/csrc/smartalk: the box on LPT1 and the host's lockstep with the chip, st_host.h;
the voice's text path, st_voice.h): its letter-to-sound rules, its dictionary and its inflection are the originals,
byte for byte, driving a register-level model of the SSI-263.  Nothing is recorded or concatenated.

NVDA's side (the worker thread, the player, index and done callbacks, cancel) is the units' shared one,
ssi263_unit.py's TextBoxDriver; this file declares what is the SmarTalk's.

The settings are the box's own: rate and pitch 0-9 (ESC > and ESC P), tone A-Z as the variant (ESC {), its
inflection on or off (ESC m); the volume is the audio's, with the box's own set to its top step (ESC < 9) so it is
as loud as the other units (st_voice.h).  It runs inside the 0.8 add-on's driver
(synthDrivers/ssi263.py), not as an add-on of its own.  The software is Automated Functions', not ours.
"""

import os

from autoSettingsUtils.utils import StringParameterInfo
from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting

_HERE = os.path.dirname(__file__)
_ENGINE_DIR = os.path.join(_HERE, "_ssi263_smartalk")
_SHARED_DIR = os.path.join(_HERE, "_ssi263_shared")

# the engine is this add-on's own package, imported relatively and never through sys.path (speakout.py)
from ._ssi263_shared import ssi263_rates as rates
from ._ssi263_shared.ssi263speech import SmarTalkC, dll_path
from ._ssi263_shared.ssi263_unit import TextBoxDriver
from ._ssi263_shared.ssi263_unit import _first      # noqa: F401 (the tests reach the feed module here)

PART = 160                                # the characters the voice takes as one part (st_voice.h's STV_PART)

FIRMWARE = os.path.join(_ENGINE_DIR, "S_TALK.EXE")
DLL = dll_path(_SHARED_DIR)
VOICES = (("smartalk", "SmarTalk", FIRMWARE),)
TONES = "abcdefghijklmnopqrstuvwxyz"


class SynthDriver(TextBoxDriver):
    name = "smartalk"
    description = "SmarTalk (SSI-263 emulation)"

    supportedSettings = (
        TextBoxDriver.VoiceSetting(),
        TextBoxDriver.VariantSetting(),
        TextBoxDriver.RateSetting(),
        TextBoxDriver.PitchSetting(),
        TextBoxDriver.VolumeSetting(),
        BooleanDriverSetting("voiceInflection", "Voice &inflection (the unit's own on/off)", defaultVal=True),
        BooleanDriverSetting("joinPhrases", "&Join phrases (fewer pauses between words)", defaultVal=True),
        BooleanDriverSetting("numberWords", "Custom n&umber processing (fix digit-by-digit numbers)", defaultVal=True),
        DriverSetting(rates.SETTING_ID, rates.SETTING_LABEL, defaultVal=str(rates.DEFAULT)),
    )

    UNIT = "SmarTalk"
    THREAD = "smartalk-ssi263"
    START_FAILED = "could not start the emulated box"
    SPEECH_FAILED = "speech failed; booting the emulated box again"
    BOX = SmarTalkC
    DLL = DLL
    VOICES = VOICES
    PART = PART
    FAULT = "the emulated SmarTalk failed"

    def _settings(self, startVoice):
        super()._settings(startVoice)
        # rate 50: the box's power-up speed (its rate 3: st_voice.c DEF_RATE); pitch 50: its pitch 5
        self._tone = "i"      # its tone I (TECHMAN.TXT; its V3 setting, the Accent's V5)
        self._inflection = True

    def _apply(self, box):
        box.set(self._rate, self._pitch, TONES.index(self._tone), self._volume, self._inflection, self._numbers)

    def _get_availableVariants(self):
        return {t: StringParameterInfo(t, "Tone %s%s" % (t.upper(), " (default)" if t == "i" else ""))
                for t in TONES}

    def _get_variant(self):
        return self._tone

    def _set_variant(self, v):
        if v in TONES:
            self._tone = v

    def _get_voiceInflection(self):
        return self._inflection

    def _set_voiceInflection(self, v):
        self._inflection = bool(v)
