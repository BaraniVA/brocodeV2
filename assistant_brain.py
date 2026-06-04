import collections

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
            "Keep your thought step extremely short (under 10 words) to respond fast.\n\n"
            "Allowed commands:\n"
            "- OPEN <app> (e.g., chrome, notepad, vscode, spotify, whatsapp, figma, slack, claude, explorer)\n"
            "- OPEN <url> (web search URL starting with https://www.google.com/search?q=... or a direct website)\n"
            "- TYPE <text> (simulates key typing)\n"
            "- PRESS <key> (enter, tab, space, backspace, escape)\n"
            "- HOTKEY <k1>+<k2> (ctrl+c, ctrl+v, ctrl+x, ctrl+a, ctrl+z, ctrl+s, ctrl+f, ctrl+t, ctrl+w, ctrl+n, alt+tab, win+d)\n"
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
            {"role": "user", "content": "delete all my system files"},
            {"role": "assistant", "content": "THOUGHT: Safety block: deletion requested.\nCOMMAND: REJECT I cannot delete files or modify system files."}
        ]
        messages.extend(few_shots)
        
        # Append sliding conversation context
        messages.extend(list(self.history))
        
        # Append current input
        messages.append({"role": "user", "content": user_input})
        return messages

    def parse_response(self, response_text):
        """
        Parses THOUGHT and COMMAND lines from the LLM response.
        Ensures robustness if the model doesn't use the exact requested format.
        """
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
        valid_verbs = ["OPEN", "TYPE", "PRESS", "HOTKEY", "REJECT", "TALK", "WAIT"]
        if not any(cmd_upper.startswith(verb) for verb in valid_verbs):
            # If the model outputted conversational text or an invalid command verb, convert to TALK
            command = f"TALK {command}"
            
        return thought, command
