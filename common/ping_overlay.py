#!/usr/bin/env python3
import os
import platform
import re
import subprocess
import tempfile
import tkinter as tk

TARGET = os.environ.get("PINGUP_TARGET", "8.8.8.8")
INTERVAL_MS = 1500
SAMPLES = 6
IS_WINDOWS = platform.system() == "Windows"

DEFAULT_STATE_FILE = (
    os.path.join(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()), "pingUP", "state.txt")
    if IS_WINDOWS
    else "/run/pingup_state"
)
STATE_FILE = os.environ.get("PINGUP_STATE_FILE", DEFAULT_STATE_FILE)


def measure_ping():
    if IS_WINDOWS:
        cmd = ["ping", "-n", str(SAMPLES), "-w", "1000", TARGET]
    else:
        cmd = ["ping", "-c", str(SAMPLES), "-i", "0.2", "-W", "1", TARGET]
    kwargs = {"capture_output": True, "text": True, "timeout": SAMPLES + 3}
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        out = subprocess.run(cmd, **kwargs).stdout
    except Exception:
        return None
    times = [float(m) for m in re.findall(r"time[=<]\s*([\d.]+)\s*ms", out, re.IGNORECASE)]
    return sum(times) / len(times) if times else None


def read_lag_state():
    try:
        with open(STATE_FILE, "r") as f:
            return f.read().strip().upper() == "ON"
    except FileNotFoundError:
        return None


class Overlay:
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.85)
        except tk.TclError:
            pass
        self.root.geometry("+40+60")
        self.root.configure(bg="black")

        frame = tk.Frame(self.root, bg="black")
        frame.pack()

        self.dot = tk.Label(frame, text="●", fg="gray", bg="black", font=("Consolas", 11, "bold"))
        self.dot.pack(side="left", padx=(6, 0), pady=2)

        self.label = tk.Label(
            frame, text=f"{TARGET}: -- ms", fg="lime", bg="black",
            font=("Consolas", 11, "bold"), padx=6, pady=2,
        )
        self.label.pack(side="left")

        self._drag = {"x": 0, "y": 0}
        for widget in (self.root, frame, self.dot, self.label):
            widget.bind("<Button-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)

        self.update_ping()
        self.update_lag_state()

    def _start_drag(self, event):
        self._drag["x"], self._drag["y"] = event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y()

    def _on_drag(self, event):
        x = event.x_root - self._drag["x"]
        y = event.y_root - self._drag["y"]
        self.root.geometry(f"+{x}+{y}")

    def update_ping(self):
        rtt = measure_ping()
        if rtt is None:
            self.label.config(text=f"{TARGET}: timeout", fg="red")
        else:
            color = "lime" if rtt < 80 else "yellow" if rtt < 150 else "red"
            self.label.config(text=f"{TARGET}: {rtt:.0f} ms", fg=color)
        self.root.after(INTERVAL_MS, self.update_ping)

    def update_lag_state(self):
        state = read_lag_state()
        if state is None:
            self.dot.config(fg="gray")
        elif state:
            self.dot.config(fg="red")
        else:
            self.dot.config(fg="green")
        self.root.after(500, self.update_lag_state)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Overlay().run()
