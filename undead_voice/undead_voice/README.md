# Undead Voice Engine (v0.1)

## Status (honest)
- Working and tested offline: DSP zombie chain (pitch, formant, rasp, growl, distortion, EQ, breath, compression, reverb, echo, limiter), 5 presets, custom presets.
- Written but NOT yet run on real Windows hardware: live capture/output engine, PySide6 UI, device recovery. Expect small bugs on first run; send me the log at %APPDATA%\UndeadVoiceEngine\app.log.
- NOT done: AI voice conversion. Needs RVC (see below). The AI Engine page says "NOT ACTIVE" until a model exists.
- Installer: scripts included, not built (needs Windows).

## Run
1. Install Python 3.11 (64-bit) from python.org.
2. Install VB-CABLE (vb-audio.com/Cable) and reboot. This is the virtual microphone driver.
3. `pip install -r requirements.txt` then `python app.py`
4. Audio Settings: input = your real mic, output = "CABLE Input". Start Engine.
5. Discord: User Settings > Voice > Input Device = "CABLE Output". Turn OFF noise suppression/auto gain if it sounds thin.
   Roblox: Settings > Microphone = "CABLE Output". Windows: Sound > Input default = "CABLE Output" if Roblox follows default.

## Make it a real app (.exe)
Option A: double-click build.bat on Windows -> dist\UndeadVoiceEngine\UndeadVoiceEngine.exe (and Setup.exe if Inno Setup 6 is installed).
Option B: put this folder in a free GitHub repo; Actions builds UndeadVoiceEngine-Setup.exe for you (Actions tab > latest run > Artifacts).

## Old note
Run build.bat, then compile installer.iss with Inno Setup 6. Uninstall via Windows "Apps & features".

## Troubleshooting
- No audio: start engine, check output device is CABLE Input, check the mic meter moves.
- Others hear your normal voice: the app uses CABLE Output as input? Set it in Discord, not your real mic.
- Latency: lower distortion/reverb doesn't help; the DSP is ~4% CPU. Latency is mostly device buffers. Use WASAPI devices.
- Never set monitor to the same device as the cable (feedback).

## Adding RVC (real AI conversion)
Best candidate: RVC (Retrieval-based Voice Conversion) with a ~200-300 ms chunk and an ONNX/PyTorch model, GPU strongly recommended. You must supply a zombie-style .pth/.onnx model (train one on original/licensed horror voice data; do not use CoD recordings). Drop it in %APPDATA%\UndeadVoiceEngine\models. Inference hook goes in Engine._run before chain.process.
