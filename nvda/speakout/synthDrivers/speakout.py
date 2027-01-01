# -*- coding: utf-8 -*-
"""NVDA synthesizer driver: the Speak-Out (1995) talking through an emulated SSI-263.

The box's own firmware runs on MAME's V40 inside NVDA's process, in ssi263speech.dll (src/csrc/speakout: the board,
the host's lockstep with the chip, and this driver's front end in C since 0.7.5 -- no Python host): its
letter-to-sound rules, number reading and settings are the originals, byte for byte.  Its phoneme frames go to a
register-level model of the SSI-263 chip, whose A/R request drives the firmware exactly as the real chip's did.
Nothing is recorded or concatenated.

NVDA's side (the worker thread, the player, index and done callbacks, cancel) is the units' shared one,
ssi263_unit.py's BoxDriver; this file keeps what is the Speak-Out's: its two boxes, its settings, and how a job is
said to it (a line at a time, the settings sent at begin(), the pitch restored at end());
nvda/tools/native_driver_equiv.py holds it to 0.7.0's Python driver byte for byte.

This add-on carries the Speak-Out's firmware (GW Micro), which is not ours.
"""

import os

from synthDriverHandler import VoiceInfo
from autoSettingsUtils.utils import StringParameterInfo
from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting

_HERE = os.path.dirname(__file__)
_ENGINE_DIR = os.path.join(_HERE, "_ssi263_speakout")
_SHARED_DIR = os.path.join(_HERE, "_ssi263_shared")

# The engine is this add-on's own package, imported relatively and never through sys.path:
# the other add-ons ship modules of the same names, and one process has one module per name.
from ._ssi263_shared import ssi263_rates as rates
from ._ssi263_shared.ssi263speech import SpeakOutC, dll_path
try:
    from ._ssi263_shared.ssi263speech import SoundingBoardC
except ImportError:                       # an engine from before 0.8.5
    SoundingBoardC = None
from ._ssi263_shared.ssi263_unit import BoxDriver, nothing as _nothing
from ._ssi263_shared.ssi263_unit import _flow, _first      # noqa: F401 (the tests reach the feed module here)

FIRMWARE = os.path.join(_ENGINE_DIR, "SPEAKOUT.HEX")
# GW Micro's Sounding Board (0.8.5): the card's DOS drivers beside the Speak-Out's HEX, the same front end -- a second
# voice of this driver when both are there
SOUNDINGBOARD = (os.path.join(_ENGINE_DIR, "SBLOAD.COM"), os.path.join(_ENGINE_DIR, "SB.COM"))
DLL = dll_path(_SHARED_DIR)
TONES = "abcdefghijklmnopqrstuvwxyz"


