<p align="center"><img src="docs/img/logo.png" width="96" alt=""></p>
<h1 align="center">Squad RadioCoach</h1>
<p align="center"><img src="docs/img/beta.png" height="33" alt="Beta 0.9.0"></p>
<p align="center">Talk on Squad's voice chat, and a subtitle shows how a soldier would say it.</p>
<p align="center">
  <a href="https://github.com/hamzehmathamneh/squad-radiocoach/releases/latest/download/SquadRadioCoach.zip"><b>Download for Windows</b></a> ·
  <a href="https://hamzehmathamneh.github.io/squad-radiocoach/">Website</a> ·
  <a href="https://github.com/hamzehmathamneh/squad-radiocoach/issues">Report a problem</a>
</p>

> [!WARNING]
> **This is a beta.** It can have bugs, mishear you, or suggest words that are wrong for the moment. If something is wrong, please [open an issue](https://github.com/hamzehmathamneh/squad-radiocoach/issues) with what you said and what it showed.

![You said "people". Two infantry pushing from the north! How far?](docs/img/north.webp)

## What it does

- **Hold V, B or G and talk.** When you let go, your wrong words are shown in red above the right ones.
- **Hold F8 to prepare a call.** Only the app hears you. Tap F8 for a list of common calls.
- **Tap F9 to understand a call.** The last 10 seconds of game sound are explained in plain English.

You can change all keys, the microphone, and the size and place of the subtitle.

![The main window](docs/img/window-radio.png)

## First start

1. Download the zip, unzip it and open `SquadRadioCoach.exe`. Windows may say "unknown publisher", because the app isn't signed. Choose "More info", then "Run anyway".
2. Press **Download** in the app. It gets the 652 MB speech model once. After that it works without internet.
3. Set Squad to **Borderless**. The subtitle can't be shown over Fullscreen.

You need 64-bit Windows 10 or 11, a microphone, and about 1 GB of free memory. It understands English only.

## Privacy and fair play

- Speech is turned into text on your own PC. Sound is never saved or sent anywhere. Only the words you got wrong are remembered, in the app's `data` folder.
- It doesn't read or change the game and never presses keys. It listens to your microphone and your PC's sound, and checks if your voice keys are held.
- It is an unofficial fan tool. Offworld Industries and Easy Anti-Cheat have not made, checked or approved it.

## Run it from the source code

You need Python 3.11, 3.12 or 3.13. Open `Start Squad RadioCoach.bat`; it sets everything up on the first start.

```
python -m unittest                                  run the tests
pip install -r requirements.txt pyinstaller
python build.py                                     build release/SquadRadioCoach.zip
```

## Licence and credits

The source code is under the [MIT licence](LICENSE).

Speech model: [Parakeet TDT 0.6B v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) by NVIDIA, [converted to ONNX](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v2-onnx) by istupakov, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The licences of all other parts are in `licenses.txt` in the download.

<p align="center"><img src="docs/img/made-in-jordan.png" width="260" alt="Made with love in Jordan"></p>
