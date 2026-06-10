import os
import re
import json
import difflib

DEFAULT_ALIASES = {
    "apps": {
        "whatsapp": [
            "what's up", "what's app", "watch sad", "watson", "watsup", 
            "whatsup", "watch up", "wats up", "wants app", "wat", "water",
            "when walks", "web walks", "walks"
        ],
        "notepad": [
            "not bad", "lord bad", "or bad", "note bad", "no bad", "nott bad"
        ],
        "vscode": [
            "vs code", "visual studio code", "code"
        ],
        "explorer": [
            "file explorer"
        ],
        "youtube": [
            "third you tube", "third youtube", "sir you tube", "sir youtube", 
            "search you tube", "search youtube", "you tube"
        ]
    },
    "verbs": {
        "open": [
            "orban", "bullpen", "bull pen", "operating", "been", "open up"
        ]
    },
    "phrases": {
        "pizza hut": [
            "pizza had", "pizza hat", "pizza head", "pizza hot"
        ],
        "send the link": [
            "sin the link"
        ]
    }
}

class VoiceProcessor:
    def __init__(self, aliases_path="voice_aliases.json"):
        self.aliases_path = aliases_path
        self.aliases = self.load_aliases()
        
    def load_aliases(self):
        """Loads voice aliases from JSON. Fallback to default if not found."""
        if os.path.exists(self.aliases_path):
            try:
                with open(self.aliases_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[VoiceProcessor] Error loading {self.aliases_path}: {e}")
        
        # Write default file if not existing or invalid
        try:
            with open(self.aliases_path, 'w', encoding='utf-8') as f:
                json.dump(DEFAULT_ALIASES, f, indent=4)
        except Exception as e:
            print(f"[VoiceProcessor] Error writing default aliases: {e}")
            
        return DEFAULT_ALIASES

    def normalize_text(self, text):
        """Applies normalization aliases and cleans formatting."""
        text_lower = text.lower().strip()
        
        # 1. Replace custom mapped app aliases
        for app_name, aliases in self.aliases.get("apps", {}).items():
            for alias in sorted(aliases, key=len, reverse=True):
                text_lower = text_lower.replace(alias, app_name)
                
        # 2. Replace custom mapped phrase aliases
        for canonical, aliases in self.aliases.get("phrases", {}).items():
            for alias in sorted(aliases, key=len, reverse=True):
                text_lower = text_lower.replace(alias, canonical)
                
        # 3. Replace open/verb prefixes at start
        for verb, aliases in self.aliases.get("verbs", {}).items():
            for alias in sorted(aliases, key=len, reverse=True):
                if text_lower.startswith(alias):
                    text_lower = text_lower.replace(alias, verb, 1)
                    
        # General cleaning
        text_lower = text_lower.replace("pics fight", "text file")
        text_lower = text_lower.replace("pic fight", "text file")
        
        # Message trailing word corrections
        if text_lower.endswith(" high") or text_lower.endswith(" hype"):
            text_lower = re.sub(r'\s+(?:high|hype)$', ' hi', text_lower)
            
        # Clean up weird trailing double quotes or garbage
        text_lower = text_lower.replace('"body"', '').replace('body', '').replace('"', '').strip()
        
        return text_lower

    def fuzzy_correct_keywords(self, text):
        """Lightweight standard-library spelling corrector for command keywords."""
        words = text.split()
        if not words:
            return text
            
        # Core vocabulary of automation triggers
        vocabulary = [
            "open", "launch", "start", "run", "message", "send", "type", "msg",
            "play", "search", "google", "whatsapp", "youtube", "notepad", "vscode",
            "spotify", "chrome", "explorer", "folder", "figma", "claude", "slack",
            "discord", "zoom"
        ]
        
        corrected_words = []
        for word in words:
            # Only run fuzzy match on words with length > 3 that aren't exact matches
            if len(word) > 3 and word not in vocabulary:
                close = difflib.get_close_matches(word, vocabulary, n=1, cutoff=0.75)
                if close:
                    corrected_words.append(close[0])
                    continue
            corrected_words.append(word)
            
        return " ".join(corrected_words)

    def clean_transcription_with_llm(self, raw_text, query_func, model_name):
        """Uses the local Qwen LLM to correct phonetic voice transcription errors."""
        raw_text_lower = raw_text.lower().strip()
        
        prompt = (
            "Instructions: Correct any phonetic voice transcription errors in the input to make a clean, readable laptop assistant command. "
            "Output ONLY the corrected command. Do not add quotes, labels, or extra text.\n\n"
            "Examples:\n"
            "- 'third you tube' -> 'open youtube'\n"
            "- 'open what's up and message pizza had high' -> 'open whatsapp and message pizza hut hi'\n"
            "- 'sin the link' -> 'send the link'\n\n"
            f"Input transcription: '{raw_text}'"
        )
        
        messages = [
            {"role": "system", "content": "You are a precise voice command corrector. Reply with the corrected plain text command only. Do not output any labels or examples."},
            {"role": "user", "content": prompt}
        ]
        
        try:
            cleaned = query_func(messages, model_name)
            if cleaned and not cleaned.startswith("ERROR"):
                cleaned = cleaned.replace('"', '').replace("'", "").strip()
                cleaned_lower = cleaned.lower()
                
                # Strip common prefixes that tiny LLMs tend to generate
                prefixes_to_strip = [
                    "corrected command:", "corrected:", "the corrected command is", 
                    "corrected command is", "cleaned command:", "output:"
                ]
                for prefix in prefixes_to_strip:
                    if cleaned_lower.startswith(prefix):
                        cleaned = cleaned[len(prefix):].strip()
                        cleaned_lower = cleaned.lower()
                        break
                
                # Validation filter against hallucinations and prompt leaks
                if (
                    "input" in cleaned_lower or
                    "corrected" in cleaned_lower or
                    "examples" in cleaned_lower or
                    "transcription" in cleaned_lower or
                    "pizza had high" in cleaned_lower or
                    cleaned_lower == raw_text_lower
                ):
                    print(f"[LLM Denoiser Rejected] Raw: '{raw_text}' | Leaked/Hallucinated: '{cleaned}'")
                    return raw_text
                    
                print(f"[LLM Denoiser] '{raw_text}' -> '{cleaned}'")
                return cleaned
        except Exception as e:
            print(f"[LLM Denoiser Error] {e}")
            
        return raw_text
