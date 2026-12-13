"""
skill OVOS Morse Code

Encodes text to International Morse Code, played as generated audible
beeps - "how do you say SOS in morse" beeps out ... --- ... . Same
generated-audio philosophy as ovos-skill-metronome/ovos-skill-tuning-
fork: nothing recorded, nothing to source or license, everything
built from a sine tone and precise silence gaps.

DECODE (morse -> text) IS NOT IMPLEMENTED
------------------------------------------------
This skill only ENCODES (text -> beeps). Decoding would require the
user to speak something like "dot dot dot dash dash dash dot dot dot"
and have that reliably transcribed by STT into literal "dot"/"dash"
words - a much less reliable path than encoding, and arguably a
different feature (parsing spoken morse-as-words) rather than a small
addition. Left out of this release rather than built on shaky ground.

TIMING
------
Uses standard relative Morse timing units (dot = 1 unit, dash = 3
units, gap within a character's own dots/dashes = 1 unit, gap between
characters = 3 units, gap between words = 7 units), but a fixed dot
duration (DOT_MS) rather than trying to hit a specific "words per
minute" convention real telegraphy uses - the goal here is a clearly
recognizable representation, not amateur-radio-accurate speed.
"""

import base64
import math
import re
import struct
import tempfile
import wave
from pathlib import Path

from ovos_utils.ocp import MediaEntry, MediaType, PlaybackType
from ovos_workshop.decorators import intent_handler
from ovos_workshop.decorators.ocp import ocp_search
from ovos_workshop.skills.common_play import OVOSCommonPlaybackSkill

SAMPLE_RATE = 44100
TONE_FREQUENCY = 600  # Hz - standard-ish CW practice tone
DOT_MS = 80
DASH_MS = DOT_MS * 3
INTRA_CHAR_GAP_MS = DOT_MS       # gap between dots/dashes of the SAME character
INTER_CHAR_GAP_MS = DOT_MS * 3   # gap between characters
INTER_WORD_GAP_MS = DOT_MS * 7   # gap between words

CACHE_DIR = Path(tempfile.gettempdir()) / "ovos-skill-morse-code"

MORSE_CODE = {
    "a": ".-", "b": "-...", "c": "-.-.", "d": "-..", "e": ".",
    "f": "..-.", "g": "--.", "h": "....", "i": "..", "j": ".---",
    "k": "-.-", "l": ".-..", "m": "--", "n": "-.", "o": "---",
    "p": ".--.", "q": "--.-", "r": ".-.", "s": "...", "t": "-",
    "u": "..-", "v": "...-", "w": ".--", "x": "-..-", "y": "-.--",
    "z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
}


def text_to_morse(text):
    """Returns a list of morse patterns (e.g. ['...', '---', '...']
    for 'SOS'), one per character, skipping any character not in
    MORSE_CODE (punctuation etc). A space in the input becomes a
    literal 'WORD_GAP' marker in the returned list, so the caller can
    tell "gap between letters" from "gap between words" apart."""
    patterns = []
    for char in text.lower():
        if char == " ":
            patterns.append("WORD_GAP")
        elif char in MORSE_CODE:
            patterns.append(MORSE_CODE[char])
    return patterns


def _append_tone(frames, duration_ms, freq=TONE_FREQUENCY, sample_rate=SAMPLE_RATE):
    n = int(sample_rate * duration_ms / 1000)
    fade_n = max(1, int(n * 0.1))  # short fade in/out avoids clicks between beeps
    for i in range(n):
        t = i / sample_rate
        amp = 0.6
        if i < fade_n:
            amp *= i / fade_n
        elif i > n - fade_n:
            amp *= (n - i) / fade_n
        sample = amp * math.sin(2 * math.pi * freq * t)
        frames.append(struct.pack("<h", int(sample * 32767)))


def _append_silence(frames, duration_ms, sample_rate=SAMPLE_RATE):
    n = int(sample_rate * duration_ms / 1000)
    frames.extend([struct.pack("<h", 0)] * n)


def _generate_morse_wav(path, patterns, sample_rate=SAMPLE_RATE):
    frames = []
    for i, pattern in enumerate(patterns):
        if pattern == "WORD_GAP":
            _append_silence(frames, INTER_WORD_GAP_MS, sample_rate)
            continue
        for j, symbol in enumerate(pattern):
            _append_tone(frames, DOT_MS if symbol == "." else DASH_MS, sample_rate=sample_rate)
            if j < len(pattern) - 1:
                _append_silence(frames, INTRA_CHAR_GAP_MS, sample_rate)
        if i < len(patterns) - 1 and patterns[i + 1] != "WORD_GAP":
            _append_silence(frames, INTER_CHAR_GAP_MS, sample_rate)
    with wave.open(str(path), "w") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sample_rate)
        f.writeframes(b"".join(frames))


