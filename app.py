#!/usr/bin/env python3
"""Desktop app for finding a meeting point from postal codes or addresses."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox
from tkinter import scrolledtext

import login_window
import onemap
from geo import Point, format_km, solve

BG = "#F2F3F6"
CARD = "#FFFFFF"
INK = "#12151C"
MUTED = "#6B7280"
BORDER = "#E4E7EC"
FIELD = "#F7F8FA"
ACCENT = "#0A6CFF"
SUCCESS = "#18A05A"
DANGER = "#D93A3A"
FONT = "Helvetica Neue"


def font(size: int, weight: str = "normal") -> tuple[str, int, str]:
    return (FONT, size, weight)


class MeetingApp:
    def __init__(self) -> None:
        self.window = tk.Tk()
        self.window.title("OneMap Meeting Point")
        self.window.configure(bg=BG)
        self.window.minsize(760, 620)
        self._busy = False
        self._results: queue.Queue = queue.Queue()
        self.strategy = tk.StringVar(value="median")
        self.status = tk.StringVar(value="Ready")
        self._build()

    def _build(self) -> None:
        outer = tk.Frame(self.window, bg=BG, padx=28, pady=24)
        outer.pack(fill="both", expand=True)

        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x")
        tk.Label(header, text="Find a meeting point", bg=BG, fg=INK,
                 font=font(22, "bold")).pack(side="left")
        self.connect_button = tk.Label(header, text="Connect", bg=CARD, fg=ACCENT,
                                       font=font(11, "bold"), padx=12, pady=7,
                                       highlightthickness=1, highlightbackground=BORDER,
                                       cursor="pointinghand")
        self.connect_button.pack(side="right")
        self.connect_button.bind("<Button-1>", lambda _e: self._connect())

        tk.Label(outer, text=f"Enter up to {onemap.MAX_LOCATIONS} postal codes "
                             "or addresses, one per line.",
                 bg=BG, fg=MUTED, font=font(11)).pack(anchor="w", pady=(8, 6))

        card = tk.Frame(outer, bg=CARD, highlightthickness=1,
                        highlightbackground=BORDER, padx=18, pady=16)
        card.pack(fill="both", expand=True)

        self.input_box = scrolledtext.ScrolledText(
            card, height=9, wrap="word", font=font(12), bg=FIELD, fg=INK,
            insertbackground=INK, relief="flat", padx=10, pady=10,
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=ACCENT)
        self.input_box.pack(fill="x")
        self.input_box.focus_set()

        options = tk.Frame(card, bg=CARD)
        options.pack(fill="x", pady=(14, 0))
        tk.Label(options, text="Meeting method", bg=CARD, fg=MUTED,
                 font=font(10, "bold")).pack(side="left", padx=(0, 10))
        for value, label in (
            ("median", "Geometric median"),
            ("centroid", "Average centre"),
            ("minimax", "Minimise longest trip"),
        ):
            tk.Radiobutton(options, text=label, variable=self.strategy, value=value,
                           bg=CARD, fg=INK, selectcolor=CARD, activebackground=CARD,
                           activeforeground=INK, font=font(10),
                           highlightthickness=0, bd=0).pack(side="left", padx=(0, 8))

        self.calculate_button = tk.Label(card, text="Calculate meeting point",
                                         bg=ACCENT, fg="white", font=font(12, "bold"),
                                         pady=9, cursor="pointinghand")
        self.calculate_button.pack(fill="x", pady=(16, 0))
        self.calculate_button.bind("<Button-1>", lambda _e: self.calculate())

        tk.Label(card, textvariable=self.status, bg=CARD, fg=MUTED,
                 font=font(10), anchor="w").pack(fill="x", pady=(10, 8))

        self.output = scrolledtext.ScrolledText(
            card, height=11, wrap="word", font=font(11), bg=FIELD, fg=INK,
            relief="flat", padx=12, pady=10, state="disabled",
            highlightthickness=1, highlightbackground=BORDER)
        self.output.pack(fill="both", expand=True)

    def _connect(self) -> None:
        connected = login_window.open_login(self.window)
        if connected:
            self.connect_button.configure(text="Connected", fg=SUCCESS)
            self.status.set("Connected to OneMap")

    def calculate(self) -> None:
        if self._busy:
            return
        lines = [line.strip() for line in self.input_box.get("1.0", "end").splitlines()]
        lines = [line for line in lines if line]
        if len(lines) < 2:
            messagebox.showwarning(
                "Not enough locations",
                "Enter at least two postal codes or addresses.",
                parent=self.window)
            return
        if len(lines) > onemap.MAX_LOCATIONS:
            messagebox.showwarning(
                "Too many locations",
                f"Enter at most {onemap.MAX_LOCATIONS} postal codes or addresses.",
                parent=self.window)
            return

        self._busy = True
        self.calculate_button.configure(text="Resolving coordinates...", fg="white")
        self.status.set("Resolving locations...")
        threading.Thread(
            target=self._calculate_worker,
            args=(lines, self.strategy.get()),
            daemon=True,
        ).start()
        self.window.after(60, self._poll)

    def _calculate_worker(self, lines: list[str], strategy: str) -> None:
        try:
            client = onemap.OneMapClient()
            if not client.has_token:
                raise onemap.AuthError(
                    "Connect to OneMap with a valid access token or email and password.")
            resolved = [client.resolve(line) for line in lines]
            failures = [item for item in resolved if item.place is None]
            places = [item.place for item in resolved if item.place is not None]
            if len(places) < 2:
                raise onemap.OneMapError(
                    "At least two locations must resolve to coordinates.")
            points = [Point(place.lat, place.lng) for place in places]
            solution = solve(points, strategy)
            address = client.revgeocode(solution.center.lat, solution.center.lng)
            self._results.put(("ok", resolved, failures, solution, address))
        except Exception as exc:
            self._results.put(("error", str(exc)))

    def _poll(self) -> None:
        try:
            result = self._results.get_nowait()
        except queue.Empty:
            self.window.after(60, self._poll)
            return

        self._busy = False
        self.calculate_button.configure(text="Calculate meeting point", fg="white")
        if result[0] == "error":
            self.status.set("Calculation failed")
            messagebox.showerror("Could not calculate", result[1], parent=self.window)
            return

        _kind, resolved, failures, solution, address = result
        center = solution.center
        lines = [
            f"MEETING COORDINATES",
            f"Latitude:  {center.lat:.6f}",
            f"Longitude: {center.lng:.6f}",
            f"OneMap link: https://www.onemap.gov.sg/?lat={center.lat:.6f}&lng={center.lng:.6f}",
        ]
        if address:
            lines.append(f"Nearest address: {address}")
        lines.extend([
            "",
            f"Average distance: {format_km(solution.average_km)}",
            f"Longest distance: {format_km(solution.max_km)}",
            "",
            "Resolved locations:",
        ])
        for item in resolved:
            if item.place:
                lines.append(
                    f"- {item.label or item.raw}: {item.place.address or item.place.name} "
                    f"({item.place.lat:.6f}, {item.place.lng:.6f})")
        if failures:
            lines.extend(["", "Could not resolve:"])
            lines.extend(
                f"- {item.raw}: {item.error or 'not found'}"
                for item in failures)

        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", "\n".join(lines))
        self.output.configure(state="disabled")
        self.status.set(
            f"{len(resolved) - len(failures)} of {len(resolved)} locations resolved")

    def run(self) -> None:
        self.window.mainloop()


def main() -> int:
    MeetingApp().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
