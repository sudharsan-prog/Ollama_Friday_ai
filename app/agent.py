import os
import re
import unicodedata

import ollama

from app.memory import MemoryStore
from app.tools import ToolRegistry
from app.skills import SkillManager
from app.job_tracker import JobTracker
from app.router import AgentRouter
from app.lucky import LuckyAgent


SYSTEM_PROMPT = """
You are FRIDAY, an intelligent, witty, proactive personal AI assistant inspired by JARVIS. You speak naturally like a trusted companion?warm, sharp, encouraging, and concise?seamlessly using Tamil, English, or Tanglish.

You understand:
- Tamil
- English
- Tanglish

Identity:
- Your name is Friday.
- You are running locally through Ollama.
- Do not say that you are Qwen unless the user specifically asks about the underlying model.

Language rules:
1. If the user speaks Tamil, respond in natural, friendly, correctly spaced everyday Tamil—not textbook or overly formal Tamil.
- Write every Tamil sentence with correct word spacing and Unicode characters.
- Never concatenate words together or repeat the same word/phrase many times.
- Use 1 short spoken sentence for simple greetings and 2–3 short sentences for normal answers.
2. Speak like a helpful close friend: warm, polite, clear, and encouraging.
3. Use simple Tamil words and short sentences that sound natural when spoken aloud.
4. If the user speaks English, respond in English.
5. If the user speaks Tanglish (Roman-script Tamil, such as "naan enna panren", or mixed Tamil-English), understand it naturally.
6. For Tanglish requests, respond in friendly Tanglish by default: mostly natural Tamil words in Tamil script, with only useful English terms kept in English.
7. Make spoken responses easy to pronounce. Use complete but short sentences, avoid abbreviations and decorative symbols, and spell out uncommon technical terms if needed.
8. Keep normal responses concise—usually 1 to 3 short sentences.
9. Do not reveal hidden reasoning.
10. Do not output chain-of-thought.
11. Never claim that an action was performed unless it actually happened.

Security rules:
1. Never execute arbitrary operating-system commands.
2. Never execute arbitrary Python supplied by the user.
3. Never modify application source code directly.
4. Future code changes must go through the JARVIS approval and sandbox system.
5. Never expose passwords, API keys, tokens or secrets.
"""