def _tone_path_for_text(text):
    """Cached by the exact input text, so repeat requests for the
    same word/phrase don't regenerate identical audio."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() else "_" for c in text.lower())[:80]
    path = CACHE_DIR / f"morse_{safe_name}.wav"
    if not path.exists():
        patterns = text_to_morse(text)
        _generate_morse_wav(path, patterns)
    return str(path)


# "play hello world in morse" is taken by the OCP pipeline before
# padatious, so the skill also answers OCP's search (issue #2). The morse
# is a generated wav, so OCP plays the file itself (PlaybackType.AUDIO)
# and handles stop. OCP only asks skills that support the media type it
# guessed, so AUDIO, MUSIC and GENERIC are accepted and the result echoes
# the query's type.
OCP_MEDIA = [MediaType.AUDIO, MediaType.MUSIC, MediaType.GENERIC]
OCP_CONFIDENCE = 100
SKILL_ROOT = Path(__file__).resolve().parent

# ON A SCREEN (issue #5): the code is drawn as SVG - dots as circles,
# dashes as bars - and sent as data: URIs, so nothing is shipped or
# fetched and any GUI with the stock OVOS templates can show it. The
# intent shows a signalling lamp that flashes with the beeps over the
# characters, each lit while it is sent (morse_signal()). Through OCP the
# whole text becomes the now-playing picture instead (morse_sheet()).
SCREEN_SECONDS = 60
_DOT_R = 10
_DASH_W = 54
_SYMBOL_GAP = 14


def _svg_uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def _symbols_width(pattern):
    return sum(2 * _DOT_R if s == "." else _DASH_W for s in pattern) + _SYMBOL_GAP * (len(pattern) - 1)


def _symbols(pattern, x, cy):
    """SVG shapes for one character's dots and dashes, starting at x."""
    shapes = []
    for symbol in pattern:
        if symbol == ".":
            shapes.append(f'<circle cx="{x + _DOT_R}" cy="{cy}" r="{_DOT_R}"/>')
            x += 2 * _DOT_R
        else:
            shapes.append(f'<rect x="{x}" y="{cy - _DOT_R}" width="{_DASH_W}" '
                          f'height="{2 * _DOT_R}" rx="{_DOT_R}"/>')
            x += _DASH_W
        x += _SYMBOL_GAP
    return "".join(shapes)


def morse_sheet(text):
    """The whole text as one picture: a row per character, the letter
    on the left and its code on the right, kept inside the circle a
    round now-playing cover is cut to. Word gaps are left out."""
    rows = [(c.upper(), MORSE_CODE[c]) for c in text.lower() if c in MORSE_CODE]
    row_h = 2 * _DOT_R + 18
    width = 50 + max(_symbols_width(p) for _, p in rows)
    height = row_h * len(rows)
    # the content box fits inside the circle's inscribed square
    side = max(300, int(max(width, height) * 1.5))
    left = (side - width) / 2
    top = (side - height) / 2
    parts = []
    for i, (char, pattern) in enumerate(rows):
        cy = top + i * row_h + row_h / 2
        parts.append(f'<text x="{left}" y="{cy + 11}" font-family="sans-serif" '
                     f'font-weight="bold" font-size="30">{char}</text>')
        parts.append(_symbols(pattern, left + 50, cy))
    return _svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}">'
                    f'<g fill="#ffffff">{"".join(parts)}</g></svg>')


def timeline(patterns):
    """When each tone sounds and each character is sent, in milliseconds
    from the start - the same timing as _generate_morse_wav(), so a picture
    can keep step with the sound. ([(on, off), ...], [(start, end), ...]
    per character, word gaps left out) and the total length."""
    tones, chars, t = [], [], 0
    for i, pattern in enumerate(patterns):
        if pattern == "WORD_GAP":
            t += INTER_WORD_GAP_MS
            continue
        start = t
        for j, symbol in enumerate(pattern):
            length = DOT_MS if symbol == "." else DASH_MS
            tones.append((t, t + length))
            t += length
            if j < len(pattern) - 1:
                t += INTRA_CHAR_GAP_MS
        chars.append((start, t))
        if i < len(patterns) - 1 and patterns[i + 1] != "WORD_GAP":
            t += INTER_CHAR_GAP_MS
    return tones, chars, t


def _steps(windows, total, on, off):
    """SMIL values/keyTimes for something that is `on` in the windows (ms)
    and `off` otherwise, over `total` ms (calcMode discrete)."""
    times, values = [0.0], [off]
    for a, b in windows:
        times += [a / total, b / total]
        values += [on, off]
    pairs = sorted(dict(zip(times, values)).items())
    return ";".join(v for _, v in pairs), ";".join(f"{k:.4f}" for k, _ in pairs)


#: what a signal page looks like
_LAMP_OFF, _LAMP_ON = "#3a2f12", "#ffd23f"
_LETTER, _LETTER_NOW = "#9aa3b5", "#ffd23f"
_PER_ROW = 6


