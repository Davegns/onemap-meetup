"""Sign-in window: takes a OneMap access token (or account login) and stores it
in the macOS Keychain. Nothing is printed or logged.

Standalone:
    python3 login_window.py
"""

from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

import onemap
import credential_store as vault

BG = "#F2F3F6"
CARD = "#FFFFFF"
INK = "#12151C"
MUTED = "#6B7280"
BORDER = "#E4E7EC"
FIELD = "#F7F8FA"
ACCENT = "#0A6CFF"
ACCENT_HOVER = "#0A5FE0"
SUCCESS = "#18A05A"
DANGER = "#D93A3A"
FONT = "Helvetica Neue"
REGISTER_URL = "https://www.onemap.gov.sg/apidocs/register"


def font(size: int, weight: str = "normal") -> tuple:
    return (FONT, size, weight)


class LoginWindow:
    def __init__(self, parent: tk.Misc | None = None) -> None:
        self.window = tk.Toplevel(parent) if parent else tk.Tk()
        self.window.title("Connect to OneMap")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.success = False
        self._busy = False
        self._results: queue.Queue = queue.Queue()

        self.mode = tk.StringVar(value="token")
        self.token = tk.StringVar()
        self.email = tk.StringVar()
        self.password = tk.StringVar()
        self.reveal = tk.BooleanVar(value=False)
        self.message = tk.StringVar(value="Paste the access token from your OneMap account.")
        self._build()
        self.window.protocol("WM_DELETE_WINDOW", self._close)
        self.window.after(120, self._focus_field)

    # ------------------------------------------------------------------ ui
    def _build(self) -> None:
        outer = tk.Frame(self.window, bg=BG, padx=28, pady=24)
        outer.pack()

        tk.Label(outer, text="Connect to OneMap", bg=BG, fg=INK,
                 font=font(20, "bold")).pack(anchor="w")
        tk.Label(outer, text="Stored in the macOS Keychain. Nothing leaves this Mac.",
                 bg=BG, fg=MUTED, font=font(11)).pack(anchor="w", pady=(2, 16))

        card = tk.Frame(outer, bg=CARD, highlightthickness=1, highlightbackground=BORDER,
                        padx=22, pady=18)
        card.pack(fill="x")

        tabs = tk.Frame(card, bg="#EEF0F4", padx=3, pady=3)
        tabs.pack(fill="x")
        self._tabs: dict[str, tk.Label] = {}
        for key, label in (("token", "Access token"), ("account", "Email & password")):
            tab = tk.Label(tabs, text=label, bg="#EEF0F4", fg=MUTED, font=font(11, "bold"),
                           pady=6, cursor="pointinghand")
            tab.pack(side="left", expand=True, fill="x")
            tab.bind("<Button-1>", lambda _e, k=key: self._set_mode(k))
            self._tabs[key] = tab

        self._fields = tk.Frame(card, bg=CARD)
        self._fields.pack(fill="x", pady=(16, 0))

        # ---- token mode
        self._token_frame = tk.Frame(self._fields, bg=CARD)
        tk.Label(self._token_frame, text="OneMap access token", bg=CARD, fg=MUTED,
                 font=font(10, "bold")).pack(anchor="w")
        self.token_entry = self._entry(self._token_frame, self.token)
        self.token_entry.pack(fill="x", ipady=6, pady=(4, 0))
        self.token_hint = tk.Label(
            self._token_frame, text="Starts with eyJ and is about 700-900 characters.",
            bg=CARD, fg=MUTED, font=font(10), anchor="w", justify="left", wraplength=350)
        self.token_hint.pack(anchor="w", pady=(6, 0))
        self.token.trace_add("write", lambda *_: self._token_feedback())

        # ---- account mode
        self._account_frame = tk.Frame(self._fields, bg=CARD)
        tk.Label(self._account_frame, text="OneMap email", bg=CARD, fg=MUTED,
                 font=font(10, "bold")).pack(anchor="w")
        self.email_entry = self._entry(self._account_frame, self.email)
        self.email_entry.pack(fill="x", ipady=6, pady=(4, 12))
        tk.Label(self._account_frame, text="Password", bg=CARD, fg=MUTED,
                 font=font(10, "bold")).pack(anchor="w")
        self.password_entry = self._entry(self._account_frame, self.password, secret=True)
        self.password_entry.pack(fill="x", ipady=6, pady=(4, 0))

        reveal = tk.Checkbutton(card, text="Show what I typed", variable=self.reveal,
                                command=self._toggle_reveal, bg=CARD, fg=MUTED,
                                activebackground=CARD, activeforeground=INK,
                                selectcolor=CARD, font=font(10), bd=0, highlightthickness=0)
        reveal.pack(anchor="w", pady=(10, 0))

        self.button = tk.Label(card, text="Connect", bg=ACCENT, fg="white",
                               font=font(12, "bold"), cursor="pointinghand", pady=9)
        self.button.pack(fill="x", pady=(14, 0))
        self.button.bind("<Button-1>", lambda _e: self.connect())
        self.button.bind("<Enter>", lambda _e: self._hover(True))
        self.button.bind("<Leave>", lambda _e: self._hover(False))

        self.status = tk.Label(card, textvariable=self.message, bg=CARD, fg=MUTED,
                               font=font(10), wraplength=350, justify="left")
        self.status.pack(anchor="w", pady=(10, 0))

        links = tk.Frame(outer, bg=BG)
        links.pack(fill="x", pady=(14, 0))
        register = tk.Label(links, text="Where do I get a token?", bg=BG, fg=ACCENT,
                            font=font(10, "bold"), cursor="pointinghand")
        register.pack(side="left")
        register.bind("<Button-1>", lambda _e: webbrowser.open(REGISTER_URL))
        tk.Label(links, text="Esc to close", bg=BG, fg=MUTED,
                 font=font(10)).pack(side="right")

        for entry in (self.token_entry, self.email_entry, self.password_entry):
            entry.bind("<Return>", lambda _e: self.connect())
        self.window.bind("<Escape>", lambda _e: self._close())
        self._set_mode("token")

    def _entry(self, parent: tk.Widget, variable: tk.StringVar,
               secret: bool = True) -> tk.Entry:
        return tk.Entry(parent, textvariable=variable, font=font(12),
                        relief="flat", bg=FIELD, fg=INK, width=40,
                        show="\u2022" if secret else "",
                        highlightthickness=1, highlightbackground=BORDER,
                        highlightcolor=ACCENT, insertbackground=INK)

    def _set_mode(self, mode: str) -> None:
        self.mode.set(mode)
        self._token_frame.pack_forget()
        self._account_frame.pack_forget()
        if mode == "token":
            self._token_frame.pack(fill="x")
            self._set_message("Paste the access token from your OneMap account.")
        else:
            self._account_frame.pack(fill="x")
            self._set_message("The app will fetch fresh tokens for you.")
        for key, tab in self._tabs.items():
            selected = key == mode
            tab.configure(bg=CARD if selected else "#EEF0F4",
                          fg=INK if selected else MUTED)
        self._toggle_reveal()
        self._focus_field()

    def _token_feedback(self) -> None:
        value = self.token.get().strip()
        if not value:
            self.token_hint.configure(
                text="Starts with eyJ and is about 700-900 characters.", fg=MUTED)
        elif vault.looks_like_token(value):
            self.token_hint.configure(
                text=f"{len(value)} characters \u2014 looks right.", fg=SUCCESS)
        elif "\n" in value or " " in value:
            self.token_hint.configure(
                text=f"{len(value)} characters including spaces or line breaks \u2014 "
                     "keep only the token itself.", fg=DANGER)
        else:
            self.token_hint.configure(
                text=f"{len(value)} characters \u2014 too short or not a JWT. "
                     f"The full token is usually 700+ characters; copy it again.",
                fg=DANGER)

    def _toggle_reveal(self) -> None:
        show = "" if self.reveal.get() else "\u2022"
        self.token_entry.configure(show=show)
        self.password_entry.configure(show=show)

    def _focus_field(self) -> None:
        target = self.token_entry if self.mode.get() == "token" else self.email_entry
        target.focus_set()

    def _hover(self, entering: bool) -> None:
        if not self._busy:
            self.button.configure(bg=ACCENT_HOVER if entering else ACCENT)

    def _set_message(self, text: str, color: str = MUTED) -> None:
        self.message.set(text)
        self.status.configure(fg=color)

    # ------------------------------------------------------------- actions
    def connect(self) -> None:
        if self._busy:
            return
        if self.mode.get() == "token":
            secret = self.token.get().strip()
            if not vault.looks_like_token(secret):
                self._set_message(
                    f"That is {len(secret)} characters, but a OneMap token is a long "
                    "value starting with eyJ. Try pasting again.", DANGER)
                return
            payload = ("token", secret)
        else:
            email, password = self.email.get().strip(), self.password.get()
            if "@" not in email or "." not in email.split("@")[-1]:
                self._set_message("That email address does not look complete.", DANGER)
                return
            if not 8 <= len(password) <= 60:
                self._set_message("OneMap passwords are 8-60 characters.", DANGER)
                return
            payload = ("account", (email, password))

        self._busy = True
        self.button.configure(text="Checking\u2026", bg=MUTED)
        self._set_message("Talking to OneMap\u2026")
        threading.Thread(target=self._verify, args=payload, daemon=True).start()
        self.window.after(60, self._poll)

    def _verify(self, kind: str, value) -> None:
        try:
            if kind == "token":
                self._test_token(value)
                vault.save_token(value)
                vault.clear_credentials()
            else:
                email, password = value
                token = self._fetch_token(email, password)
                vault.save_credentials(email, password)
                vault.save_token(token)
        except urllib.error.HTTPError as exc:
            self._results.put(("error", _error_text(exc)))
        except Exception as exc:
            self._results.put(("error", str(exc)[:180]))
        else:
            self._results.put(("ok", f"Connected \u2014 token verified with OneMap "
                                     f"({len(vault.load_token() or '')} characters saved)."))

    @staticmethod
    def _test_token(token: str) -> None:
        query = urllib.parse.urlencode({
            "searchVal": "238823", "returnGeom": "Y",
            "getAddrDetails": "Y", "pageNum": "1"})
        last: Exception | None = None
        for header in (token, f"Bearer {token}"):
            request = urllib.request.Request(
                f"{onemap.BASE}/common/elastic/search?{query}",
                headers={"Authorization": header, "User-Agent": onemap.USER_AGENT,
                         "Accept": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=25,
                                            context=onemap._ssl_context()) as response:
                    data = json.loads(response.read().decode("utf-8"))
                if data.get("results") is not None:
                    return
                last = RuntimeError(data.get("message") or "unexpected response")
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code not in (401, 403):
                    raise
        raise last or RuntimeError("OneMap rejected the token.")

    @staticmethod
    def _fetch_token(email: str, password: str) -> str:
        body = json.dumps({"email": email, "password": password}).encode()
        request = urllib.request.Request(
            f"{onemap.BASE}/auth/post/getToken", data=body,
            headers={"Content-Type": "application/json", "User-Agent": onemap.USER_AGENT})
        with urllib.request.urlopen(request, timeout=25,
                                    context=onemap._ssl_context()) as response:
            data = json.loads(response.read().decode("utf-8"))
        token = (data.get("access_token") or "").strip()
        if not token:
            raise RuntimeError("OneMap did not return a token.")
        return token

    def _poll(self) -> None:
        try:
            kind, payload = self._results.get_nowait()
        except queue.Empty:
            self.window.after(60, self._poll)
            return
        if kind == "ok":
            self._succeeded(payload)
        else:
            self._failed(payload)

    def _failed(self, reason: str) -> None:
        self._busy = False
        self.button.configure(text="Connect", bg=ACCENT)
        self._set_message(f"Could not connect: {reason}", DANGER)

    def _succeeded(self, detail: str = "") -> None:
        self.success = True
        self._busy = False
        self.button.configure(text="Close", bg=SUCCESS)
        self.button.bind("<Button-1>", lambda _e: self._close())
        self._set_message(detail or "Connected. Saved to your Keychain.", SUCCESS)

    def _close(self) -> None:
        self.window.destroy()

    def run(self) -> bool:
        self.window.mainloop()
        return self.success


def _error_text(exc: urllib.error.HTTPError) -> str:
    try:
        payload = json.loads(exc.read().decode("utf-8", "replace"))
        for key in ("error", "message"):
            if payload.get(key):
                return str(payload[key])
    except Exception:
        pass
    return f"OneMap returned HTTP {exc.code}"


def open_login(parent: tk.Misc | None = None) -> bool:
    return LoginWindow(parent).run()


if __name__ == "__main__":
    window = LoginWindow()
    window.window.lift()
    window.window.attributes("-topmost", True)
    window.window.after(400, lambda: window.window.attributes("-topmost", False))
    window.window.focus_force()
    connected = window.run()
    print("connected" if connected else "not connected")
