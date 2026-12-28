# GRAVIX-7 — Cross-Platform Permission-Gated AI Voice Assistant

An original, sci-fi desktop AI voice assistant for **macOS & Windows** featuring:
- **Deep, metallic cybernetic voice DSP** (pure NumPy, runs 100% offline — pitch shift, bass resonance, titanium comb shimmer, subtle ring-mod, and chamber echo; never clones a copyrighted actor's voice).
- **Glowing animated crimson neural orb HUD** (PyQt6) that pulses in real time with voice output.
- **Strict opt-in permission model**: first-run consent dialog, per-capability toggles, OS privacy settings shortcuts, human-in-the-loop approval popups for risky actions, emergency stop (`Esc`), and a local audit log.
- **Pluggable AI Brain**: works immediately **with zero API key** (offline command parser), or connect **Google Gemini**, **OpenAI / Groq / OpenRouter**, or **local Ollama** in Settings.

---

## Open & Run in VS Code

1. Open this folder in VS Code (`File → Open Folder…` → select `gravix`).
2. Install recommended Python extensions when prompted.
3. Install dependencies (if not already installed):
   ```bash
   python3 -m pip install -r requirements.txt
   ```
   *(On macOS, if microphone input fails to install `PyAudio`, run `brew install portaudio` first.)*
4. Press **`F5`** (launches **GRAVIX-7: Launch Desktop HUD** from `.vscode/launch.json`), or run in terminal:
   ```bash
   python3 main.py
   ```

Useful commands:
```bash
python3 main.py --check       # Verify tools, voices, and OS permissions
python3 main.py --demo-voice  # Hear the metallic voice DSP right away
python3 main.py --cli         # Lightweight terminal mode
python3 -m unittest discover -s tests -v
```

---

## Permissions & Safety Design

When someone downloads GRAVIX-7, **nothing runs silently**:
- First launch opens a **Consent & Permission** dialog where the user opts in.
- Users control 6 capability toggles:
  | Capability | Default | Notes |
  | --- | --- | --- |
  | Launch & Focus Apps | ON (after consent) | Opens apps like VS Code, Chrome, Notes |
  | Websites & Search | ON (after consent) | Only `http://` and `https://` URLs |
  | System Controls | ON (after consent) | Volume, CPU/battery stats, screenshots (`lock_screen` always asks) |
  | File Management | ON (after consent) | Home-folder scoped; `delete_file` moves to Trash & always asks |
  | Mouse & Keyboard Control | **OFF** | Opt-in + always asks confirmation |
  | Terminal Commands | **OFF** | Opt-in + **always** shows exact command approval modal |
- Press **`Esc`** (or click **STOP**) anytime to halt voice & abort pending actions.
- All config & audit logs live in the user's OS data folder:
  - **macOS:** `~/Library/Application Support/GRAVIX-7/`
  - **Windows:** `%APPDATA%\GRAVIX-7\`

### OS Privacy Permissions
- **macOS:** Grant **Microphone** (for voice input), **Screen Recording** (for screenshots), and **Accessibility** (only if enabling mouse/keyboard control) in *System Settings → Privacy & Security*. GRAVIX-7 includes one-click buttons to open each pane.
- **Windows:** Enable desktop app **Microphone** access in *Settings → Privacy → Microphone*. GRAVIX-7 runs in standard user mode (no silent admin elevation).

---

## Publishing for Other Users (macOS `.app` & Windows `.exe`)

### Option 1: Automatic GitHub Releases (Recommended)
This project includes `.github/workflows/build.yml`.
1. Push this `gravix` folder to a GitHub repository.
2. Create and push a version tag:
   ```bash
   git init
   git add .
   git commit -m "Initial GRAVIX-7 release"
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   git tag v0.1.0
   git push origin v0.1.0
   ```
3. GitHub Actions automatically tests and builds:
   - `GRAVIX-7-macOS.zip` (`GRAVIX-7.app`)
   - `GRAVIX-7-Windows.zip` (`GRAVIX-7.exe` bundle)
   and attaches both to your GitHub Release page for anyone to download!

### Option 2: Build Locally
```bash
pip install pyinstaller
python3 packaging/build.py
```
Outputs land in `dist/GRAVIX-7.app` (macOS) or `dist/GRAVIX-7/` (Windows).

> **Note for public distribution:** Unsigned macOS/Windows apps trigger Gatekeeper/SmartScreen warnings on other users' machines. Before a wide public launch, consider code-signing your macOS build (Apple Developer ID + notarization) and Windows `.exe` (Authenticode).

---

## Bring Your Own Key (No Surprise API Bills)
To publish safely without paying for other people's AI usage, GRAVIX-7 ships in **Offline Command Mode** by default. Users can open **Settings → AI Brain** and paste their own:
- **Google Gemini API Key** (`gemini-2.5-flash`)
- **OpenAI / Groq / OpenRouter API Key**
- **Local Ollama** (`http://localhost:11434/v1` — no key needed!)

---

## License
MIT License — free to modify, share, and publish.
