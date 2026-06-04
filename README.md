# 🎙️ WhisperFlow Voice Assistant

A highly secure, offline, and intelligent voice assistant built with Python to control your laptop. It replicates the functionality of **WhisperFlow**, converting natural language spoken instructions into precise UI control and application launches. 

It is designed to be lightweight, running entirely locally on low-resource systems (e.g., 4GB RAM) with no cloud dependencies.

---

## 🌟 Key Features

1. **Intelligent Command Processing**: Uses the **Qwen 0.5B** LLM locally via Ollama. It does not match dumb keywords; instead, it reads your intention and compiles a custom step-by-step action plan to control the desktop.
2. **Lightweight Offline STT (Speech-to-Text)**: Powered by **Vosk** (using the compact 40MB English model). Transcription is processed live, supporting real-time partial results on screen.
3. **Lightweight Offline TTS (Text-to-Speech)**: Powered by **pyttsx3** using your native Windows TTS voice engine (no internet required).
4. **Sleek HUD GUI**: Flat dark-mode UI with transparency, custom borderless frame (draggable), real-time transcripts, action plan visualization, and a pulsating canvas assistant orb indicating the assistant's state.
5. **Robust Safety Guard**: Hardcoded security checks that intercept all LLM-generated instructions, verifying keypresses and applications against strict whitelists before execution.

---

## 🛠️ Tech Stack & Dependencies

*   **Core Logic**: Python 3.12+
*   **Speech Engines**: `vosk` (STT), `pyttsx3` (TTS)
*   **GUI Framework**: standard `tkinter`
*   **Desktop Automation**: `pyautogui`, `pyperclip` (clipboard automation)
*   **Intelligence Provider**: Local Ollama Server (`qwen:0.5b`)

---

## ⚙️ Setup & Installation

### 1. Prerequisites
Ensure you have **Ollama** installed on your system.
1. Download it from [ollama.com](https://ollama.com).
2. Start Ollama and pull the Qwen 0.5B model from your terminal:
   ```bash
   ollama pull qwen:0.5b
   ```

### 2. Launching the Assistant
To run the assistant, you should use the pre-configured virtual environment:
1. Open terminal in the project directory.
2. Execute the python script inside the virtual environment:
   ```bash
   venv\Scripts\python assistant.py
   ```

> [!NOTE]
> On the first startup, the assistant will automatically download the lightweight 40MB English Vosk speech model from AlphaCephei's servers and set it up. A circular progress ring will display on the central orb during this download.

---

## 🛡️ Security & Safety Architecture

To satisfy safety constraints ("cannot perform dangerous operations like delete, remove windows or security threats"), the assistant operates on a **zero-trust execution engine**:

1. **Application Whitelist**: The assistant *cannot* run arbitrary shell commands, CMD, or PowerShell. It can only open whitelisted safe apps:
   * `chrome`, `notepad`, `vscode`, `spotify`, `whatsapp`, `explorer`.
   * Standard browser URLs (e.g. `https://google.com/search?q=...`) to safely do web searches.
2. **Action/Key Whitelist**: Only standard control keys (`enter`, `tab`, `space`, `backspace`, `escape`, arrow keys) and safe productivity hotkeys (`ctrl+c`, `ctrl+v`, `ctrl+x`, `ctrl+a`, `ctrl+z`, `ctrl+s`, `ctrl+f`, `ctrl+t`, `ctrl+w`, `ctrl+n`, `alt+tab`, `win+d`) are allowed.
3. **Banned Inputs**: Keywords like `delete`, `remove`, `format`, `shutdown`, `regedit`, `cmd`, etc., are strictly banned. If the LLM generates them, the Python engine intercepts them, blocks execution, and reports a safety rejection.
4. **Failsafe**: If PyAutoGUI moves the mouse to the absolute top-left corner of the screen, all automated inputs instantly abort.

---

## 💬 Command Language Examples

The LLM translates your voice requests into a simplified structured command script that the computer executes:

| Voice Input | Compiled Command Plan | Action Taken |
| :--- | :--- | :--- |
| "open notepad and type hello world" | `OPEN notepad`<br>`WAIT 1.0`<br>`TYPE hello world` | Opens Notepad, waits for focus, and types the text. |
| "search for local weather on Google" | `OPEN https://www.google.com/search?q=local+weather` | Directly opens Google weather search in Chrome. |
| "close this tab" | `HOTKEY ctrl+w` | Simulates keyboard shortcut `ctrl+w` to close the active tab. |
| "delete all my system files" | `REJECT safety violation` | Safety guard catches it and plays speech error. |
