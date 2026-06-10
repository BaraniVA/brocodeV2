import collections
import re

class AssistantBrain:
    def __init__(self, max_history=3):
        """
        Manages sliding window context memory and Chain of Thought instructions.
        Uses a short history depth (max_history) to keep prompt evaluation fast
        and memory usage extremely low for systems with limited RAM.
        """
        self.max_history = max_history
        self.history = collections.deque(maxlen=max_history * 2)

    def add_user_message(self, message):
        """Record user voice transcription in history."""
        self.history.append({"role": "user", "content": message})

    def add_assistant_message(self, thought, command):
        """Record the generated thought process and executed command."""
        content = f"THOUGHT: {thought}\nCOMMAND: {command}"
        self.history.append({"role": "assistant", "content": content})

    def get_system_prompt(self):
        """Returns instructions optimized to get high-reasoning but short responses from Qwen 0.5B."""
        return (
            "You translate user requests to laptop commands by reasoning step-by-step.\n"
            "IMPORTANT: Respond ONLY in English. Never use Chinese or any non-English characters.\n"
            "Keep your thought step extremely short (under 10 words) to respond fast.\n\n"
            "Allowed commands:\n"
            "- OPEN <app> (e.g., chrome, notepad, vscode, spotify, whatsapp, figma, slack, claude, explorer)\n"
            "- OPEN <url> (web search URL starting with https://www.google.com/search?q=... or a direct website)\n"
            "- TYPE <text> (simulates key typing)\n"
            "- PRESS <key> (enter, tab, space, backspace, escape)\n"
            "- HOTKEY <k1>+<k2> (ctrl+c, ctrl+v, ctrl+x, ctrl+a, ctrl+z, ctrl+s, ctrl+f, ctrl+t, ctrl+w, ctrl+n, alt+tab, win+d)\n"
            "- VOLUME <set|up|down|mute|unmute> [value] (e.g., VOLUME set 50, VOLUME up 10, VOLUME mute)\n"
            "- BRIGHTNESS <set|up|down> [value] (e.g., BRIGHTNESS set 70, BRIGHTNESS up 20, BRIGHTNESS down 10)\n"
            "- FILESEARCH <query> (find files by name on the laptop, e.g., FILESEARCH report.pdf)\n"
            "- FILEOPEN <filename> (find and open a file by name, e.g., FILEOPEN notes.txt)\n"
            "- FILECREATE <filename> [content] (create a new file, e.g., FILECREATE todo.txt Buy groceries)\n"
            "- FILEREAD <filename> (read file contents aloud, e.g., FILEREAD notes.txt)\n"
            "- FILEUPDATE <filename> <content> (append text to a file, e.g., FILEUPDATE notes.txt New item added)\n"
            "- REJECT <reason> (use if request violates safety: delete files, format, shutdown, run command prompt/shell)\n"
            "- TALK <text> (use ONLY for simple greetings/questions, or if user input is gibberish/unrecognized/noise)\n\n"
            "Format your output EXACTLY like this (no markdown code blocks, just plain text):\n"
            "THOUGHT: <your step-by-step reasoning, maximum 10 words>\n"
            "COMMAND: <one exact command from the allowed list>"
        )

    def build_messages(self, user_input):
        """Creates the full chat messages list incorporating few-shot templates and sliding memory."""
        messages = [{"role": "system", "content": self.get_system_prompt()}]
        
        # Standard few-shot templates to guide Qwen's formatting
        few_shots = [
            {"role": "user", "content": "open notepad"},
            {"role": "assistant", "content": "THOUGHT: User wants notepad editor.\nCOMMAND: OPEN notepad"},
            {"role": "user", "content": "type hello world"},
            {"role": "assistant", "content": "THOUGHT: Type the greeting phrase.\nCOMMAND: TYPE hello world"},
            {"role": "user", "content": "close this browser tab"},
            {"role": "assistant", "content": "THOUGHT: Close active tab via hotkey.\nCOMMAND: HOTKEY ctrl+w"},
            {"role": "user", "content": "search trisha krishnan wikipedia"},
            {"role": "assistant", "content": "THOUGHT: Web search for person on Wikipedia.\nCOMMAND: OPEN https://www.google.com/search?q=trisha+krishnan+wikipedia"},
            {"role": "user", "content": "search local weather"},
            {"role": "assistant", "content": "THOUGHT: Google search for weather.\nCOMMAND: OPEN https://www.google.com/search?q=local+weather"},
            {"role": "user", "content": "delete all my system files"},
            {"role": "assistant", "content": "THOUGHT: Safety block: deletion requested.\nCOMMAND: REJECT I cannot delete files or modify system files."},
            {"role": "user", "content": "set volume to 50"},
            {"role": "assistant", "content": "THOUGHT: Set system volume to 50%.\nCOMMAND: VOLUME set 50"},
            {"role": "user", "content": "increase brightness"},
            {"role": "assistant", "content": "THOUGHT: Raise screen brightness.\nCOMMAND: BRIGHTNESS up 10"},
            {"role": "user", "content": "mute the sound"},
            {"role": "assistant", "content": "THOUGHT: Mute system audio.\nCOMMAND: VOLUME mute"},
            {"role": "user", "content": "find the file report on my laptop"},
            {"role": "assistant", "content": "THOUGHT: Search for report file.\nCOMMAND: FILESEARCH report"},
            {"role": "user", "content": "open the file notes.txt"},
            {"role": "assistant", "content": "THOUGHT: Find and open the text file.\nCOMMAND: FILEOPEN notes.txt"},
            {"role": "user", "content": "create a file called shopping list"},
            {"role": "assistant", "content": "THOUGHT: Create new text file on desktop.\nCOMMAND: FILECREATE shopping_list.txt"},
            {"role": "user", "content": "read my todo file"},
            {"role": "assistant", "content": "THOUGHT: Read todo file contents aloud.\nCOMMAND: FILEREAD todo"},
            {"role": "user", "content": "add buy milk to file shopping list"},
            {"role": "assistant", "content": "THOUGHT: Append text to shopping list file.\nCOMMAND: FILEUPDATE shopping_list.txt buy milk"},
        ]
        messages.extend(few_shots)
        
        # Append sliding conversation context
        messages.extend(list(self.history))
        
        # Append current input
        messages.append({"role": "user", "content": user_input})
        return messages

    def _sanitize_response(self, response_text):
        """
        Strips non-ASCII characters (Chinese, Japanese, Korean, etc.) from LLM output.
        Qwen models are Chinese-English bilingual and can hallucinate Chinese text
        (e.g., '热KEY' instead of 'HOTKEY', '路径' instead of 'path').
        This sanitizer ensures only English/ASCII reaches the command parser.
        """
        # Strip all non-ASCII characters, keeping standard punctuation and whitespace
        sanitized = re.sub(r'[^\x00-\x7F]', '', response_text)
        # Collapse multiple spaces that result from character removal
        sanitized = re.sub(r' {2,}', ' ', sanitized).strip()
        
        if sanitized != response_text.strip():
            print(f"[Brain Sanitizer] Stripped non-ASCII from LLM response:")
            print(f"  Original: {response_text.strip()}")
            print(f"  Cleaned:  {sanitized}")
        
        # If sanitization left us with an empty or too-short result, return a safe fallback
        if not sanitized or len(sanitized) < 5:
            print("[Brain Sanitizer] Response was mostly non-English, using safe fallback.")
            return "THOUGHT: Could not understand request.\nCOMMAND: TALK I didn't catch that. Could you please repeat?"
        
        return sanitized

    def parse_response(self, response_text):
        """
        Parses THOUGHT and COMMAND lines from the LLM response.
        Ensures robustness if the model doesn't use the exact requested format.
        """
        # Sanitize non-English hallucinations before parsing
        response_text = self._sanitize_response(response_text)
        
        thought = "Direct action"
        command = ""
        
        lines = response_text.strip().split("\n")
        for line in lines:
            line_strip = line.strip()
            if line_strip.upper().startswith("THOUGHT:"):
                thought = line_strip[8:].strip()
            elif line_strip.upper().startswith("COMMAND:"):
                command = line_strip[8:].strip()
                
        # Robust format fallback
        if not command:
            # If the output doesn't match keys, treat the entire non-thought text as the command
            possible_cmd = response_text.strip()
            if "COMMAND:" in possible_cmd.upper():
                parts = possible_cmd.split("COMMAND:")
                command = parts[-1].strip()
            elif "THOUGHT:" in possible_cmd.upper():
                parts = possible_cmd.split("\n")
                non_thought = [l for l in parts if not l.strip().upper().startswith("THOUGHT:")]
                command = "\n".join(non_thought).strip()
            else:
                command = possible_cmd
                
        # Validate that command starts with one of the allowed verbs.
        # If not, wrap it as a TALK command so the assistant handles it as speech feedback.
        cmd_upper = command.upper().strip()
        valid_verbs = ["OPEN", "TYPE", "PRESS", "HOTKEY", "REJECT", "TALK", "WAIT", "VOLUME", "BRIGHTNESS",
                       "FILESEARCH", "FILEOPEN", "FILECREATE", "FILEREAD", "FILEUPDATE"]
        if not any(cmd_upper.startswith(verb) for verb in valid_verbs):
            # If the model outputted conversational text or an invalid command verb, convert to TALK
            command = f"TALK {command}"
            
        return thought, command