class SynthDriver(BoxDriver):
    name = "speakout"
    description = "Speak-Out (SSI-263 emulation)"

    supportedSettings = (
        BoxDriver.VoiceSetting(),
        BoxDriver.VariantSetting(),
        BoxDriver.RateSetting(),
        BoxDriver.PitchSetting(),
        BoxDriver.VolumeSetting(),
        BooleanDriverSetting("joinPhrases", "&Join phrases (fewer pauses between words)", defaultVal=True),
        BooleanDriverSetting("shortPauses", "S&horten pauses between sentences", defaultVal=True),
        DriverSetting(rates.SETTING_ID, rates.SETTING_LABEL, defaultVal=str(rates.DEFAULT)),
    )

    UNIT = "Speak-Out"
    THREAD = "speakout-ssi263"
    START_FAILED = "could not start the emulated box"
    SPEECH_FAILED = "speech failed; rebooting the emulated box"
    VOICE_FAILED = "could not switch to the %s"

    @classmethod
    def check(cls):
        return os.path.isfile(FIRMWARE) and os.path.isfile(DLL)

    def _settings(self, startVoice):
        # rate 50: box rate 5, its default; pitch 50: box pitch 3, its default
        self._short = True
        self._tone = "i"      # box tone i, its default
        self._want_voice = self._box_voice = "speakout"     # the worker switches to _want_voice (the Sounding
        # Board, 0.8.5), as to a new sample rate

    # -- settings: the box's own 0-9 / a-z values ----------------------------
    def _get_shortPauses(self):
        return self._short

    def _set_shortPauses(self, v):
        self._short = bool(v)

    def _get_availableVariants(self):
        return {t: StringParameterInfo(t, "Tone %s%s" % (t.upper(), " (default)" if t == "i" else ""))
                for t in TONES}

    def _get_variant(self):
        return self._tone

    def _set_variant(self, v):
        if v in TONES:
            self._tone = v

    @staticmethod
    def _soundingboard_here():
        return SoundingBoardC is not None and all(os.path.isfile(p) for p in SOUNDINGBOARD)

    def _get_availableVoices(self):
        voices = {"speakout": VoiceInfo("speakout", "Speak-Out", "en")}
        if self._soundingboard_here():
            voices["soundingboard"] = VoiceInfo("soundingboard", "Sounding Board (GW Micro)", "en")
        return voices

    def _get_voice(self):
        return self._want_voice

    def _set_voice(self, v):
        # the worker boots the other box before the next utterance, as for a new sample rate
        if v == "soundingboard" and self._soundingboard_here():
            self._want_voice = "soundingboard"
        elif v == "speakout":
            self._want_voice = "speakout"

    def _voice_changed(self):
        return self._want_voice != self._box_voice

    def _voice_wanted(self):
        return self._want_voice

    # -- worker: the only thread that touches the emulated box -----------------
    def _boot(self):
        # power-on, the greeting flushed, punctuation none (NVDA speaks symbols itself): so_voice.c's boot
        self._box_voice = self._want_voice
        if self._box_voice == "soundingboard":
            return SoundingBoardC(DLL, SOUNDINGBOARD[0], SOUNDINGBOARD[1], self._out_rate)
        return SpeakOutC(DLL, FIRMWARE, self._out_rate)

    def _apply(self, box):
        """the settings as they are now; the box sends them at begin() when they changed"""
        box.set(self._rate, self._pitch, TONES.index(self._tone), self._volume, self._join, self._short)

    def _speakJob(self, items):
        box = self._box
        self._apply(box)
        box.begin()
        try:
            self._speakItems(items, box)
        finally:
            # restore the user's pitch only after the capital's audio exists
            box.end()

    def _speakItems(self, items, box):
        for kind, value in (_flow.lines(items) if _flow and self.FLOW and self._join else items):
            if self._cancelFlag.is_set():
                return
            if kind == "break":                  # NVDA's pause: that much silence, here (#71)
                if _flow and hasattr(_flow, "pause"):
                    _flow.pause(value, self._out_rate, self._player.feed, self._cancelFlag.is_set)
                continue
            if kind == "index":
                self._notifyIndex(value)
                continue
            if kind == "line":                   # say all's lines, as one line (ssi263_flow.py)
                parts, marks, chars = _flow.line_text(value, box.prepare)
                # the box's own index marks where it has them (the Speak-Out: Ctrl-E [ x in the text comes back as x
                # when speech reaches it, so_voice.h; the Sounding Board's driver reports them another way, not used
                # yet): one at the front of each text an index stands before, after the joining space
                own = (parts and self.OWN_MARKS and hasattr(box, "own_marks") and box.own_marks()
                       and _flow.say_own(box, parts, marks, self._player.feed, self._notifyIndex,
                                         self._cancelFlag.is_set))
                if parts and not own:
                    box.say(" ".join(parts) + "\r")
                    _flow.play_line(box.render, marks, chars, self._player.feed, self._notifyIndex,
                                    self._cancelFlag.is_set)
                if parts:
                    if box.fault:
                        raise RuntimeError("the emulated V40 faulted")
                for _chars, index in marks:      # (nothing was said: the indexes alone)
                    if not self._cancelFlag.is_set():
                        self._notifyIndex(index)
                continue
            if kind == "pitch":
                self._apply(box)                 # the user's pitch now, the offset on it
                box.pitch(value or 0)
                continue
            text = box.prepare(value)            # currencies ("£2.63": the firmware reads only "$"), clean, strip
            if not text:
                continue
            box.say(text + "\r")
            while not self._cancelFlag.is_set():
                pcm, done = box.render()         # 30 ms of the box; its reading time trimmed at the head
                if pcm and not self._cancelFlag.is_set():
                    self._player.feed(pcm)
                if done:
                    if box.fault:
                        raise RuntimeError("the emulated V40 faulted")
                    break
        if self._cancelFlag.is_set():
            return
        try:
            if self._queue.empty():
                self._player.idle()
            else:
                # NVDA 2021-2023's buffered player holds blocks until it has 300 ms of them,
                # unless a feed carries onDone: without this the last one waited there
                # and came out at the head of the next utterance (a tester, 0.5.0)
                self._player.feed(b"", onDone=_nothing)
        except Exception:
            pass
