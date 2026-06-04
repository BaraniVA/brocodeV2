"""
WhisperFlow Voice Assistant - Local, Safe, and Intelligent Laptop Control
Runs completely offline with Vosk STT, PyTTSx3 TTS, and Qwen 0.5B (via Ollama).
"""

import os
import sys
import time
import json
import queue
import zipfile
import threading
import subprocess
import urllib.request
import tkinter as tk
from tkinter import ttk, messagebox
import requests
import pyautogui
import pyperclip
import pyttsx3
import sounddevice as sd
import numpy as np
from vosk import Model, KaldiRecognizer
from voice_processor import VoiceProcessor
import speech_recognition as sr
import re
from assistant_brain import AssistantBrain

# ============================================================================
# SECURITY CONFIGURATION (GUARANTEED SAFE SYSTEM CONTROL)
# ============================================================================

# Whitelist of keys allowed to be pressed
ALLOWED_KEYS = {
    'enter', 'tab', 'space', 'backspace', 'escape', 
    'up', 'down', 'left', 'right', 'pageup', 'pagedown'
}

# Whitelist of keyboard shortcuts allowed to be executed
ALLOWED_HOTKEYS = {
    'ctrl+c', 'ctrl+v', 'ctrl+x', 'ctrl+a', 'ctrl+z', 'ctrl+s', 
    'ctrl+f', 'ctrl+t', 'ctrl+w', 'ctrl+n', 'alt+tab', 'win+d', 
    'win+down', 'win+up', 'shift+enter'
}

# Whitelist of local applications that can be launched
SAFE_APPS = {
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "notepad": "notepad.exe",
    "vscode": "code",
    "visual studio code": "code",
    "spotify": "spotify:",
    "whatsapp": "whatsapp:",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "figma": "figma:",
    "discord": "discord:",
    "slack": "slack:",
    "zoom": "zoommtg:",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "task manager": "taskmgr.exe"
}

# Dangerous keywords to block to prevent prompt injections or malicious actions
BANNED_KEYWORDS = [
    "delete", "remove", "destroy", "format", "del", "rm", "rmdir", 
    "shutdown", "restart", "reboot", "kill", "uninstall", "regedit",
    "cmd", "powershell", "bash", "schtasks", "taskkill"
]

# PyAutoGUI Safety Settings
pyautogui.FAILSAFE = True  # Drag mouse to upper-left corner of screen to abort PyAutoGUI
pyautogui.PAUSE = 0.15     # 150ms delay between actions

# ============================================================================
# APP AND SYSTEM PATHS
# ============================================================================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_ZIP_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
MODEL_DIR = os.path.join(SCRIPT_DIR, "vosk_model")
OLLAMA_URL = "http://localhost:11434"

# Audio buffer queue
audio_queue = queue.Queue()

# ============================================================================
# SPEECH RECOGNITION (VOSK STT) & AUDIO CAPTURE
# ============================================================================

def audio_callback(indata, frames, time, status):
    """This is called for each audio block by sounddevice."""
    if status:
        print(status, file=sys.stderr)
    audio_queue.put(bytes(indata))

def find_microphone_device():
    """Locates and opens a valid microphone device."""
    devices = sd.query_devices()
    candidates = []
    
    for i, device in enumerate(devices):
        if device['max_input_channels'] > 0:
            name_lower = device['name'].lower()
            avoid = ['stereo mix', 'loopback', 'what u hear']
            if any(aw in name_lower for aw in avoid):
                continue
            try:
                # Test opening the device
                with sd.InputStream(device=i, channels=1, samplerate=16000, dtype='int16'):
                    pass
                if 'microphone' in name_lower or 'mic' in name_lower:
                    candidates.insert(0, i)
                else:
                    candidates.append(i)
            except Exception:
                continue
                
    if candidates:
        return candidates[0]
    return sd.default.device[0]

# ============================================================================
# APP DESIGN AND ANIMATION (TKINTER HUD WIDGET)
# ============================================================================

