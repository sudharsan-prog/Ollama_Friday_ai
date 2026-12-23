import os
import asyncio
import threading
from pathlib import Path
from tkinter import ttk

import customtkinter as ctk
from dotenv import load_dotenv

from app.agent import JarvisAgent
from app.memory import MemoryStore
from app.stt import SpeechRecognizer
from app.tts import speak


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class JarvisDashboard(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("JARVIS — Tamil AI Assistant")
        self.geometry("1180x760")
        self.minsize(900, 620)
        self.configure(fg_color="#0f172a")

        # ----------------------------------------------------
        # Backend (same classes used by main.py)
        # ----------------------------------------------------

        memory_path = BASE_DIR / "data" / "memory.json"

        self.memory = MemoryStore(memory_path)
        self.agent = JarvisAgent(self.memory)
        self.job_tracker = self.agent.job_tracker

        self._build_ui()
        self.refresh_all()

    # ==========================================================
    # UI BUILD
    # ==========================================================

    def _build_ui(self):

        header = ctk.CTkFrame(
            self,
            fg_color="#111c31",
            corner_radius=18,
            border_width=1,
            border_color="#26334a",
        )
        header.pack(padx=20, pady=(14, 8), fill="x")

        ctk.CTkLabel(
            header,
            text="JARVIS",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="#60a5fa",
        ).pack(side="left", padx=18, pady=12)

        ctk.CTkLabel(
            header,
            text="Tamil • English • Tanglish",
            font=ctk.CTkFont(size=13),
            text_color="#a9b4c7",
        ).pack(side="right", padx=18, pady=12)

        self.tabview = ctk.CTkTabview(
            self,
            width=1100,
            height=650,
            fg_color="#111827",
            border_width=1,
            border_color="#26334a",
            corner_radius=18,
            segmented_button_fg_color="#1f2937",
            segmented_button_selected_color="#2563eb",
            segmented_button_selected_hover_color="#1d4ed8",
            segmented_button_unselected_color="#1f2937",
            segmented_button_unselected_hover_color="#334155",
        )
        self.tabview.pack(padx=20, pady=(8, 20), fill="both", expand=True)

        self.tab_jobs = self.tabview.add("Job Tracker")
        self.tab_memory = self.tabview.add("Memory")
        self.tab_skills = self.tabview.add("Skills")
        self.tab_chat = self.tabview.add("Chat")
        self.tab_voice = self.tabview.add("Voice Chat")

        self._build_jobs_tab()
        self._build_memory_tab()
        self._build_skills_tab()
        self._build_chat_tab()
        self._build_voice_tab()

    # ---------------- JOB TRACKER TAB ----------------

    def _build_jobs_tab(self):

        top_frame = ctk.CTkFrame(self.tab_jobs, fg_color="transparent")
        top_frame.pack(fill="x", padx=10, pady=(10, 5))

        self.summary_label = ctk.CTkLabel(
            top_frame,
            text="Loading summary...",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.summary_label.pack(side="left")

        refresh_btn = ctk.CTkButton(
            top_frame,
            text="Refresh",
            width=100,
            command=self.refresh_all,
        )
        refresh_btn.pack(side="right")

        # Dark-themed table (ttk doesn't auto-match customtkinter's theme)
        style = ttk.Style()
        style.theme_use("default")

        style.configure(
            "Treeview",
            background="#2b2b2b",
            foreground="white",
            fieldbackground="#2b2b2b",
            rowheight=26,
            borderwidth=0,
        )

        style.configure(
            "Treeview.Heading",
            background="#1f1f1f",
            foreground="white",
            relief="flat",
        )

        style.map("Treeview", background=[("selected", "#144870")])

        columns = (
            "date", "company", "title",
            "status", "source", "followup", "notes",
        )

        self.job_tree = ttk.Treeview(
            self.tab_jobs,
            columns=columns,
            show="headings",
            height=18,
        )

        headings = {
            "date": "Date Applied",
            "company": "Company",
            "title": "Job Title",
            "status": "Status",
            "source": "Source",
            "followup": "Follow-up",
            "notes": "Notes",
        }

        widths = {
            "date": 90, "company": 140, "title": 170,
            "status": 90, "source": 90, "followup": 90, "notes": 240,
        }

        for col in columns:
            self.job_tree.heading(col, text=headings[col])
            self.job_tree.column(col, width=widths[col], anchor="w")

        self.job_tree.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    # ---------------- MEMORY TAB ----------------

    def _build_memory_tab(self):

        self.memory_box = ctk.CTkTextbox(
            self.tab_memory,
            wrap="word",
            fg_color="#0b1220",
            border_width=1,
            border_color="#26334a",
            corner_radius=14,
        )
        self.memory_box.pack(fill="both", expand=True, padx=10, pady=10)
        self.memory_box.configure(state="disabled")

    # ---------------- SKILLS TAB ----------------

    def _build_skills_tab(self):

        self.skills_box = ctk.CTkTextbox(
            self.tab_skills,
            wrap="word",
            fg_color="#0b1220",
            border_width=1,
            border_color="#26334a",
            corner_radius=14,
        )
        self.skills_box.pack(fill="both", expand=True, padx=10, pady=10)
        self.skills_box.configure(state="disabled")

    # ---------------- CHAT TAB ----------------

    def _build_chat_tab(self):

        self.chat_box = ctk.CTkTextbox(
            self.tab_chat,
            wrap="word",
            fg_color="#0b1220",
            border_width=1,
            border_color="#26334a",
            corner_radius=14,
            font=ctk.CTkFont(size=14),
        )
        self.chat_box.pack(fill="both", expand=True, padx=10, pady=(10, 5))
        self.chat_box.configure(state="disabled")

        input_frame = ctk.CTkFrame(self.tab_chat, fg_color="transparent")
        input_frame.pack(fill="x", padx=10, pady=(0, 10))

        self.chat_entry = ctk.CTkEntry(
            input_frame,
            placeholder_text="Type a message to JARVIS...",
            height=42,
            fg_color="#0b1220",
            border_width=1,
            border_color="#26334a",
            corner_radius=12,
        )
        self.chat_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.chat_entry.bind("<Return>", lambda event: self.send_chat())

        send_btn = ctk.CTkButton(
            input_frame,
            text="Send",
            width=90,
            height=42,
            corner_radius=12,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=self.send_chat,
        )
        send_btn.pack(side="right")

        mic_btn = ctk.CTkButton(
            input_frame,
            text="🎤 Speak",
            width=100,
            height=42,
            corner_radius=12,
            fg_color="#0f766e",
            hover_color="#115e59",
            command=self.listen_and_chat,
        )
        mic_btn.pack(side="right", padx=(5, 0))

        self.chat_status_label = ctk.CTkLabel(
            self.tab_chat,
            text="",
            font=ctk.CTkFont(size=12),
        )
        self.chat_status_label.pack(padx=10, pady=(0, 2))

        self.chat_loading = ctk.CTkProgressBar(
            self.tab_chat,
            mode="indeterminate",
            width=220,
            height=10,
        )
        self.chat_loading.stop()

        self.recognizer = None
        self.voice_busy = False

    def listen_and_chat(self):

        if self.voice_busy:
            return

        self.voice_busy = True
        self._append_chat("🎤 Listening for Tamil or English...\n")

        threading.Thread(
            target=self._voice_worker,
            daemon=True,
        ).start()

    def _voice_worker(self):

        try:
            if self.recognizer is None:
                self.recognizer = SpeechRecognizer(
                    model_name=os.getenv("WHISPER_MODEL", "small"),
                    sample_rate=int(os.getenv("SAMPLE_RATE", "16000")),
                    record_seconds=int(os.getenv("RECORD_SECONDS", "8")),
                )

            text = self.recognizer.listen_and_transcribe()

            if text:
                self.after(0, lambda: self._process_chat(text, voice=True))
            else:
                self.after(0, lambda: self._append_chat("No speech detected.\n\n"))

        except Exception as error:
            self.after(0, lambda: self._append_chat(f"Voice error: {error}\n\n"))

        finally:
            self.voice_busy = False

    def _process_chat(self, text, voice=False):

        prefix = "You (voice)" if voice else "You"
        self._append_chat(f"{prefix}: {text}\n")
        self._set_chat_loading(True, "Thinking for a response...")

        threading.Thread(
            target=self._chat_worker,
            args=(text,),
            daemon=True,
        ).start()

    def _chat_worker(self, text):

        try:
            response = self.agent.handle(text)
            self.after(0, lambda: self._append_chat(f"JARVIS: {response}\n\n"))
            self.after(0, lambda: self._set_chat_loading(False, "Response ready"))
            self.after(0, self.refresh_all)
            asyncio.run(speak(response))
        except Exception as error:
            self.after(0, lambda: self._append_chat(f"Chat error: {error}\n\n"))
            self.after(0, lambda: self._set_chat_loading(False, "Response failed"))

    def send_chat(self):

        text = self.chat_entry.get().strip()

        if not text:
            return

        self.chat_entry.delete(0, "end")
        self._process_chat(text, voice=False)

    def _append_chat(self, text):

        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", text)
        self.chat_box.configure(state="disabled")
        self.chat_box.see("end")

    def _set_chat_loading(self, active, status_text=""):

        self.chat_status_label.configure(text=status_text)

        if active:
            self.chat_loading.pack(pady=(0, 8))
            self.chat_loading.start()
        else:
            self.chat_loading.stop()
            self.chat_loading.pack_forget()

    # ---------------- VOICE CHAT TAB ----------------

    def _build_voice_tab(self):

        voice_frame = ctk.CTkFrame(
            self.tab_voice,
            fg_color="#111c31",
            corner_radius=22,
            border_width=1,
            border_color="#26334a",
        )
        voice_frame.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.58, relheight=0.55)

        self.voice_status_label = ctk.CTkLabel(
            voice_frame,
            text="Press the button, then speak in Tamil or English",
            font=ctk.CTkFont(size=16),
        )
        self.voice_status_label.pack(pady=(0, 20))

        self.voice_loading = ctk.CTkProgressBar(
            voice_frame,
            mode="indeterminate",
            width=220,
            height=12,
        )
        self.voice_loading.pack(pady=(0, 20))
        self.voice_loading.stop()
        self.voice_loading.pack_forget()

        self.voice_speak_button = ctk.CTkButton(
            voice_frame,
            text="🎤 Speak",
            width=180,
            height=54,
            corner_radius=16,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            font=ctk.CTkFont(size=16, weight="bold"),
            command=self.listen_from_voice_tab,
        )
        self.voice_speak_button.pack()

    def listen_from_voice_tab(self):

        self.tabview.set("Voice Chat")
        self._set_voice_loading(True, "Listening... Speak now")

        threading.Thread(
            target=self._voice_tab_worker,
            daemon=True,
        ).start()

    def _set_voice_loading(self, active, status_text):

        self.voice_status_label.configure(text=status_text)

        if active:
            self.voice_speak_button.configure(state="disabled")
            self.voice_loading.pack(pady=(0, 20))
            self.voice_loading.start()
        else:
            self.voice_loading.stop()
            self.voice_loading.pack_forget()
            self.voice_speak_button.configure(state="normal")

    def _voice_tab_worker(self):

        try:
            if self.recognizer is None:
                self.recognizer = SpeechRecognizer(
                    model_name=os.getenv("WHISPER_MODEL", "small"),
                    sample_rate=int(os.getenv("SAMPLE_RATE", "16000")),
                    record_seconds=int(os.getenv("RECORD_SECONDS", "8")),
                )

            text = self.recognizer.listen_and_transcribe()

            if text:
                self.after(0, lambda: self._set_voice_loading(
                    True,
                    f"You: {text}\nThinking for a response...",
                ))

                response = self.agent.handle(text)

                self.after(0, lambda: self._set_voice_loading(
                    False,
                    f"JARVIS: {response}",
                ))

                asyncio.run(speak(response))
            else:
                self.after(0, lambda: self._set_voice_loading(
                    False,
                    "No speech detected. Please try again.",
                ))

        except Exception as error:
            self.after(0, lambda: self._set_voice_loading(
                False,
                f"Voice error: {error}",
            ))
        finally:
            self.voice_loading.stop()
            self.voice_speak_button.configure(state="normal")

    # ==========================================================
    # REFRESH ALL TABS
    # ==========================================================

    def refresh_all(self):
        self._refresh_jobs()
        self._refresh_memory()
        self._refresh_skills()

    def _refresh_jobs(self):

        for row in self.job_tree.get_children():
            self.job_tree.delete(row)

        try:
            rows = self.job_tracker.list_recent(limit=1000)
        except Exception:
            rows = []

        for row in rows:
            self.job_tree.insert(
                "",
                "end",
                values=(
                    row.get("Date Applied", ""),
                    row.get("Company", ""),
                    row.get("Job Title", ""),
                    row.get("Status", ""),
                    row.get("Source", ""),
                    row.get("Follow-up Date", ""),
                    row.get("Notes", ""),
                ),
            )

        try:
            summary = self.job_tracker.get_summary()
        except Exception:
            summary = "Could not load summary."

        self.summary_label.configure(text=summary)

    def _refresh_memory(self):

        items = self.memory.all()

        self.memory_box.configure(state="normal")
        self.memory_box.delete("1.0", "end")

        if items:
            for item in items:
                self.memory_box.insert("end", f"• {item}\n")
        else:
            self.memory_box.insert("end", "No memories saved yet.")

        self.memory_box.configure(state="disabled")

    def _refresh_skills(self):

        skills = self.agent.skills.store.all()

        self.skills_box.configure(state="normal")
        self.skills_box.delete("1.0", "end")

        if skills:
            for skill in skills:
                self.skills_box.insert(
                    "end",
                    f"• {skill['name']}\n   {skill['instructions']}\n\n",
                )
        else:
            self.skills_box.insert("end", "No skills saved yet.")

        self.skills_box.configure(state="disabled")


def main():
    app = JarvisDashboard()
    app.mainloop()


if __name__ == "__main__":
    main()