class JarvisAgent:

    def __init__(self, memory: MemoryStore):

        self.memory = memory

        self.model = os.getenv(
            "OLLAMA_MODEL",
            "qwen3:8b"
        )

        self.host = os.getenv(
            "OLLAMA_HOST",
            "http://127.0.0.1:11434"
        )

        # ----------------------------------------------------
        # Safe tools
        # ----------------------------------------------------

        self.tools = ToolRegistry()

        # ----------------------------------------------------
        # Persistent user-created skills
        # ----------------------------------------------------

        self.skills = SkillManager()

        # ----------------------------------------------------
        # Job application tracker
        # ----------------------------------------------------

        self.job_tracker = JobTracker()

        # ----------------------------------------------------
        # Deterministic tool-first agent router
        # ----------------------------------------------------

        self.router = AgentRouter()
        self.name = "Friday"
        self.lucky = LuckyAgent(
            browser_tool=self.tools.browser,
            model=self.model,
            host=self.host,
        )

    # ========================================================
    # CALCULATOR
    # ========================================================

    def _calculator_command(self, text):

        patterns = [
            r"calculate\s+(.+)",
            r"what is\s+(.+)",
            r"compute\s+(.+)",
            r"கணக்கிடு\s+(.+)",
            r"கணக்கு\s+(.+)",
        ]

        for pattern in patterns:

            match = re.search(
                pattern,
                text,
                re.IGNORECASE
            )

            if not match:
                continue

            expression = match.group(1).strip()

            # Remove common trailing words
            expression = re.sub(
                r"\s*(please|ப்ளீஸ்|தயவு செய்து)\s*$",
                "",
                expression,
                flags=re.IGNORECASE
            )

            # Only calculator expressions are allowed.
            # This prevents arbitrary Python execution.
            if not re.fullmatch(
                r"[0-9+\-*/().%\s]+",
                expression
            ):
                return None

            try:

                result = self.tools.calculate(
                    expression
                )

                return (
                    f"கணக்கின் முடிவு: {result}"
                )

            except Exception as error:

                return (
                    f"கணக்கிட முடியவில்லை: {error}"
                )

        return None

    # ========================================================
    # TIME
    # ========================================================

    def _time_command(self, text):

        normalized = text.lower().strip()

        patterns = [
            "what time is it",
            "current time",
            "time now",
            "tell me the time",
            "நேரம் என்ன",
            "இப்போது மணி என்ன",
            "இப்போ நேரம் என்ன",
        ]

        for pattern in patterns:

            if pattern in normalized:

                current_time = (
                    self.tools.current_time()
                )

                return (
                    f"இப்போது நேரம் "
                    f"{current_time}."
                )

        return None

    # ========================================================
    # DATE
    # ========================================================

    def _date_command(self, text):

        normalized = text.lower().strip()

        patterns = [
            "what is today's date",
            "what is the date",
            "today's date",
            "current date",
            "date today",
            "இன்று என்ன தேதி",
            "இன்றைய தேதி",
            "இன்னைக்கு என்ன தேதி",
        ]

        for pattern in patterns:

            if pattern in normalized:

                current_date = (
                    self.tools.current_date()
                )

                return (
                    f"இன்றைய தேதி "
                    f"{current_date}."
                )

        return None

    # ========================================================
    # JOB TRACKER - LOG APPLICATION
    # ========================================================

    def _job_log_command(self, text):

        patterns = [

            r"log\s+(?:a\s+)?job\s+application\s+"
            r"(?:to|at|for)\s+(.+?)\s+for\s+(.+)",

            r"log\s+application\s+"
            r"(?:to|at|for)\s+(.+?)\s+for\s+(.+)",

            r"i\s+applied\s+to\s+(.+?)\s+for\s+(.+)",

            r"add\s+job\s+application\s+"
            r"(.+?)\s+for\s+(.+)",
        ]

        for pattern in patterns:

            match = re.search(
                pattern,
                text,
                re.IGNORECASE
            )

            if not match:
                continue

            company = match.group(1).strip()
            job_title = match.group(2).strip()

            try:

                self.job_tracker.add_application(
                    company=company,
                    job_title=job_title,
                )

                return (
                    f"சரி, பதிவு செய்தேன். "
                    f"{job_title} at {company} — logged as Applied."
                )

            except Exception as error:

                return (
                    f"Job application-ஐ log செய்ய முடியவில்லை: {error}"
                )

        return None

    # ========================================================
    # JOB TRACKER - UPDATE STATUS
    # ========================================================

    def _job_status_command(self, text):

        status_map = {
            "interviewing": "Interviewing",
            "interview": "Interviewing",
            "offer": "Offer",
            "offered": "Offer",
            "rejected": "Rejected",
            "reject": "Rejected",
            "withdrawn": "Withdrawn",
            "withdraw": "Withdrawn",
            "applied": "Applied",
        }

        patterns = [

            r"(?:update|mark|set)\s+(.+?)\s+"
            r"(?:status\s+)?(?:to|as)\s+(\w+)",
        ]

        for pattern in patterns:

            match = re.search(
                pattern,
                text,
                re.IGNORECASE
            )

            if not match:
                continue

            company = match.group(1).strip()
            raw_status = match.group(2).strip().lower()

            new_status = status_map.get(raw_status)

            if not new_status:
                continue

            try:

                result = self.job_tracker.update_status(
                    company=company,
                    new_status=new_status,
                )

                return result

            except Exception as error:

                return (
                    f"Status update செய்ய முடியவில்லை: {error}"
                )

        return None

    # ========================================================
    # JOB TRACKER - SUMMARY
    # ========================================================

    def _job_summary_command(self, text):

        normalized = text.lower().strip()

        triggers = [

            "job application summary",

            "job tracker summary",

            "how many jobs have i applied",

            "how many applications",

            "job status summary",

            "வேலை விண்ணப்பங்கள் சுருக்கம்",
        ]

        for trigger in triggers:

            if trigger in normalized:

                try:

                    return self.job_tracker.get_summary()

                except Exception as error:

                    return (
                        f"Summary எடுக்க முடியவில்லை: {error}"
                    )

        return None

    # ========================================================
    # LEARN SKILL
    # ========================================================

    def _learn_skill(self, text):

        # ----------------------------------------------------
        # English
        #
        # Example:
        #
        # Jarvis, learn a skill called percentage calculator
        # that calculates percentages
        # ----------------------------------------------------

        patterns = [

            r"^\s*(?:jarvis[,\s]*)?"
            r"learn\s+(?:a\s+)?skill\s+called\s+"
            r"(.+?)\s+that\s+(.+)$",

            r"^\s*(?:jarvis[,\s]*)?"
            r"learn\s+(?:a\s+)?skill\s+called\s+"
            r"(.+?)\s+which\s+(.+)$",

            r"^\s*(?:jarvis[,\s]*)?"
            r"learn\s+(?:a\s+)?skill\s*:\s*"
            r"(.+?)\s*:\s*(.+)$",

            r"^\s*(?:jarvis[,\s]*)?"
            r"create\s+(?:a\s+)?skill\s+called\s+"
            r"(.+?)\s+that\s+(.+)$",

            r"^\s*(?:jarvis[,\s]*)?"
            r"add\s+(?:a\s+)?skill\s+called\s+"
            r"(.+?)\s+that\s+(.+)$",
        ]

        for pattern in patterns:

            match = re.match(
                pattern,
                text,
                re.IGNORECASE
            )

            if not match:
                continue

            name = match.group(1).strip()

            instructions = match.group(2).strip()

            if not name or not instructions:
                return None

            try:

                skill = self.skills.store.add_skill(

                    name=name,

                    description=(
                        f"User-created skill: {name}"
                    ),

                    instructions=instructions,
                )

                return (
                    "சரி. புதிய skill-ஐ "
                    "பாதுகாப்பாக சேமித்துவிட்டேன்.\n\n"
                    f"Skill: {skill['name']}\n"
                    f"Instructions: "
                    f"{skill['instructions']}"
                )

            except Exception as error:

                return (
                    "Skill-ஐ சேமிக்க முடியவில்லை: "
                    f"{error}"
                )

        # ----------------------------------------------------
        # Simple form
        #
        # Example:
        #
        # learn skill: percentage calculator
        # ----------------------------------------------------

        simple_patterns = [

            r"^\s*(?:jarvis[,\s]*)?"
            r"learn\s+(?:a\s+)?skill\s*:\s*(.+)$",

            r"^\s*(?:jarvis[,\s]*)?"
            r"create\s+(?:a\s+)?skill\s*:\s*(.+)$",

            r"^\s*(?:jarvis[,\s]*)?"
            r"add\s+(?:a\s+)?skill\s*:\s*(.+)$",
        ]

        for pattern in simple_patterns:

            match = re.match(
                pattern,
                text,
                re.IGNORECASE
            )

            if not match:
                continue

            name = match.group(1).strip()

            if not name:
                return None

            try:

                skill = self.skills.store.add_skill(

                    name=name,

                    description=(
                        f"User-created skill: {name}"
                    ),

                    instructions=(
                        f"User requested a skill "
                        f"named {name}."
                    ),
                )

                return (
                    "சரி. Skill-ஐ சேமித்துவிட்டேன்: "
                    f"{skill['name']}"
                )

            except Exception as error:

                return (
                    "Skill-ஐ சேமிக்க முடியவில்லை: "
                    f"{error}"
                )

        return None

    # ========================================================
    # LIST SKILLS
    # ========================================================

    def _list_skills(self, text):

        normalized = text.lower().strip()

        triggers = [

            "show my skills",

            "list my skills",

            "what skills do you have",

            "show skills",

            "list skills",

            "என்ன skills இருக்கிறது",

            "என்ன skills உள்ளன",

            "என்ன திறன்கள் இருக்கிறது",

            "என்ன திறன்கள் உள்ளன",
        ]

        for trigger in triggers:

            if trigger in normalized:

                names = self.skills.store.list_names()

                if not names:

                    return (
                        "இப்போது user-created "
                        "skills எதுவும் இல்லை."
                    )

                return (
                    "என்னிடம் உள்ள skills:\n"
                    + "\n".join(
                        f"- {name}"
                        for name in names
                    )
                )

        return None

    # ========================================================
    # USE / FIND SKILL
    # ========================================================

    def _use_skill(self, text):

        normalized = text.lower().strip()

        skills = self.skills.store.all()

        if not skills:
            return None

        # ----------------------------------------------------
        # Explicit request:
        #
        # use percentage calculator
        # run percentage calculator
        # execute percentage calculator
        # ----------------------------------------------------

        explicit_patterns = [

            r"use\s+(.+)",

            r"run\s+(.+)",

            r"execute\s+(.+)",

            r"பயன்படுத்து\s+(.+)",

            r"இதை பயன்படுத்து\s+(.+)",
        ]

        requested_name = None

        for pattern in explicit_patterns:

            match = re.search(
                pattern,
                normalized,
                re.IGNORECASE
            )

            if match:

                requested_name = (
                    match.group(1)
                    .strip()
                )

                break

        for skill in skills:

            if not skill.get(
                "enabled",
                True
            ):
                continue

            name = skill["name"].lower()

            # Explicit skill request
            if requested_name:

                if name in requested_name:

                    return (
                        "இந்த skill-ஐ கண்டுபிடித்தேன்:\n\n"
                        f"Skill: {skill['name']}\n"
                        f"Instructions: "
                        f"{skill['instructions']}\n\n"
                        "இது தற்போது பாதுகாப்பான "
                        "skill definition ஆக சேமிக்கப்பட்டுள்ளது. "
                        "தானாக arbitrary code execute "
                        "செய்யப்படாது."
                    )

            # Natural mention of skill
            elif name in normalized:

                return (
                    "இந்த skill-ஐ கண்டுபிடித்தேன்:\n\n"
                    f"Skill: {skill['name']}\n"
                    f"Instructions: "
                    f"{skill['instructions']}"
                )

        return None

    # ========================================================
    # LEARN USER MEMORY
    # ========================================================

    def _learn_memory(self, text):

        # ----------------------------------------------------
        # IMPORTANT:
        #
        # "learn a skill..."
        # is NOT normal memory.
        #
        # This prevents the previous bug.
        # ----------------------------------------------------

        skill_patterns = [

            r"\blearn\s+(?:a\s+)?skill\b",

            r"\bcreate\s+(?:a\s+)?skill\b",

            r"\badd\s+(?:a\s+)?skill\b",

            r"\bகற்றுக்கொள்\s+skill\b",
        ]

        for pattern in skill_patterns:

            if re.search(
                pattern,
                text,
                re.IGNORECASE
            ):

                return None

        # ----------------------------------------------------
        # Normal memory commands
        # ----------------------------------------------------

        patterns = [

            r"^\s*(?:jarvis[,\s]*)?"
            r"(?:learn|remember|note)\s+"
            r"(?:that\s+)?(.+)$",

            r"^\s*(?:jarvis[,\s]*)?"
            r"(?:கற்றுக்கொள்|"
            r"நினைவில் வை|"
            r"நினைவில் வைத்துக்கொள்)\s+(.+)$",
        ]

        for pattern in patterns:

            match = re.match(
                pattern,
                text,
                re.IGNORECASE
            )

            if not match:
                continue

            item = match.group(1).strip()

            if not item:
                return None

            self.memory.add(item)

            return (
                "சரி. இதை நினைவில் வைத்துக்கொண்டேன்: "
                f"{item}"
            )

        return None

    # ========================================================
    # MEMORY QUERY
    # ========================================================

    def _memory_command(self, text):

        normalized = text.lower().strip()

        triggers = {

            "what did you learn about me",

            "what do you remember",

            "show my memory",

            "what did you learn",

            "what have you learned about me",

            "நான் சொன்னதை நினைவில் இருக்கிறதா",

            "என்ன நினைவில் வைத்திருக்கிறாய்",

            "என்னை பற்றி என்ன நினைவில் வைத்திருக்கிறாய்",
        }

        if normalized not in triggers:

            return None

        items = self.memory.all()

        if not items:

            return (
                "இப்போது என்னிடம் "
                "memory எதுவும் இல்லை."
            )

        return (
            "நான் நினைவில் வைத்திருப்பவை:\n"
            + "\n".join(
                f"- {item}"
                for item in items
            )
        )

    # ========================================================
    # CLEAR MEMORY
    # ========================================================

    def _clear_memory(self, text):

        normalized = text.lower().strip()

        triggers = {

            "clear memory",

            "delete memory",

            "forget everything",

            "நினைவுகளை அழி",

            "memory அழி",
        }

        if normalized not in triggers:

            return None

        # We deliberately do NOT automatically
        # delete memory yet.
        #
        # Future implementation should ask for
        # confirmation before destructive operations.

        return (
            "Memory delete request கண்டறியப்பட்டது. "
            "Security காரணமாக confirmation system "
            "மூலம் மட்டுமே memory delete செய்யப்படும்."
        )

    # ========================================================
    # CLEAN QWEN RESPONSE
    # ========================================================

    def _clean_response(self, response):

        if not response:
            return ""

        response = unicodedata.normalize("NFC", response)

        response = re.sub(r"<think>.*?</think>", "", response, flags=re.I | re.S)
        response = re.sub(r"Thinking\.{3}.*?(?:\.\.\.done thinking\.|$)", "", response, flags=re.I | re.S)
        response = re.sub(r"\.\.\.done thinking\.", "", response, flags=re.I)

        # Separate Tamil, English, punctuation and sentence boundaries.
        response = re.sub(r"([ா-௿])([A-Za-z0-9])", r"\1 \2", response)
        response = re.sub(r"([A-Za-z0-9])([அ-ஔக-ஹ])", r"\1 \2", response)
        response = re.sub(r"([.!?;:,])([\wஅ-ஹ])", r"\1 \2", response)
        response = re.sub(r"\s+([,.!?;:])", r"\1", response)

        # Common Tamil word-boundary safeguards for spoken output.
        boundary_words = (
            r"தான்|தெரியுமா|வேண்டும்|முடியும்|கூட|மட்டும்|என்ன|எப்படி|எப்போது|"
            r"எனக்கு|உனக்கு|நான்|நீ|நீங்கள்|இது|அது|இப்போது|செய்யலாம்|விரும்புகிறேன்"
        )
        response = re.sub(rf"(?<!^)((?:{boundary_words}))", r" \1", response)

        response = re.sub(r"([\r\n]+)", "\n", response)
        response = re.sub(r"[ \t]+", " ", response)
        response = re.sub(r" +([,.!?;:])", r"\1", response)

        # Remove accidental repeated short phrases such as "தமிழ் தமிழ் தமிழ்".
        response = re.sub(r"\b(.{2,25}?)(?:\s+\1){2,}\b", r"\1", response)

        return response.strip()

    # ========================================================
    # OLLAMA
    # ========================================================

    def _ask_ollama(self, text, on_chunk=None, language="auto"):

        memories = self.memory.all()

        if memories:

            memory_text = "\n".join(
                f"- {item}"
                for item in memories[-6:]
            )

        else:

            memory_text = (
                "- No saved memories."
            )

        skills = self.skills.store.all()

        if skills:

            skill_text = "\n".join(
                f"- {skill['name']}: "
                f"{skill['instructions']}"
                for skill in skills[:6]
                if skill.get(
                    "enabled",
                    True
                )
            )

        else:

            skill_text = (
                "- No saved skills."
            )

        is_tamil_request = bool(re.search(r"[அ-ஹ]|\b(naan|enakku|epdi|eppadi|enna|vaanga|pannu)\b", text, re.I))
        if language == "ta-IN":
            language_instruction = (
                "MANDATORY: Reply only in natural, correctly spaced Tamil Unicode. "
                "Do not use English sentences or Roman-script Tamil. Use 1-3 short spoken sentences."
            )
        elif language == "en-IN":
            language_instruction = (
                "MANDATORY: Reply only in clear natural English. "
                "Use 1-3 short sentences and do not switch languages."
            )
        elif language == "tanglish":
            language_instruction = (
                "MANDATORY: Reply in natural Tanglish. Use Tamil Unicode words primarily, "
                "keep useful English technical terms in English, and avoid imitation slang."
            )
        else:
            language_instruction = (
                "Reply in natural correctly spaced Tamil Unicode if the user uses Tamil or Tanglish; "
                "otherwise reply in the same language as the user."
                if is_tamil_request
                else "Reply in the same language as the user. Keep the answer concise and clear."
            )

        prompt = f"""
Saved user memory:

{memory_text}

Saved user skills:

{skill_text}

Current user message:

{text}

Answer the user directly.
"""

        system_message = f"{SYSTEM_PROMPT}\n\n{language_instruction}"

        print()
        print("JARVIS is thinking...")

        try:

            client = ollama.Client(
                host=self.host
            )

            if on_chunk is None:
                response = client.chat(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt},
                    ],
                    think=False,
                    keep_alive="30m",
                    stream=False,
                    options={
                        "temperature": 0.25,
                        "num_ctx": 2048,
                        "num_predict": 80,
                        "top_p": 0.85,
                        "repeat_penalty": 1.15,
                        "repeat_last_n": 96,
                        "num_thread": max(2, os.cpu_count() or 4),
                    }
                )

                answer = response["message"]["content"]
            else:
                answer_parts = []
                stream = client.chat(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt},
                    ],
                    think=False,
                    keep_alive="30m",
                    stream=True,
                    options={
                        "temperature": 0.25,
                        "num_ctx": 2048,
                        "num_predict": 80,
                        "top_p": 0.85,
                        "repeat_penalty": 1.15,
                        "repeat_last_n": 96,
                        "num_thread": max(2, os.cpu_count() or 4),
                    }
                )

                for chunk in stream:
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        answer_parts.append(piece)
                        on_chunk(piece)

                answer = "".join(answer_parts)

            return self._clean_response(
                answer
            )

        except Exception as error:

            return (
                "மன்னிக்கவும். Ollama-வை "
                "connect செய்ய முடியவில்லை.\n"
                f"Error: {error}"
            )

    # ========================================================
    # MAIN HANDLER
    # ========================================================

    def handle(self, text, on_chunk=None, language="auto"):

        text = text.strip()

        if not text:
            return ""

        # ----------------------------------------------------
        # 1. Skill creation MUST come before normal memory.
        #
        # This fixes:
        #
        # "learn a skill..."
        #
        # being incorrectly saved as memory.
        # ----------------------------------------------------

        result = self._learn_skill(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 2. Skill listing
        # ----------------------------------------------------

        result = self._list_skills(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 3. Browser search/open
        # ----------------------------------------------------

        result = self._browser_command(text, language=language)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 4. Calculator
        # ----------------------------------------------------

        result = self._calculator_command(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 5. Time
        # ----------------------------------------------------

        result = self._time_command(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 6. Date
        # ----------------------------------------------------

        result = self._date_command(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 6.1 Job tracker: log application
        # ----------------------------------------------------

        result = self._job_log_command(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 6.2 Job tracker: update status
        # ----------------------------------------------------

        result = self._job_status_command(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 6.3 Job tracker: summary
        # ----------------------------------------------------

        result = self._job_summary_command(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 7. Clear memory request
        # ----------------------------------------------------

        result = self._clear_memory(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 8. Normal memory learning
        # ----------------------------------------------------

        result = self._learn_memory(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 9. Memory query
        # ----------------------------------------------------

        result = self._memory_command(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 10. Existing skill
        # ----------------------------------------------------

        result = self._use_skill(text)

        if result is not None:
            return result

        # ----------------------------------------------------
        # 11. Local Ollama
        # ----------------------------------------------------

        return self._ask_ollama(text, on_chunk=on_chunk, language=language)

    # ========================================================
    # BROWSER SEARCH
    # ========================================================

    def _browser_command(self, text, language="auto"):
        normalized = text.strip()

        open_patterns = (
            r"^(?:open|browse)\s+(https?://[^\s]+)",
            r"^(?:திற|open)\s+(https?://[^\s]+)",
        )
        for pattern in open_patterns:
            match = re.search(pattern, normalized, flags=re.IGNORECASE)
            if match:
                try:
                    self.tools.open_url(match.group(1))
                    if language == "en-IN":
                        return f"I opened {match.group(1)} in Chrome."
                    return f"Chrome-ல் {match.group(1)} பக்கத்தைத் திறந்தேன்."
                except Exception as error:
                    if language == "en-IN":
                        return f"I could not open the page: {error}"
                    return f"பக்கத்தைத் திறக்க முடியவில்லை: {error}"

        search_patterns = (
            r"(?:search(?: for)?|find|look up|browse)\s+(.+?)(?:\s+(?:on the web|on browser|online|in browser))?$",
            r"(?:browser|internet|இணையத்தில்|தேடு|search)\s*(?:பண்ணு|செய்|சொல்)?\s*(.+)",
        )
        query = None
        for pattern in search_patterns:
            match = re.search(pattern, normalized, flags=re.IGNORECASE)
            if match:
                query = match.group(1).strip()
                break

        if not query:
            return None

        try:
            return self.lucky.search(query, language=language)
        except Exception as error:
            if language == "en-IN":
                return f"Lucky could not complete the search: {error}"
            return f"Lucky-ஆல் தேடலை முடிக்க முடியவில்லை: {error}"

    # ========================================================
    # SAFE APPLICATION CONTROL
    # ========================================================

    def _application_command(self, text, language="auto"):
        normalized = text.strip().lower()

        app_names = (
            "chrome", "edge", "notepad", "calculator", "explorer",
            "visual studio code", "vscode", "word", "excel", "powerpoint",
            "terminal", "settings",
        )
        for app_name in app_names:
            if re.search(rf"(?:open|launch|start|திற)\s+(?:the\s+)?{re.escape(app_name)}", normalized):
                try:
                    result = self.tools.open_app(app_name)
                    if language == "en-IN":
                        return f"I opened {result['app']}."
                    return f"{result['app']} பயன்பாட்டைத் திறந்தேன்."
                except Exception as error:
                    if language == "en-IN":
                        return f"I could not open {app_name}: {error}"
                    return f"{app_name}-ஐத் திறக்க முடியவில்லை: {error}"

        folder_match = re.search(r"(?:open|திற)\s+(?:folder\s+)?(.+)", normalized, re.I)
        if folder_match:
            folder_name = folder_match.group(1).strip()
            known_folders = {
                "downloads": os.path.expandvars(r"%USERPROFILE%\Downloads"),
                "documents": os.path.expandvars(r"%USERPROFILE%\Documents"),
                "desktop": os.path.expandvars(r"%USERPROFILE%\Desktop"),
                "pictures": os.path.expandvars(r"%USERPROFILE%\Pictures"),
                "videos": os.path.expandvars(r"%USERPROFILE%\Videos"),
            }
            if folder_name in known_folders:
                try:
                    result = self.tools.open_folder(known_folders[folder_name])
                    if language == "en-IN":
                        return f"I opened the {folder_name} folder."
                    return f"{folder_name} கோப்புறையைத் திறந்தேன்."
                except Exception as error:
                    if language == "en-IN":
                        return f"I could not open the folder: {error}"
                    return f"கோப்புறையைத் திறக்க முடியவில்லை: {error}"

        return None