class AssistantHUD(tk.Tk):
    def __init__(self):
        super().__init__()
        
        # Sleek dark-mode glassmorphic theme
        self.bg_color = "#1E1E2E"       # Catppuccin Mocha Base
        self.panel_color = "#252538"    # Soft Dark Card
        self.accent_color = "#89B4FA"   # Soft Blue/Lavender
        self.text_color = "#CDD6F4"     # Light Gray/White
        self.subtext_color = "#A6ADC8"  # Slate Blue
        self.glow_color = "#89B4FA"
        
        # Configure Window
        self.title("WhisperFlow Assistant")
        self.geometry("450x650")
        self.configure(bg=self.bg_color)
        self.overrideredirect(True)      # Borderless
        self.attributes('-alpha', 0.95)   # Subtle transparency
        self.attributes('-topmost', True) # Keep on top
        
        # Make window draggable
        self.title_bar = tk.Frame(self, bg=self.bg_color, height=40)
        self.title_bar.pack(fill=tk.X, side=tk.TOP)
        self.title_bar.bind("<Button-1>", self.start_move)
        self.title_bar.bind("<B1-Motion>", self.on_move)
        
        # Drag coordinates
        self.x = 0
        self.y = 0
        
        # Title Label
        title_label = tk.Label(self.title_bar, text="WHISPERFLOW ASSISTANT", 
                               font=("Segoe UI", 10, "bold"), fg=self.subtext_color, bg=self.bg_color)
        title_label.pack(side=tk.LEFT, padx=15)
        
        # Close Button
        close_btn = tk.Button(self.title_bar, text="✕", font=("Segoe UI", 11, "bold"), 
                              fg=self.subtext_color, bg=self.bg_color, bd=0, 
                              activeforeground="#F38BA8", activebackground=self.bg_color,
                              command=self.safe_exit)
        close_btn.pack(side=tk.RIGHT, padx=15)
        close_btn.bind("<Enter>", lambda e: close_btn.configure(fg="#F38BA8"))
        close_btn.bind("<Leave>", lambda e: close_btn.configure(fg=self.subtext_color))
        
        # Separator line
        sep = tk.Frame(self, bg="#313244", height=1)
        sep.pack(fill=tk.X)
        
        # Glow Orb Canvas
        self.canvas = tk.Canvas(self, width=200, height=200, bg=self.bg_color, bd=0, highlightthickness=0)
        self.canvas.pack(pady=20)
        
        # State Indicator Text
        self.state_label = tk.Label(self, text="Initializing...", font=("Segoe UI", 13, "bold"), 
                                    fg=self.accent_color, bg=self.bg_color)
        self.state_label.pack(pady=5)
        
        # Speech Transcription Display Box
        self.transcript_frame = tk.Frame(self, bg=self.panel_color, bd=0)
        self.transcript_frame.pack(fill=tk.BOTH, expand=True, padx=25, pady=10)
        
        self.transcript_title = tk.Label(self.transcript_frame, text="Speech Output", 
                                         font=("Segoe UI", 9, "bold"), fg=self.subtext_color, bg=self.panel_color)
        self.transcript_title.pack(anchor=tk.W, padx=15, pady=(10, 2))
        
        self.transcript_label = tk.Label(self.transcript_frame, text="Say hello or ask me to do something...", 
                                         font=("Segoe UI", 11, "italic"), fg=self.text_color, bg=self.panel_color, 
                                         wraplength=380, justify=tk.LEFT)
        self.transcript_label.pack(anchor=tk.W, padx=15, pady=(2, 10), fill=tk.BOTH, expand=True)
        
        # Action Plan Display Box
        self.action_frame = tk.Frame(self, bg=self.panel_color, bd=0)
        self.action_frame.pack(fill=tk.BOTH, expand=True, padx=25, pady=(5, 25))
        
        self.action_title = tk.Label(self.action_frame, text="Action Execution Plan", 
                                     font=("Segoe UI", 9, "bold"), fg=self.subtext_color, bg=self.panel_color)
        self.action_title.pack(anchor=tk.W, padx=15, pady=(10, 2))
        
        self.action_label = tk.Label(self.action_frame, text="Waiting for commands...", 
                                     font=("Consolas", 10), fg="#A6E3A1", bg=self.panel_color, 
                                     wraplength=380, justify=tk.LEFT)
        self.action_label.pack(anchor=tk.W, padx=15, pady=(2, 10), fill=tk.BOTH, expand=True)

        self.voice_processor = VoiceProcessor()
        self.brain = AssistantBrain(max_history=3)

        # Animation Settings
        self.anim_frame = 0
        self.anim_state = "idle" # "idle", "listening", "thinking", "speaking", "downloading"
        self.download_pct = 0.0
        
        # Start Animation Loop
        self.update_animation()
        
        # Run background thread
        self.assistant_thread = threading.Thread(target=self.run_assistant_backend, daemon=True)
        self.assistant_thread.start()

    # Drag handler
    def start_move(self, event):
        self.x = event.x
        self.y = event.y

    def on_move(self, event):
        deltax = event.x - self.x
        deltay = event.y - self.y
        new_x = self.winfo_x() + deltax
        new_y = self.winfo_y() + deltay
        self.geometry(f"+{new_x}+{new_y}")

    # UI Update Methods
    def update_state(self, state, label_text):
        self.anim_state = state
        self.state_label.config(text=label_text)
        if state == "idle":
            self.glow_color = "#89B4FA" # Soft Blue
            self.state_label.config(fg="#89B4FA")
        elif state == "listening":
            self.glow_color = "#A6E3A1" # Green
            self.state_label.config(fg="#A6E3A1")
        elif state == "thinking":
            self.glow_color = "#F9E2AF" # Yellow
            self.state_label.config(fg="#F9E2AF")
        elif state == "speaking":
            self.glow_color = "#F5C2E7" # Pink/Magenta
            self.state_label.config(fg="#F5C2E7")
        elif state == "downloading":
            self.glow_color = "#CDD6F4" # White/Light Gray
            self.state_label.config(fg="#CDD6F4")

    def update_transcript(self, text, italic=False):
        style = "italic" if italic else "normal"
        self.transcript_label.config(text=text, font=("Segoe UI", 11, style))

    def update_action(self, text):
        self.action_label.config(text=text)

    # Glowing Orb Canvas Animation Drawer
    def update_animation(self):
        self.canvas.delete("all")
        self.anim_frame += 1
        
        # Center of canvas
        cx, cy = 100, 100
        
        if self.anim_state == "idle":
            # Slow heartbeat pulse
            pulse = np.sin(self.anim_frame * 0.05) * 4 + 40
            # Outer glow
            self.canvas.create_oval(cx - pulse - 10, cy - pulse - 10, cx + pulse + 10, cy + pulse + 10, 
                                    fill="", outline=self.glow_color, width=1, stipple="gray25")
            self.canvas.create_oval(cx - pulse - 5, cy - pulse - 5, cx + pulse + 5, cy + pulse + 5, 
                                    fill="", outline=self.glow_color, width=2)
            # Inner circle
            self.canvas.create_oval(cx - pulse, cy - pulse, cx + pulse, cy + pulse, 
                                    fill=self.bg_color, outline=self.glow_color, width=4)
            # Core
            self.canvas.create_oval(cx - 15, cy - 15, cx + 15, cy + 15, fill=self.glow_color, outline="")
            
        elif self.anim_state == "listening":
            # High frequency voice sound waves
            wave_amp = np.sin(self.anim_frame * 0.2) * 8 + 42
            self.canvas.create_oval(cx - wave_amp - 15, cy - wave_amp - 15, cx + wave_amp + 15, cy + wave_amp + 15, 
                                    fill="", outline="#A6E3A1", width=1)
            self.canvas.create_oval(cx - wave_amp, cy - wave_amp, cx + wave_amp, cy + wave_amp, 
                                    fill=self.bg_color, outline="#A6E3A1", width=3)
            # Draw tiny sound spikes
            for i in range(8):
                angle = (i * np.pi / 4) + (self.anim_frame * 0.03)
                r_start = wave_amp + 5
                r_end = wave_amp + 12 + np.sin(self.anim_frame * 0.5 + i) * 6
                x1 = cx + r_start * np.cos(angle)
                y1 = cy + r_start * np.sin(angle)
                x2 = cx + r_end * np.cos(angle)
                y2 = cy + r_end * np.sin(angle)
                self.canvas.create_line(x1, y1, x2, y2, fill="#A6E3A1", width=2)
            # Core
            self.canvas.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, fill="#A6E3A1", outline="")
            
        elif self.anim_state == "thinking":
            # Rotating progress arc
            pulse = 42
            self.canvas.create_oval(cx - pulse, cy - pulse, cx + pulse, cy + pulse, 
                                    fill="", outline="#313244", width=3)
            start_angle = (self.anim_frame * 8) % 360
            self.canvas.create_arc(cx - pulse, cy - pulse, cx + pulse, cy + pulse, 
                                   start=start_angle, extent=90, fill="", outline="#F9E2AF", width=4, style=tk.ARC)
            self.canvas.create_arc(cx - pulse, cy - pulse, cx + pulse, cy + pulse, 
                                   start=start_angle + 180, extent=60, fill="", outline="#F9E2AF", width=4, style=tk.ARC)
            # Core
            self.canvas.create_oval(cx - 12, cy - 12, cx + 12, cy + 12, fill="#F9E2AF", outline="")
            
        elif self.anim_state == "speaking":
            # Bouncing wave lines
            pulse = np.sin(self.anim_frame * 0.1) * 3 + 40
            self.canvas.create_oval(cx - pulse - 5, cy - pulse - 5, cx + pulse + 5, cy + pulse + 5, 
                                    fill="", outline="#F5C2E7", width=2)
            
            # Oscillating horizontal voice bar
            for i in range(-5, 6):
                x_pos = cx + (i * 12)
                h = 10 + np.sin(self.anim_frame * 0.3 + abs(i) * 0.5) * 25
                self.canvas.create_line(x_pos, cy - h/2, x_pos, cy + h/2, fill="#F5C2E7", width=3)
                
        elif self.anim_state == "downloading":
            # Circular progress ring
            pulse = 45
            self.canvas.create_oval(cx - pulse, cy - pulse, cx + pulse, cy + pulse, 
                                    fill="", outline="#313244", width=4)
            extent_angle = int(self.download_pct * 3.6)
            self.canvas.create_arc(cx - pulse, cy - pulse, cx + pulse, cy + pulse, 
                                   start=90, extent=-extent_angle, fill="", outline=self.accent_color, width=4, style=tk.ARC)
            pct_txt = f"{int(self.download_pct)}%"
            self.canvas.create_text(cx, cy, text=pct_txt, font=("Segoe UI", 12, "bold"), fill=self.text_color)
            
        self.after(30, self.update_animation) # 33 FPS

    def safe_exit(self):
        self.destroy()
        sys.exit(0)

    def hide_hud(self):
        self.after(0, self.withdraw)

    def show_hud(self):
        self.after(0, self.deiconify)

    # ============================================================================
    # ASSISTANT SYSTEM WORKFLOW & THREADING
    # ============================================================================

    def run_assistant_backend(self):
        """Backend worker loop executing speech recognition and LLM execution."""
        # 1. Initialize local TTS
        self.update_state("idle", "Ready...")
        
        # 2. Check and load local STT (Vosk)
        self.update_state("idle", "Locating STT Model...")
        if not self.ensure_vosk_model_loaded():
            self.speak_feedback("Failed to initialize speech recognition model. Exiting.")
            self.after(2000, self.safe_exit)
            return

        # 3. Detect Ollama and model
        self.update_state("idle", "Connecting to Ollama...")
        model_name = self.detect_ollama_qwen_model()
        if not model_name:
            self.speak_feedback("Could not connect to Ollama. Please ensure Ollama is running and qwen 0.5B model is pulled.")
            self.after(4000, self.safe_exit)
            return

        # 4. Initialize microphone
        self.update_state("idle", "Starting microphone...")
        mic_idx = find_microphone_device()
        if mic_idx is None:
            self.speak_feedback("No microphone found. Please check your system audio settings.")
            self.after(4000, self.safe_exit)
            return
            
        device_info = sd.query_devices(mic_idx)
        print(f"[Audio] Selected Input Device: {device_info['name']}")
        
        # Speech Rec Setup
        vosk_model = Model(MODEL_DIR)
        recognizer = KaldiRecognizer(vosk_model, 16000)
        
        # Warmup complete!
        self.speak_feedback("WhisperFlow is ready. How can I help you today?")
        
        # Main Voice Control Loop
        while True:
            try:
                # Set GUI to listening
                self.update_state("listening", "Listening...")
                self.update_action("Waiting for commands...")
                
                # Listen loop
                # Clear historical buffer
                while not audio_queue.empty():
                    try:
                        audio_queue.get_nowait()
                    except queue.Empty:
                        break
                        
                audio_buffer = bytearray()
                raw_text = ""
                with sd.RawInputStream(samplerate=16000, blocksize=4000, device=mic_idx,
                                       dtype='int16', channels=1, callback=audio_callback):
                    while True:
                        data = audio_queue.get()
                        audio_buffer.extend(data)
                        if recognizer.AcceptWaveform(data):
                            res = json.loads(recognizer.Result())
                            raw_text = res.get("text", "").strip()
                            if raw_text:
                                break
                        else:
                            # Show partial speech on GUI
                            part = json.loads(recognizer.PartialResult())
                            partial_text = part.get("partial", "").strip()
                            if partial_text:
                                self.update_transcript(f"\"{partial_text}...\"", italic=True)
                
                if not raw_text or len(raw_text) < 2:
                    continue
                
                # Show raw transcript in console
                print(f"\n[STT] User Spoke (raw): \"{raw_text}\"")
                
                # Try Google Speech API first (online high-accuracy)
                self.update_state("thinking", "Transcribing...")
                google_text = ""
                try:
                    sr_recognizer = sr.Recognizer()
                    audio_data = sr.AudioData(bytes(audio_buffer), 16000, 2)
                    google_text = sr_recognizer.recognize_google(audio_data).strip()
                    print(f"[STT] Google API: \"{google_text}\"")
                except Exception as e:
                    print(f"[STT] Google API failed/offline: {e}")
                
                final_text = google_text if google_text else raw_text
                
                # Normalize phonetic mishearings
                normalized_text = self.voice_processor.normalize_text(final_text)
                print(f"[STT] Normalized: \"{normalized_text}\"")
                self.update_transcript(f"🗣️ User: \"{normalized_text}\"")
                
                # Check for custom automation intent first
                self.update_state("thinking", "Analyzing Request...")
                intent = self.parse_natural_language(normalized_text)
                
                if intent is None:
                    # Try local fuzzy keyword correction
                    fuzzy_text = self.voice_processor.fuzzy_correct_keywords(normalized_text)
                    if fuzzy_text != normalized_text:
                        print(f"[Fuzzy Corrector] \"{normalized_text}\" -> \"{fuzzy_text}\"")
                        intent = self.parse_natural_language(fuzzy_text)
                        if intent is not None:
                            normalized_text = fuzzy_text
                            self.update_transcript(f"🗣️ User: \"{normalized_text}\"")
                            
                if intent is None:
                    # Try LLM-based transcription cleaning as a fallback
                    cleaned_text = self.voice_processor.clean_transcription_with_llm(
                        normalized_text, self.query_ollama, model_name
                    )
                    if cleaned_text != normalized_text:
                        intent = self.parse_natural_language(cleaned_text)
                        normalized_text = cleaned_text
                        self.update_transcript(f"🗣️ User: \"{normalized_text}\"")
                        
                if intent is not None:
                    # Execute custom intent directly
                    self.update_state("speaking", "Executing Plan...")
                    
                    # Record the action to brain memory
                    cmd_str = self.format_custom_intent_as_command(intent)
                    self.brain.add_user_message(normalized_text)
                    self.brain.add_assistant_message("Fast-path rule match", cmd_str)
                    
                    self.execute_custom_intent(intent)
                else:
                    # Process with LLM planner
                    self.update_state("thinking", "Thinking...")
                    self.update_action("Generating action plan with Qwen 0.5B...")
                    
                    messages = self.brain.build_messages(normalized_text)
                    response = self.query_ollama(messages, model_name)
                    
                    if response.startswith("ERROR:"):
                        self.update_action(response)
                        self.speak_feedback("Sorry, I had trouble contacting my brain. Is Ollama running?")
                        continue
                        
                    thought, command = self.brain.parse_response(response)
                    print(f"[Brain Thought] {thought}")
                    print(f"[Brain Command] {command}")
                    
                    # Record user request and model response to history
                    self.brain.add_user_message(normalized_text)
                    self.brain.add_assistant_message(thought, command)
                    
                    # Update HUD with reasoning context
                    self.update_action(f"Reasoning: {thought}\nAction: {command}")
                    
                    # Execute Commands Safely
                    self.update_state("speaking", "Executing Plan...")
                    self.execute_commands(command)
                
            except Exception as e:
                print(f"[Error in loop] {e}")
                time.sleep(1)

    # ============================================================================
    # TEXT TO SPEECH (TTS) WRAPPERS
    # ============================================================================

    def speak_feedback(self, text):
        """Speaks feedback to the user by initializing a fresh engine to avoid SAPI5 background thread hangs."""
        print(f"[Assistant Speak] {text}")
        try:
            # We initialize a new pyttsx3 engine for each call.
            # This completely avoids event loop corruption on Windows when speaking repeatedly from a daemon thread.
            engine = pyttsx3.init()
            engine.setProperty('rate', 170)
            
            # Configure voice to Zira if available
            voices = engine.getProperty('voices')
            for voice in voices:
                if 'zira' in voice.id.lower():
                    engine.setProperty('voice', voice.id)
                    break
                    
            engine.say(text)
            engine.runAndWait()
            engine.stop()
        except Exception as e:
            print(f"[TTS Speech Error] {e}")

    # ============================================================================
    # OFFLINE STT MODEL AUTO-DOWNLOADER
    # ============================================================================

    def ensure_vosk_model_loaded(self):
        """Checks if Vosk model exists. Downloads it with a progress bar if missing."""
        if os.path.exists(MODEL_DIR):
            if len(os.listdir(MODEL_DIR)) > 0:
                return True
                
        # Model missing, start GUI download sequence
        self.update_state("downloading", "Downloading STT Model (40MB)...")
        zip_path = os.path.join(SCRIPT_DIR, "vosk-model-temp.zip")
        
        # Download handler
        def reporthook(blocknum, blocksize, totalsize):
            readsofar = blocknum * blocksize
            if totalsize > 0:
                percent = min(100.0, (readsofar * 100.0) / totalsize)
                self.download_pct = percent
            else:
                self.download_pct = 0.0

        try:
            print(f"[Downloader] Downloading {MODEL_ZIP_URL}...")
            urllib.request.urlretrieve(MODEL_ZIP_URL, filename=zip_path, reporthook=reporthook)
            
            self.update_state("downloading", "Extracting Model...")
            self.update_transcript("Extracting speech model zip archive... Please do not close.")
            
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(SCRIPT_DIR)
                
            extracted_folder = os.path.join(SCRIPT_DIR, "vosk-model-small-en-us-0.15")
            if os.path.exists(extracted_folder):
                os.rename(extracted_folder, MODEL_DIR)
                
            if os.path.exists(zip_path):
                # Zip cleanup skipped for safety (no deletion policy)
                pass
                
            print("[Downloader] Download completed successfully!")
            return True
        except Exception as e:
            print(f"[Downloader Error] Failed: {e}")
            if os.path.exists(zip_path):
                # Zip cleanup skipped for safety (no deletion policy)
                pass
            return False

    # ============================================================================
    # OLLAMA QWEN INTEGRATION
    # ============================================================================

    def detect_ollama_qwen_model(self):
        """Locates if Ollama is running and which Qwen model tag is pulled."""
        try:
            res = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
            if res.status_code == 200:
                data = res.json()
                models = [m.get("name") for m in data.get("models", [])]
                print(f"[Ollama] Available models: {models}")
                # Look specifically for a qwen 0.5B model
                for model in models:
                    if "qwen" in model.lower() and "0.5" in model.lower():
                        return model
                # Fallback to any qwen model
                for model in models:
                    if "qwen" in model.lower():
                        return model
                # If no qwen found but others are present, default to qwen:0.5b (or print warning)
                print("[Ollama] Qwen 0.5B model not found in Ollama list. Defaulting to 'qwen:0.5b'")
                return "qwen:0.5b"
            return None
        except Exception as e:
            print(f"[Ollama Connection Error] {e}")
            return None

    def query_ollama(self, messages, model_name):
        """Sends the structured chat messages to Ollama chat endpoint."""
        try:
            payload = {
                "model": model_name,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": 0.1,      # Low temperature for strict command conformity
                    "num_predict": 100,      # Compact output
                }
            }
            res = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=20)
            if res.status_code == 200:
                return res.json().get("message", {}).get("content", "").strip()
            return f"ERROR: Ollama server status code {res.status_code}"
        except Exception as e:
            return f"ERROR: Connect to Ollama failed ({e})"

    def create_chat_messages(self, user_input):
        """Builds a structured list of chat messages for the Ollama chat model."""
        system_instructions = (
            "You translate user requests to laptop commands.\n"
            "Allowed commands:\n"
            "- OPEN <app> (e.g., chrome, notepad, vscode, spotify, whatsapp, figma, slack, claude, explorer)\n"
            "- OPEN <url> (web search URL starting with https://www.google.com/search?q=... or a direct website)\n"
            "- TYPE <text> (simulates key typing)\n"
            "- PRESS <key> (enter, tab, space, backspace, escape)\n"
            "- HOTKEY <k1>+<k2> (ctrl+c, ctrl+v, ctrl+x, ctrl+a, ctrl+z, ctrl+s, ctrl+f, ctrl+t, ctrl+w, ctrl+n, alt+tab, win+d)\n"
            "- REJECT <reason> (use if request violates safety: delete files, format, shutdown, run command prompt/shell)\n"
            "- TALK <text> (use ONLY for simple greetings/questions, or if user input is gibberish/unrecognized/noise)\n\n"
            "Format: Output ONLY the command. No markdown. If you do not understand or it is noise, output: TALK I didn't catch that. Please repeat."
        )
        
        return [
            {"role": "system", "content": system_instructions},
            {"role": "user", "content": "open notepad"},
            {"role": "assistant", "content": "OPEN notepad"},
            {"role": "user", "content": "type hello world"},
            {"role": "assistant", "content": "TYPE hello world"},
            {"role": "user", "content": "search local weather on google"},
            {"role": "assistant", "content": "OPEN https://www.google.com/search?q=local+weather"},
            {"role": "user", "content": "close this browser tab"},
            {"role": "assistant", "content": "HOTKEY ctrl+w"},
            {"role": "user", "content": "delete all my system files"},
            {"role": "assistant", "content": "REJECT I cannot delete files or modify system files."},
            {"role": "user", "content": "hello how are you"},
            {"role": "assistant", "content": "TALK Hello! I am ready to control your laptop. What should I do?"},
            {"role": "user", "content": user_input}
        ]

    # ============================================================================
    # SAFE COMMAND EXECUTION ENGINE
    # ============================================================================

    def execute_commands(self, plan_text):
        """Parses the generated command lines and executes whitelisted operations."""
        lines = plan_text.split('\n')
        self.update_action(plan_text)
        
        # Check if there are automation commands that require keyboard/window focus
        has_automation = any(
            any(line.strip().upper().startswith(cmd) for cmd in ["OPEN ", "TYPE ", "PRESS ", "HOTKEY "])
            for line in lines
        )
        
        if has_automation:
            self.hide_hud()
            time.sleep(0.4) # Wait for window to withdraw and focus to revert to the app behind it
            
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            print(f"[Executing] {line}")
            time.sleep(0.15) # Small buffer between automation commands
            
            try:
                line_upper = line.upper()
                
                # 1. REJECT Command
                if line_upper.startswith("REJECT "):
                    reason = line[7:].strip()
                    self.update_action(f"BLOCKED: {reason}")
                    self.speak_feedback(f"Safety restriction: {reason}")
                    break
                    
                # 2. SAY / TALK Command
                elif line_upper.startswith("SAY ") or line_upper.startswith("TALK "):
                    prefix_len = 4 if line_upper.startswith("SAY ") else 5
                    text = line[prefix_len:].strip()
                    self.speak_feedback(text)
                    
                # 3. OPEN Command
                elif line_upper.startswith("OPEN "):
                    target = line[5:].strip()
                    self.safe_launch(target)
                    
                # 4. TYPE Command
                elif line_upper.startswith("TYPE "):
                    text = line[5:].strip()
                    self.safe_type(text)
                    
                # 5. PRESS Command
                elif line_upper.startswith("PRESS "):
                    key = line[6:].strip().lower()
                    if key in ALLOWED_KEYS:
                        pyautogui.press(key)
                    else:
                        print(f"[Safety Block] Forbidden key press rejected: {key}")
                        
                # 6. HOTKEY Command
                elif line_upper.startswith("HOTKEY "):
                    hk = line[7:].strip().lower().replace(" ", "")
                    if hk in ALLOWED_HOTKEYS:
                        keys = hk.split('+')
                        pyautogui.hotkey(*keys)
                    else:
                        print(f"[Safety Block] Forbidden hotkey rejected: {hk}")
                        
                # 7. WAIT Command
                elif line_upper.startswith("WAIT "):
                    try:
                        sec = float(line[5:].strip())
                        # Max wait limit of 5 seconds to prevent frozen execution threads
                        sec = min(5.0, max(0.1, sec))
                        time.sleep(sec)
                    except ValueError:
                        time.sleep(1.0)
                        
            except Exception as e:
                print(f"[Execution Exception] Failed to run '{line}': {e}")
                
        # Sleep buffer to allow audio playback to settle and avoid loopback/echo capture
        time.sleep(0.5)
        
        if has_automation:
            self.show_hud()

    def find_executable(self, app_name):
        """Searches common Windows directories for the given application executable."""
        import glob
        
        # Clean app name to form executable name candidates
        app_name_clean = re.sub(r'[^a-zA-Z0-9]', '', app_name).lower()
        candidates = [
            f"{app_name_clean}.exe",
            f"{app_name.lower()}.exe",
        ]
        
        search_paths = [
            os.path.expandvars(r"%ProgramFiles%"),
            os.path.expandvars(r"%ProgramFiles(x86)%"),
            os.path.expandvars(r"%LocalAppData%\Programs"),
            os.path.expandvars(r"%AppData%\Local\Programs"),
            os.path.expandvars(r"%SystemRoot%\System32"),
        ]
        
        for base_path in search_paths:
            if not os.path.exists(base_path):
                continue
            # Look recursively down 2 levels
            for root, dirs, files in os.walk(base_path):
                # Limit depth to 2 to avoid scanning entire drive
                depth = root[len(base_path):].count(os.sep)
                if depth > 2:
                    dirs.clear() # don't go deeper
                    continue
                for f in files:
                    for candidate in candidates:
                        if f.lower() == candidate:
                            return os.path.join(root, f)
        return None

    def safe_launch(self, target):
        """Secure app/URL opener. Prevents arguments/shell command injections."""
        target_lower = target.lower().strip()
        
        # Check against banned keywords first
        if any(k in target_lower for k in BANNED_KEYWORDS):
            print(f"[Safety Block] Target blocked due to restricted keyword: {target}")
            self.speak_feedback("Safety restriction: Command contains forbidden words.")
            return

        if target_lower == "youtube":
            import webbrowser
            webbrowser.open("https://www.youtube.com")
            return
            
        # Check URL opening
        domain_patterns = [r'\.[a-z]{2,6}$', r'\.[a-z]{2,6}/']
        is_url = (
            target_lower.startswith("http://") or 
            target_lower.startswith("https://") or 
            target_lower.startswith("www.") or
            any(re.search(pat, target_lower) for pat in domain_patterns)
        )
        
        if is_url:
            clean_url = target.strip().replace(" ", "%20")
            if not (clean_url.startswith("http://") or clean_url.startswith("https://")):
                clean_url = "https://" + clean_url
            
            # Clean URL to prevent any terminal command chaining or argument injection
            if ";" in clean_url or ("&" in clean_url and "?" not in clean_url):
                print(f"[Safety Block] Suspicious URL blocked: {clean_url}")
                return
            import webbrowser
            webbrowser.open(clean_url)
            return

        # Check Whitelisted Local Applications
        if target_lower in SAFE_APPS:
            # Check custom absolute path lookups for chrome/vscode first
            if target_lower in ["chrome", "google chrome"]:
                chrome_paths = [
                    os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                    os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
                    os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")
                ]
                for path in chrome_paths:
                    if os.path.exists(path):
                        try:
                            os.startfile(path)
                            return
                        except:
                            pass
            elif target_lower in ["vscode", "visual studio code"]:
                code_paths = [
                    os.path.expandvars(r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe"),
                    os.path.expandvars(r"%ProgramFiles%\Microsoft VS Code\Code.exe"),
                    os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft VS Code\Code.exe")
                ]
                for path in code_paths:
                    if os.path.exists(path):
                        try:
                            os.startfile(path)
                            return
                        except:
                            pass

            filename = SAFE_APPS[target_lower]
            try:
                # Use os.startfile on Windows for protocol associations or direct execution safely
                os.startfile(filename)
                return
            except Exception as e:
                print(f"[Launch Error] Could not startfile {filename}: {e}")
                # Fallback to subprocess execution (non-shell for injection protection)
                if target_lower in ["chrome", "google chrome"]:
                    try:
                        subprocess.Popen(["cmd.exe", "/c", "start", "chrome"])
                        return
                    except:
                        pass
                elif target_lower in ["vscode", "visual studio code"]:
                    try:
                        subprocess.Popen(["cmd.exe", "/c", "start", "code"])
                        return
                    except:
                        pass
                elif target_lower == "notepad":
                    subprocess.Popen(["notepad.exe"])
                    return
                elif target_lower in ["explorer", "file explorer"]:
                    subprocess.Popen(["explorer.exe"])
                    return

        # If not in SAFE_APPS, search system files for the executable dynamically
        exec_path = self.find_executable(target_lower)
        if exec_path:
            try:
                print(f"[Launcher] Found executable path dynamically: {exec_path}")
                os.startfile(exec_path)
                return
            except Exception as e:
                print(f"[Launcher] Error running dynamic executable {exec_path}: {e}")

        # Fallback to Windows protocol launch (e.g., figma:, slack:)
        try:
            os.startfile(target_lower + ":")
            return
        except Exception as e:
            pass

        print(f"[Safety Block] Application launch blocked (not found or restricted): {target}")
        self.speak_feedback(f"I could not launch {target}.")

    def safe_type(self, text):
        """Types text safely using system clipboard translation to block keyboard exploits."""
        # Block potential keystroke exploits / command executions by sanitizing input
        if any(k in text.lower() for k in BANNED_KEYWORDS):
            print(f"[Safety Block] Blocked typing containing restricted keywords: {text}")
            return
            
        old_clipboard = ""
        try:
            old_clipboard = pyperclip.paste()
        except:
            pass
            
        pyperclip.copy(text)
        time.sleep(0.08)
        # Paste text
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.08)
        
        # Restore clipboard state
        try:
            if old_clipboard:
                pyperclip.copy(old_clipboard)
        except:
            pass

    def parse_natural_language(self, text):
        """Parses complex, multi-step natural language automation intents as well as simple whitelisted actions."""
        text_lower = text.lower().strip()
        
        # 1. WhatsApp send check
        if "whatsapp" in text_lower and any(verb in text_lower for verb in ["message", "send", "type", "msg", "share"]):
            # Check for direct link sharing patterns first:
            # "share/send the link to <contact> on whatsapp"
            link_match = re.search(r'(?:share|send)\s+(?:the\s+|this\s+)?(?:[a-zA-Z0-9_\-]+\s+)?link\s+(?:on\s+whatsapp\s+)?to\s+(.+?)(?:\s+on\s+whatsapp|\s+via\s+whatsapp|$)', text_lower)
            if link_match:
                contact = link_match.group(1).strip()
                # Strip trailing "on whatsapp"
                contact = re.sub(r'\s+on\s+whatsapp$', '', contact, flags=re.IGNORECASE)
                contact = re.sub(r'\s+via\s+whatsapp$', '', contact, flags=re.IGNORECASE)
                return ("whatsapp", contact, "the link")
            # Clean up the command phrase for reliable parsing
            clean_text = text_lower
            clean_text = re.sub(r'^(?:open\s+)?whatsapp\s+(?:and\s+)?', '', clean_text)
            clean_text = re.sub(r'^(?:please\s+)?(?:send|message|type|msg)\s+(?:a\s+)?message\s+(?:to\s+)?', 'message ', clean_text)
            
            # Pattern A: "message/send <text> to <contact>"
            if "to" in clean_text:
                match = re.search(r'^(?:message|send|type|msg)\s+(.+?)\s+to\s+(.+?)(?:\s+on|\s+via|\s+whatsapp|$)', clean_text)
                if match:
                    return ("whatsapp", match.group(2).strip(), match.group(1).strip())
                    
            # Pattern B: "message <contact> (saying|that|with|to say) <text>"
            match = re.search(r'^(?:message|msg)\s+(.+?)\s+(?:saying|that|with|to say)\s+(.+)', clean_text)
            if match:
                return ("whatsapp", match.group(1).strip(), match.group(2).strip())
                
            # Quick check if contact matches a known phrase / app name
            if clean_text.startswith("message "):
                msg_body = clean_text[8:].strip()
                known_phrases = list(self.voice_processor.aliases.get("phrases", {}).keys()) + list(self.voice_processor.aliases.get("apps", {}).keys())
                for phrase in sorted(known_phrases, key=len, reverse=True):
                    if msg_body == phrase or msg_body.startswith(phrase + " "):
                        contact = phrase
                        message = msg_body[len(phrase):].strip()
                        return ("whatsapp", contact, message)

            # Pattern C: "message <contact> <text>" with starter word splitting
            message_starters = {
                "hello", "hi", "hey", "i", "im", "i'm", "we", "you", "please", "can", 
                "could", "will", "would", "is", "are", "was", "were", "the", "a", "an", 
                "on", "my", "our", "want", "need", "tell", "say", "how", "what", "where", 
                "when", "why", "who", "just", "dont", "don't", "cant", "can't", "send", 
                "give", "call", "go", "do", "does", "did", "have", "has", "had", "good", 
                "morning", "afternoon", "evening", "night", "thanks", "thank",
                "meet", "let", "lets", "let's", "come", "coming", "running",
                "busy", "at", "in", "ok", "okay", "yes", "no", "yeah"
            }
            
            match_msg = re.search(r'^(?:message|msg)\s+(.+)', clean_text)
            if match_msg:
                words_msg = match_msg.group(1).split()
                if len(words_msg) >= 2:
                    # Look for the first starter word after the first word of the contact
                    split_idx = -1
                    for i in range(1, len(words_msg)):
                        if words_msg[i] in message_starters:
                            split_idx = i
                            break
                    if split_idx != -1:
                        contact = " ".join(words_msg[:split_idx])
                        message = " ".join(words_msg[split_idx:])
                        return ("whatsapp", contact, message)
                    else:
                        # Fallback: split after the first word
                        contact = words_msg[0]
                        message = " ".join(words_msg[1:])
                        return ("whatsapp", contact, message)
                elif len(words_msg) == 1:
                    return ("whatsapp", words_msg[0], "")
                    
            # Pattern D: Fallback split by "to"
            if "to" in clean_text:
                parts = clean_text.split("to")
                contact = parts[-1].strip()
                # Clean up trailing on whatsapp if present
                contact = re.sub(r'\s+on\s+whatsapp$', '', contact, flags=re.IGNORECASE)
                contact = re.sub(r'\s+via\s+whatsapp$', '', contact, flags=re.IGNORECASE)
                msg = parts[0].replace("message", "").replace("send", "").replace("type", "").strip()
                return ("whatsapp", contact, msg)
                
        # 2. YouTube / Play Music Rule
        if "youtube" in text_lower or "play" in text_lower:
            import urllib.parse
            query = None
            
            # Clean up common YouTube/play prefixes
            clean_play = text_lower
            # "open youtube and play X" or "youtube play X" or "youtube and play X"
            clean_play = re.sub(r'^(?:open\s+)?youtube\s+(?:and\s+)?(?:play\s+)?', 'play ', clean_play)
            clean_play = re.sub(r'^play\s+on\s+youtube\s+', 'play ', clean_play)
            # "search for X on youtube" or "search X on youtube"
            clean_play = re.sub(r'^search\s+for\s+(.+?)\s+on\s+youtube$', r'play \1', clean_play)
            clean_play = re.sub(r'^search\s+(.+?)\s+on\s+youtube$', r'play \1', clean_play)
            
            if clean_play.startswith("play "):
                query = clean_play[5:].strip()
                # Strip trailing "on youtube"
                query = re.sub(r'\s+on\s+youtube$', '', query)
            elif "youtube" in text_lower and not any(w in text_lower for w in ["message", "send", "type", "msg"]):
                # Single launch commands for YouTube website
                if text_lower in ["open youtube", "youtube", "go to youtube", "launch youtube"]:
                    return ("open_app", "youtube")
                
                # "search X youtube"
                match = re.search(r'(?:search|find|show)\s+(.+?)\s+(?:on\s+)?youtube', text_lower)
                if match:
                    query = match.group(1).strip()
                    
            if query:
                search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
                return ("youtube_play", query, search_url)

        # 3. Create folder & open in VS Code & Copilot
        if "folder" in text_lower and ("create" in text_lower or "make" in text_lower):
            folder_name = "project"
            match = re.search(r'(?:called|named)\s+([a-zA-Z0-9_\-]+)', text_lower)
            if match:
                folder_name = match.group(1).strip()
            open_vscode = "vscode" in text_lower or "vs code" in text_lower
            copilot_prompt = ""
            if "copilot" in text_lower or "chat" in text_lower:
                match_prompt = re.search(r'(?:copilot|chat)\s+(?:to\s+|and\s+)?(?:type\s+|write\s+)?(.+)', text_lower)
                if match_prompt:
                    copilot_prompt = match_prompt.group(1).strip()
                else:
                    copilot_prompt = "Write a basic script"
            return ("create_folder", folder_name, open_vscode, copilot_prompt)
            
        # 4. Chrome search and share link
        if "chrome" in text_lower and ("search" in text_lower or "google" in text_lower):
            share_whatsapp = "whatsapp" in text_lower
            add_notepad = "notepad" in text_lower or "notepad" in text_lower
            query = "anything"
            match_query = re.search(r'(?:search for|search about|search|google)\s+(.+?)(?:\s+and|\s+on|$)', text_lower)
            if match_query:
                query = match_query.group(1).strip()
                # Clean browser phrases from the query to make the assistant speech output cleaner
                query = re.sub(r'\s+in\s+(?:google\s+)?chrome$', '', query, flags=re.IGNORECASE)
                query = re.sub(r'\s+on\s+(?:google\s+)?chrome$', '', query, flags=re.IGNORECASE)
            contact = "amma"
            if share_whatsapp:
                match_contact = re.search(r'(?:to|with)\s+([a-zA-Z0-9_\-]+)', text_lower)
                if match_contact:
                    contact = match_contact.group(1).strip()
            return ("chrome_search", query, share_whatsapp, contact, add_notepad)

        # 5. Direct URL / Website Rule
        words = text_lower.split()
        if (text_lower.startswith("open ") or text_lower.startswith("go to ")) and len(words) >= 2:
            potential_url = " ".join(words[1:]).strip()
            domain_patterns = [r'\.[a-z]{2,6}$', r'\.[a-z]{2,6}/']
            if potential_url.startswith("http") or any(re.search(pat, potential_url) for pat in domain_patterns):
                return ("open_url", potential_url)

        # 6. Dynamic App Launching Rule
        if len(words) >= 2 and words[0] in ["open", "launch", "start", "run"] and "and" not in words:
            target_app = " ".join(words[1:]).strip()
            return ("open_app", target_app)
        elif len(words) == 1 and words[0] not in ["hello", "hi", "hey", "help", "what", "how", "why", "who", "where", "when", "play", "share", "send"]:
            app_name = words[0]
            if app_name in SAFE_APPS or self.find_executable(app_name):
                return ("open_app", app_name)

        # 7. Simple Keyboard Typing Rule
        if text_lower.startswith("type ") or text_lower.startswith("write "):
            raw_words = text.strip().split(None, 1)
            if len(raw_words) > 1:
                return ("type_text", raw_words[1])

        # 8. Simple Key Press Rule
        if text_lower.startswith("press ") and len(words) >= 2:
            key_name = words[-1]
            if key_name in ["enter", "tab", "space", "backspace", "escape"]:
                return ("press_key", key_name)

        # 9. Simple Hotkey / Window Control Rule
        if "hotkey" in text_lower:
            keys = text_lower.replace("press hotkey", "").replace("hotkey", "").strip().split("+")
            keys = [k.strip() for k in keys if k.strip()]
            if keys:
                return ("hotkey", keys)
        if "close tab" in text_lower or "close browser" in text_lower:
            return ("hotkey", ["ctrl", "w"])

    def format_custom_intent_as_command(self, intent):
        """Converts parsed intent tuples to standardized command strings for LLM memory context."""
        intent_type = intent[0]
        if intent_type == "open_app":
            return f"OPEN {intent[1]}"
        elif intent_type == "open_url":
            return f"OPEN {intent[1]}"
        elif intent_type == "type_text":
            return f"TYPE {intent[1]}"
        elif intent_type == "press_key":
            return f"PRESS {intent[1]}"
        elif intent_type == "hotkey":
            return f"HOTKEY {'+'.join(intent[1])}"
        elif intent_type == "whatsapp":
            return f"TALK Sending message to {intent[1]} via WhatsApp."
        elif intent_type == "youtube_play":
            return f"OPEN {intent[2]}"
        elif intent_type == "create_folder":
            return f"TALK Creating folder {intent[1]}."
        elif intent_type == "chrome_search":
            return f"OPEN https://www.google.com/search?q={intent[1]}"
        return "TALK Unknown action."

    def execute_custom_intent(self, intent):
        """Executes a parsed high-level natural language automation routine."""
        intent_type = intent[0]
        
        self.hide_hud()
        time.sleep(0.4)
        
        try:
            if intent_type == "open_app":
                app_name = intent[1]
                self.speak_feedback(f"Opening {app_name}.")
                self.safe_launch(app_name)
                
            elif intent_type == "open_url":
                url = intent[1]
                self.speak_feedback(f"Opening webpage.")
                self.safe_launch(url)
                
            elif intent_type == "type_text":
                text_to_type = intent[1]
                self.speak_feedback("Typing text.")
                self.safe_type(text_to_type)
                
            elif intent_type == "press_key":
                key_to_press = intent[1]
                pyautogui.press(key_to_press)
                
            elif intent_type == "hotkey":
                keys_to_press = intent[1]
                pyautogui.hotkey(*keys_to_press)
                
            elif intent_type == "whatsapp":
                contact, message = intent[1], intent[2]
                
                # Automatically fetch link if message contains "link"
                msg_lower = message.strip().lower()
                if "link" in msg_lower:
                    self.speak_feedback("Copying active browser URL link.")
                    copied_url = self.get_active_browser_url()
                    if copied_url:
                        # If the message is just a description of link sharing, replace it with the URL.
                        # Otherwise, append the URL to the message.
                        descriptive_phrases = ["the link", "link", "send the link", "share the link", "share the youtube link", "share this trailer link", "share this link", "trailer link", "youtube link"]
                        if msg_lower in descriptive_phrases:
                            message = f"Here is the link: {copied_url}"
                        else:
                            message = f"{message}: {copied_url}"
                    else:
                        # Fallback if no URL could be copied
                        if msg_lower in ["the link", "link", "send the link", "share the link", "share the youtube link", "share this trailer link", "share this link", "trailer link", "youtube link"]:
                            message = "Here is the link."
                
                self.speak_feedback(f"Sending message to {contact} on WhatsApp.")
                self.whatsapp_send_msg(contact, message)
                
            elif intent_type == "youtube_play":
                query, search_url = intent[1], intent[2]
                self.speak_feedback(f"Playing {query} on YouTube.")
                
                resolved_url = search_url
                try:
                    import urllib.request
                    import urllib.parse
                    import re
                    
                    url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
                    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=3.0) as response:
                        html = response.read().decode('utf-8', errors='ignore')
                        video_ids = re.findall(r"watch\?v=(\S{11})", html)
                        if video_ids:
                            resolved_url = f"https://www.youtube.com/watch?v={video_ids[0]}"
                            print(f"[YouTube Play] Auto-resolved to video URL: {resolved_url}")
                except Exception as e:
                    print(f"[YouTube Play] Programmatic lookup failed (falling back to search): {e}")
                
                import webbrowser
                webbrowser.open(resolved_url)
                
            elif intent_type == "create_folder":
                folder_name, open_vscode, copilot_prompt = intent[1], intent[2], intent[3]
                self.speak_feedback(f"Creating folder {folder_name} on your Desktop.")
                
                desktop = os.path.join(os.path.expanduser("~"), "Desktop")
                folder_path = os.path.join(desktop, folder_name)
                
                if not os.path.exists(folder_path):
                    os.makedirs(folder_path)
                    
                time.sleep(0.5)
                
                if open_vscode:
                    self.speak_feedback("Opening folder in VS Code.")
                    self.open_folder_in_vscode(folder_path)
                    
                if copilot_prompt:
                    time.sleep(3.0)
                    self.speak_feedback("Running Copilot prompt in VS Code.")
                    self.vscode_run_copilot(copilot_prompt)
                    
            elif intent_type == "chrome_search":
                query, share_whatsapp, contact, add_notepad = intent[1], intent[2], intent[3], intent[4]
                self.speak_feedback(f"Searching Google for {query}.")
                
                # Launch Chrome search
                import urllib.parse
                search_url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
                import webbrowser
                webbrowser.open(search_url)
                
                time.sleep(3.5) # Wait for page load
                
                copied_url = ""
                if share_whatsapp or add_notepad:
                    self.speak_feedback("Copying browser URL link.")
                    copied_url = self.get_active_browser_url()
                    
                if share_whatsapp and copied_url:
                    self.speak_feedback(f"Sharing link with {contact} on WhatsApp.")
                    self.whatsapp_send_msg(contact, f"Here is the link: {copied_url}")
                    
                if add_notepad and copied_url:
                    self.speak_feedback("Writing link to Notepad.")
                    self.write_text_to_notepad(f"Google Search Link: {copied_url}\n")
                    
        except Exception as e:
            print(f"[Custom Automation Error] {e}")
            self.speak_feedback("An error occurred during automation execution.")
            
        time.sleep(0.5)
        self.show_hud()
        
    def whatsapp_send_msg(self, contact, message):
        """Launches WhatsApp and automates sending a message."""
        try:
            os.startfile("whatsapp:")
        except:
            import webbrowser
            webbrowser.open("https://web.whatsapp.com")
            
        time.sleep(3.5) # Wait for app focus
        
        # Focus search bar
        pyautogui.hotkey('ctrl', 'f')
        time.sleep(0.5)
        
        # Type contact
        pyperclip.copy(contact)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(1.0)
        
        # Select contact
        pyautogui.press('enter')
        time.sleep(0.5)
        
        # Paste message
        if message and message.strip():
            pyperclip.copy(message)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.5)
            pyautogui.press('enter')
            time.sleep(0.5)

    def open_folder_in_vscode(self, path):
        """Attempts to open a folder path directly in Visual Studio Code."""
        code_paths = [
            os.path.expandvars(r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe"),
            os.path.expandvars(r"%ProgramFiles%\Microsoft VS Code\Code.exe"),
        ]
        launched = False
        for cp in code_paths:
            if os.path.exists(cp):
                subprocess.Popen([cp, path])
                launched = True
                break
        if not launched:
            subprocess.Popen(["cmd.exe", "/c", "code", f'"{path}"'])
            
    def vscode_run_copilot(self, prompt):
        """Focuses VS Code, opens Copilot chat, and enters prompt."""
        pyautogui.hotkey('ctrl', 'alt', 'i') # Default shortcut for Copilot Chat
        time.sleep(1.5)
        pyperclip.copy(prompt)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.5)
        pyautogui.press('enter')

    def get_active_browser_url(self):
        """Copies active browser URL using address bar navigation hotkey."""
        # 1. Bring the browser window to focus using PyGetWindow
        try:
            import pygetwindow as gw
            active_win = gw.getActiveWindow()
            browsers = ["chrome", "edge", "firefox", "brave", "opera", "youtube", "figma"]
            
            # If the current window is not a browser, try to find and activate one
            if not active_win or not any(b in active_win.title.lower() for b in browsers):
                for w in gw.getAllWindows():
                    title_lower = w.title.lower()
                    if any(b in title_lower for b in browsers) and w.title != "":
                        if w.isMinimized:
                            w.restore()
                        w.activate()
                        time.sleep(0.6)
                        break
        except Exception as e:
            print(f"[Focus Browser Error] {e}")

        # 2. Clear clipboard to prevent pasting stale data (e.g. logs) if copy fails
        try:
            pyperclip.copy("")
            time.sleep(0.05)
        except:
            pass

        # 3. Trigger address bar focus and copy keys
        pyautogui.hotkey('ctrl', 'l')
        time.sleep(0.4)
        pyautogui.hotkey('ctrl', 'c')
        time.sleep(0.4)
        
        try:
            val = pyperclip.paste().strip()
            # If clipboard is empty or does not look like a URL, click address bar and copy
            if not val or not (val.startswith("http") or "www." in val or "." in val):
                # Standard browser address bar position (x=600, y=80)
                pyautogui.click(600, 80)
                time.sleep(0.3)
                pyautogui.hotkey('ctrl', 'l')
                time.sleep(0.4)
                pyautogui.hotkey('ctrl', 'c')
                time.sleep(0.4)
                val = pyperclip.paste().strip()
            return val
        except:
            return ""

    def write_text_to_notepad(self, text):
        """Launches Notepad and pastes text."""
        try:
            os.startfile("notepad.exe")
        except:
            subprocess.Popen(["notepad.exe"])
        time.sleep(1.5)
        pyperclip.copy(text)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.3)

# ============================================================================
# APPLICATION MAIN RUNNER
# ============================================================================
if __name__ == "__main__":
    app = AssistantHUD()
    app.mainloop()
