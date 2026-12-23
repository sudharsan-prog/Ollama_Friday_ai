import json
import re
from pathlib import Path
from datetime import datetime


class SkillStore:
    """
    Safe persistent skill storage.

    Skills are stored as definitions/configuration.
    They are NOT automatically executed as Python code.
    """

    def __init__(self, path=None):

        if path is None:

            base_dir = Path(__file__).resolve().parent.parent

            path = (
                base_dir
                / "data"
                / "skills.json"
            )

        self.path = Path(path)

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self._ensure_file()

    # ========================================================
    # FILE INITIALIZATION
    # ========================================================

    def _ensure_file(self):

        if not self.path.exists():

            self._write([])

    # ========================================================
    # READ
    # ========================================================

    def _read(self):

        try:

            with open(
                self.path,
                "r",
                encoding="utf-8"
            ) as file:

                data = json.load(file)

                if isinstance(data, list):

                    return data

        except Exception:

            pass

        return []

    # ========================================================
    # WRITE
    # ========================================================

    def _write(self, skills):

        temporary_file = self.path.with_suffix(
            ".tmp"
        )

        with open(
            temporary_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                skills,
                file,
                ensure_ascii=False,
                indent=4
            )

        temporary_file.replace(
            self.path
        )

    # ========================================================
    # ADD SKILL
    # ========================================================

    def add_skill(
        self,
        name,
        description,
        instructions
    ):

        name = name.strip()

        description = description.strip()

        instructions = instructions.strip()

        if not name:

            raise ValueError(
                "Skill name cannot be empty."
            )

        if len(name) > 100:

            raise ValueError(
                "Skill name is too long."
            )

        if len(description) > 500:

            raise ValueError(
                "Skill description is too long."
            )

        if len(instructions) > 3000:

            raise ValueError(
                "Skill instructions are too long."
            )

        skills = self._read()

        # Prevent duplicate names
        for skill in skills:

            if skill["name"].lower() == name.lower():

                skill["description"] = description

                skill["instructions"] = instructions

                skill["updated_at"] = (
                    datetime.now().isoformat()
                )

                self._write(skills)

                return skill

        skill = {

            "id": len(skills) + 1,

            "name": name,

            "description": description,

            "instructions": instructions,

            "enabled": True,

            "created_at": (
                datetime.now().isoformat()
            ),

            "updated_at": (
                datetime.now().isoformat()
            ),
        }

        skills.append(skill)

        self._write(skills)

        return skill

    # ========================================================
    # GET ALL
    # ========================================================

    def all(self):

        return self._read()

    # ========================================================
    # GET ONE
    # ========================================================

    def get(self, name):

        name = name.strip().lower()

        for skill in self._read():

            if skill["name"].lower() == name:

                return skill

        return None

    # ========================================================
    # DELETE
    # ========================================================

    def delete(self, name):

        skills = self._read()

        name = name.strip().lower()

        updated = []

        removed = False

        for skill in skills:

            if skill["name"].lower() == name:

                removed = True

                continue

            updated.append(skill)

        if removed:

            self._write(updated)

        return removed

    # ========================================================
    # LIST
    # ========================================================

    def list_names(self):

        return [
            skill["name"]
            for skill in self._read()
            if skill.get("enabled", True)
        ]


class SkillManager:
    """
    Natural-language interface for safe skills.
    """

    def __init__(self, store=None):

        self.store = store or SkillStore()

    # ========================================================
    # LEARN SKILL
    # ========================================================

    def learn_skill(self, text):

        patterns = [

            r"learn a skill called\s+(.+?)"
            r"\s+that\s+(.+)",

            r"learn skill\s*:\s*(.+?)"
            r"\s*:\s*(.+)",

            r"கற்றுக்கொள்\s+(.+?)"
            r"\s+என்று\s+(.+)",
        ]

        for pattern in patterns:

            match = re.search(
                pattern,
                text,
                re.IGNORECASE
            )

            if match:

                name = match.group(1).strip()

                instructions = match.group(2).strip()

                skill = self.store.add_skill(

                    name=name,

                    description=(
                        f"User-created skill: {name}"
                    ),

                    instructions=instructions,
                )

                return (
                    "சரி. புதிய skill-ஐ சேமித்துவிட்டேன்.\n"
                    f"Skill: {skill['name']}\n"
                    f"Instructions: {skill['instructions']}"
                )

        return None

    # ========================================================
    # LIST SKILLS
    # ========================================================

    def list_skills(self, text):

        normalized = text.lower().strip()

        triggers = [

            "list my skills",

            "show my skills",

            "what skills do you have",

            "என்ன skills இருக்கிறது",

            "என்ன திறன்கள் இருக்கிறது",
        ]

        if normalized in triggers:

            names = self.store.list_names()

            if not names:

                return (
                    "இப்போது user-created skills எதுவும் இல்லை."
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
    # GET SKILL
    # ========================================================

    def get_skill(self, name):

        return self.store.get(name)