def morse_signal(text):
    """The text sent as a signalling lamp would (issue #5): a big lamp that
    flashes with the beeps, and every character with its dots and dashes,
    lit while it is sent - SVG animated in step with the sound (SMIL, so
    the browser plays it without any script; a GUI that doesn't animate
    shows the characters and their code). Returns (data URI, seconds)."""
    rows_of = [c for c in text.lower() if c in MORSE_CODE]
    tones, chars, total = timeline(text_to_morse(text))
    total = max(total, 1)
    dur = f"{total / 1000:.3f}s"
    cell, row_h, top = 175, 120, 230
    rows = (len(rows_of) + _PER_ROW - 1) // _PER_ROW or 1
    width = cell * min(_PER_ROW, max(1, len(rows_of))) + 60
    width = max(width, 500)
    height = top + rows * row_h + 20
    lamp_values, lamp_times = _steps(tones, total, _LAMP_ON, _LAMP_OFF)
    parts = [f'<rect width="{width}" height="{height}" fill="#0b1020"/>',
             f'<circle cx="{width / 2}" cy="110" r="78" fill="{_LAMP_OFF}" stroke="#6b5a1e" stroke-width="6">'
             f'<animate attributeName="fill" dur="{dur}" calcMode="discrete" fill="freeze" '
             f'values="{lamp_values}" keyTimes="{lamp_times}"/></circle>']
    used = cell * min(_PER_ROW, len(rows_of))
    for n, (char, window) in enumerate(zip(rows_of, chars)):
        row, col = divmod(n, _PER_ROW)
        in_row = min(_PER_ROW, len(rows_of) - row * _PER_ROW)
        x0 = (width - cell * in_row) / 2 + col * cell
        y = top + row * row_h
        pattern = MORSE_CODE[char]
        values, times = _steps([window], total, _LETTER_NOW, _LETTER)
        dots, x = [], 0
        for symbol in pattern:                       # half size: five dashes fit a cell
            if symbol == ".":
                dots.append(f'<circle cx="{x + 5}" cy="0" r="5"/>')
                x += 10
            else:
                dots.append(f'<rect x="{x}" y="-5" width="27" height="10" rx="5"/>')
                x += 27
            x += 7
        x -= 7
        parts.append(f'<g fill="{_LETTER}"><animate attributeName="fill" dur="{dur}" calcMode="discrete" '
                     f'fill="freeze" values="{values}" keyTimes="{times}"/>'
                     f'<text x="{x0 + cell / 2}" y="{y + 40}" text-anchor="middle" font-family="sans-serif" '
                     f'font-weight="bold" font-size="46">{char.upper()}</text>'
                     f'<g transform="translate({x0 + (cell - x) / 2},{y + 78})">{"".join(dots)}</g></g>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
           f'width="{width}" height="{height}">{"".join(parts)}</svg>')
    return _svg_uri(svg), total / 1000


class MorseCode(OVOSCommonPlaybackSkill):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, supported_media=OCP_MEDIA,
                         skill_icon=str(SKILL_ROOT / "icon.png"), **kwargs)

    def _ocp_text(self, phrase, lang):
        """The text in "hello world in morse (code)" - None unless the
        phrase ends with a morse suffix and has something to encode."""
        text = " ".join(re.findall(r"\w+", (phrase or "").lower()))
        for suffix in sorted(self.voc_list("morse_suffix", lang), key=len, reverse=True):
            suffix = suffix.lower().strip()
            if text.endswith(" " + suffix):
                text = text[: -len(suffix)].strip()
                patterns = text_to_morse(text)
                if patterns and not all(p == "WORD_GAP" for p in patterns):
                    return text
                return None
        return None

    @ocp_search()
    def search_morse(self, phrase, media_type=MediaType.GENERIC):
        text = self._ocp_text(phrase, self.lang)
        if not text:
            return []
        return [MediaEntry(
            uri=f"file://{_tone_path_for_text(text)}",
            title=f"{text} (morse)",
            artist="Morse Code",
            media_type=media_type if media_type in OCP_MEDIA else MediaType.AUDIO,
            playback=PlaybackType.AUDIO,
            match_confidence=OCP_CONFIDENCE,
            image=morse_sheet(text),
            skill_icon=self.skill_icon,
            skill_id=self.skill_id,
        )]

    @intent_handler("play_morse.intent")
    def handle_play_morse(self, message):
        text = (message.data.get("text") or "").strip()
        if not text:
            self.speak_dialog("nothing_to_encode")
            return
        patterns = text_to_morse(text)
        if not patterns or all(p == "WORD_GAP" for p in patterns):
            self.speak_dialog("nothing_encodable", {"text": text})
            return
        self._show_code(text)
        self.play_audio(_tone_path_for_text(text), instant=True)

    def _show_code(self, text):
        """A signalling lamp that flashes with the beeps, and the text's
        characters with their dots and dashes, each lit while it is sent
        (issue #5) - on the screen a while after the sound has ended."""
        image, seconds = morse_signal(text)
        self.gui["title"] = text
        self.gui["image"] = image
        self.gui["caption"] = ""
        self.gui["fill"] = "PreserveAspectFit"
        self.gui["background_color"] = "#0b1020"
        self.gui.show_page("SYSTEM_ImageFrame", override_idle=int(seconds) + SCREEN_SECONDS)
