#!/usr/bin/env python3
import os
import platform
import re
import subprocess
import tempfile
import threading
import tkinter as tk

TARGET = os.environ.get("PINGUP_TARGET", "8.8.8.8")
INTERVAL_MS = 1500
SAMPLES = 6
AUTO_HIDE_S = float(os.environ.get("PINGUP_AUTOHIDE_S", "10"))
TOGGLE_HOTKEY = "ctrl+alt+o"
IS_WINDOWS = platform.system() == "Windows"

DEFAULT_STATE_FILE = (
    os.path.join(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()), "pingUP", "state.txt")
    if IS_WINDOWS
    else "/run/pingup_state"
)
STATE_FILE = os.environ.get("PINGUP_STATE_FILE", DEFAULT_STATE_FILE)

toggle_visibility_requested = threading.Event()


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


def start_hotkey_listener():
    """Escucha Ctrl+Alt+O en segundo plano y marca toggle_visibility_requested."""
    if IS_WINDOWS:
        try:
            import keyboard
            keyboard.add_hotkey(TOGGLE_HOTKEY, toggle_visibility_requested.set)
        except Exception as exc:
            print(f"No se pudo registrar hotkey de visibilidad: {exc}", flush=True)
        return

    try:
        import selectors
        import evdev
        from evdev import ecodes
    except Exception as exc:
        print(f"No se pudo registrar hotkey de visibilidad: {exc}", flush=True)
        return

    combo = {ecodes.KEY_LEFTCTRL, ecodes.KEY_LEFTALT, ecodes.KEY_O}

    def find_keyboards():
        devices = [evdev.InputDevice(p) for p in evdev.list_devices()]
        return [d for d in devices if ecodes.EV_KEY in d.capabilities() and ecodes.KEY_A in d.capabilities()[ecodes.EV_KEY]]

    def listen():
        keyboards = find_keyboards()
        if not keyboards:
            print("Hotkey de visibilidad: no se encontro teclado.", flush=True)
            return
        sel = selectors.DefaultSelector()
        for dev in keyboards:
            sel.register(dev, selectors.EVENT_READ)
        pressed = set()
        triggered = False
        while True:
            for key, _ in sel.select():
                dev = key.fileobj
                for event in dev.read():
                    if event.type != ecodes.EV_KEY:
                        continue
                    code = event.code
                    if event.value == 1:
                        pressed.add(code)
                    elif event.value == 0:
                        pressed.discard(code)
                        triggered = False
                    if combo <= pressed and not triggered:
                        triggered = True
                        toggle_visibility_requested.set()

    threading.Thread(target=listen, daemon=True).start()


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

        self.visible = True
        self.prev_lag_state = None
        self._autohide_job = None

        self.update_ping()
        self.update_lag_state()
        self.poll_toggle_requests()

    def _start_drag(self, event):
        self._drag["x"], self._drag["y"] = event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y()

    def _on_drag(self, event):
        x = event.x_root - self._drag["x"]
        y = event.y_root - self._drag["y"]
        self.root.geometry(f"+{x}+{y}")

    def show(self):
        if not self.visible:
            self.root.deiconify()
            self.visible = True

    def hide(self):
        if self.visible:
            self.root.withdraw()
            self.visible = False

    def _cancel_autohide(self):
        if self._autohide_job is not None:
            self.root.after_cancel(self._autohide_job)
            self._autohide_job = None

    def _schedule_autohide(self):
        self._cancel_autohide()
        self._autohide_job = self.root.after(int(AUTO_HIDE_S * 1000), self._autohide_fire)

    def _autohide_fire(self):
        self._autohide_job = None
        self.hide()

    def poll_toggle_requests(self):
        if toggle_visibility_requested.is_set():
            toggle_visibility_requested.clear()
            if self.visible:
                self.hide()
            else:
                self.show()
            self._cancel_autohide()
        self.root.after(150, self.poll_toggle_requests)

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
        else:
            if state:
                self.dot.config(fg="red")
                if not self.visible:
                    self.show()
                self._cancel_autohide()
            else:
                self.dot.config(fg="green")
                if self.prev_lag_state:
                    self.show()
                    self._schedule_autohide()
            self.prev_lag_state = state
        self.root.after(500, self.update_lag_state)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    start_hotkey_listener()
    print(f"Overlay listo. {TOGGLE_HOTKEY} muestra/oculta. Auto-hide {AUTO_HIDE_S:.0f}s tras apagar el lag.", flush=True)
    Overlay().run()
