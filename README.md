# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-skill-morse-code/main/icon.png' card_color='#40A0DB' width='50' height='50' style='vertical-align:bottom'/> Morse Code

Encodes text to International Morse Code, played as generated audible
beeps - "how do you say SOS in morse" beeps out `... --- ...`. Same
generated-audio philosophy as
[ovos-skill-metronome](https://github.com/andlo/ovos-skill-metronome)/
[ovos-skill-tuning-fork](https://github.com/andlo/ovos-skill-tuning-fork):
nothing recorded, nothing to source or license.

It is part of [Emkay](https://github.com/emkay-voice/emkay), OpenVoiceOS in
the browser, and works on any [OpenVoiceOS](https://openvoiceos.org).

[![Build](https://github.com/emkay-voice/ovos-skill-morse-code/actions/workflows/publish.yml/badge.svg)](https://github.com/emkay-voice/ovos-skill-morse-code/actions/workflows/publish.yml)
[![PyPI version](https://img.shields.io/pypi/v/ovos-skill-morse-code.svg)](https://pypi.org/project/ovos-skill-morse-code/)

## Usage
```
"how do you say SOS in morse code"
"play hello world in morse"
"hvordan siger man SOS på morse"    (Danish)
```

## Decode (morse -> text) is not implemented

This skill only *encodes* (text -> beeps). Decoding would require the
user to speak something like "dot dot dot dash dash dash dot dot dot"
and have that reliably transcribed by STT into literal "dot"/"dash"
words - a much less reliable path than encoding, and arguably a
different feature entirely, not a small addition. Left out of this
release rather than built on shaky ground.

## Timing

Standard relative Morse timing units (dash = 3× a dot, gap between
characters = 3× a dot, gap between words = 7× a dot), but a fixed,
short dot duration rather than trying to match a specific "words per
minute" telegraphy convention - the goal is a clearly recognizable
representation, not amateur-radio-accurate speed.

## On a screen

On a device with a screen (Emkay, a Mark II, any OVOS GUI) the code is shown as well as played. Asked as an intent, a signalling lamp flashes with the beeps over the text's characters and their dots and dashes, each character lit while it is sent – drawn in step with the sound, and left on the screen a while afterwards (the stock `SYSTEM_ImageFrame` template; a GUI that doesn't animate SVG shows the characters and their code). Played through OCP ("play hello world in morse"), the whole text and its code become the now-playing picture. Everything is drawn as SVG on the fly, so nothing is downloaded.

## Install
```bash
pip install ovos-skill-morse-code
```

## Development

See [DEVELOPMENT.md](https://github.com/emkay-voice/ovos-skill-morse-code/blob/main/DEVELOPMENT.md).

## Category
**Utility**

## Tags
#morse-code #novelty #ham-radio

## Questions and ideas

Ask, share an idea or show what you made in [Store & Skills](https://github.com/orgs/emkay-voice/discussions/categories/store-skills) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-skill-morse-code/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen.
