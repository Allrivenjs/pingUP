#!/usr/bin/env python3
import json
import os
import platform
import re
import socket
import subprocess
import tempfile
import threading
import time
import tkinter as tk

TARGET = os.environ.get("PINGUP_TARGET", "8.8.8.8")
INTERVAL_MS = 1500
SAMPLES = 6
AUTO_HIDE_S = float(os.environ.get("PINGUP_AUTOHIDE_S", "10"))
TOGGLE_HOTKEY = "ctrl+alt+o"
TCP_TIMEOUT_S = 1.5
TCP_INTERVAL_S = 2.5
IS_WINDOWS = platform.system() == "Windows"
CURRENT_PLATFORM = "windows" if IS_WINDOWS else "linux"

LOL_PROCESS_NAMES = {"league of legends.exe"}
LOL_PORT_RANGE = range(5000, 5500)

# Estos hosts son infraestructura oficial conocida de cada proveedor, NO el
# servidor exacto de partida (esos son dinamicos / no publicos, y varios
# quedan detras de un CDN que termina la conexion cerca tuyo sin importar
# donde este el datacenter real). Sirven como referencia de latencia hacia
# el proveedor. Edita el archivo de config si conseguis algo mas preciso.
# LoL usa deteccion dinamica: cuando el proceso del juego esta en partida,
# se mide ping directo a la IP real del servidor (no a un host fijo).
DEFAULT_TARGETS = [
    {"label": "LoL", "dynamic": "lol_match", "platforms": ["windows"]},
    {"label": "Roblox", "host": "www.roblox.com", "port": 443},
    {"label": "FC26 (EA)", "host": "www.ea.com", "port": 443, "platforms": ["windows"]},
]


def _platform_ok(t):
    platforms = t.get("platforms")
    return not platforms or CURRENT_PLATFORM in platforms

DEFAULT_STATE_FILE = (
    os.path.join(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()), "pingUP", "state.txt")
    if IS_WINDOWS
    else "/run/pingup_state"
)
STATE_FILE = os.environ.get("PINGUP_STATE_FILE", DEFAULT_STATE_FILE)

DEFAULT_TARGETS_FILE = (
    os.path.join(os.environ.get("APPDATA", tempfile.gettempdir()), "pingUP", "targets.json")
    if IS_WINDOWS
    else os.path.expanduser("~/.config/pingUP/targets.json")
)
TARGETS_FILE = os.environ.get("PINGUP_TARGETS_FILE", DEFAULT_TARGETS_FILE)

toggle_visibility_requested = threading.Event()
targets_lock = threading.Lock()
target_results = {}
target_status = {}


def load_targets():
    if not os.path.exists(TARGETS_FILE):
        try:
            os.makedirs(os.path.dirname(TARGETS_FILE), exist_ok=True)
            with open(TARGETS_FILE, "w") as f:
                json.dump(DEFAULT_TARGETS, f, indent=2)
        except OSError:
            return [t for t in DEFAULT_TARGETS if _platform_ok(t)]
    try:
        with open(TARGETS_FILE) as f:
            data = json.load(f)
        if isinstance(data, list) and data:
            return [t for t in data if _platform_ok(t)]
    except (OSError, json.JSONDecodeError):
        pass
    return [t for t in DEFAULT_TARGETS if _platform_ok(t)]


def icmp_ping(host, samples=SAMPLES):
    if IS_WINDOWS:
        cmd = ["ping", "-n", str(samples), "-w", "1000", host]
    else:
        cmd = ["ping", "-c", str(samples), "-i", "0.2", "-W", "1", host]
    kwargs = {"capture_output": True, "text": True, "timeout": samples + 3}
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        out = subprocess.run(cmd, **kwargs).stdout
    except Exception:
        return None
    times = [float(m) for m in re.findall(r"time[=<]\s*([\d.]+)\s*ms", out, re.IGNORECASE)]
    return sum(times) / len(times) if times else None


def measure_ping():
    return icmp_ping(TARGET)


def tcp_ping(host, port):
    start = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=TCP_TIMEOUT_S):
            pass
        return (time.monotonic() - start) * 1000
    except OSError:
        return None


def resolve_lol_match_ip():
    """Busca la IP real del servidor de partida via las conexiones activas
    del proceso del juego. Requiere psutil (solo se instala en Windows)."""
    try:
        import psutil
    except ImportError:
        return None, "psutil no disponible"

    for proc in psutil.process_iter(["name"]):
        try:
            name = (proc.info["name"] or "").lower()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if name not in LOL_PROCESS_NAMES:
            continue
        try:
            conns = proc.connections(kind="inet")
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        fallback = None
        for c in conns:
            if not c.raddr:
                continue
            ip = c.raddr.ip if hasattr(c.raddr, "ip") else c.raddr[0]
            port = c.raddr.port if hasattr(c.raddr, "port") else c.raddr[1]
            if ip.startswith("127.") or ip == "::1":
                continue
            if port in LOL_PORT_RANGE:
                return ip, None
            fallback = ip
        if fallback:
            return fallback, None

    return None, "sin partida activa"


def measure_target(t):
    if t.get("dynamic") == "lol_match":
        ip, status = resolve_lol_match_ip()
        if ip is None:
            return None, status
        return icmp_ping(ip, samples=3), ip
    return tcp_ping(t["host"], t.get("port", 443)), None


def start_targets_worker():
    targets = load_targets()

    def worker():
        while True:
            for t in targets:
                rtt, status = measure_target(t)
                with targets_lock:
                    target_results[t["label"]] = rtt
                    target_status[t["label"]] = status
            time.sleep(TCP_INTERVAL_S)

    threading.Thread(target=worker, daemon=True).start()
    return targets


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
    def __init__(self, targets):
        self.targets = targets
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.85)
        except tk.TclError:
            pass
        self.root.geometry("+40+60")
        self.root.configure(bg="black")

        main_frame = tk.Frame(self.root, bg="black")
        main_frame.pack(fill="x")

        self.dot = tk.Label(main_frame, text="●", fg="gray", bg="black", font=("Consolas", 11, "bold"))
        self.dot.pack(side="left", padx=(6, 0), pady=2)

        self.label = tk.Label(
            main_frame, text=f"{TARGET}: -- ms", fg="lime", bg="black",
            font=("Consolas", 11, "bold"), padx=6, pady=2,
        )
        self.label.pack(side="left")

        self.targets_frame = tk.Frame(self.root, bg="black")
        self.target_labels = {}
        for t in self.targets:
            lbl = tk.Label(
                self.targets_frame, text=f"{t['label']}: -- ms", fg="gray", bg="black",
                font=("Consolas", 9), padx=6, anchor="w",
            )
            lbl.pack(fill="x")
            self.target_labels[t["label"]] = lbl

        self.expanded = False

        self._drag = {"x": 0, "y": 0, "start_root": (0, 0)}
        # No bindear en self.root: es el "toplevel" implicito en la cadena de
        # bindtags de sus hijos, asi que duplicaria cada evento (toggle+detoggle).
        for widget in (main_frame, self.dot, self.label):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)
            widget.bind("<ButtonRelease-1>", self._on_release)

        self.visible = True
        self.prev_lag_state = None
        self._autohide_job = None

        self.update_ping()
        self.update_lag_state()
        self.update_target_labels()
        self.poll_toggle_requests()

    def _start_drag(self, event):
        self._drag["x"] = event.x_root - self.root.winfo_x()
        self._drag["y"] = event.y_root - self.root.winfo_y()
        self._drag["start_root"] = (event.x_root, event.y_root)

    def _on_drag(self, event):
        x = event.x_root - self._drag["x"]
        y = event.y_root - self._drag["y"]
        self.root.geometry(f"+{x}+{y}")

    def _on_release(self, event):
        dx = event.x_root - self._drag["start_root"][0]
        dy = event.y_root - self._drag["start_root"][1]
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < 15:
            self.toggle_expanded()

    def toggle_expanded(self):
        if self.expanded:
            self.targets_frame.pack_forget()
            self.expanded = False
        else:
            self.targets_frame.pack(fill="x")
            self.expanded = True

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

    def update_target_labels(self):
        with targets_lock:
            results = dict(target_results)
            statuses = dict(target_status)
        for label, widget in self.target_labels.items():
            rtt = results.get(label)
            if rtt is None:
                status = statuses.get(label)
                text = f"{label}: {status}" if status else f"{label}: -- ms"
                widget.config(text=text, fg="gray")
            else:
                color = "lime" if rtt < 80 else "yellow" if rtt < 150 else "red"
                widget.config(text=f"{label}: {rtt:.0f} ms", fg=color)
        self.root.after(1500, self.update_target_labels)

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
    targets = start_targets_worker()
    print(f"Overlay listo. {TOGGLE_HOTKEY} muestra/oculta. Click en el visor expande la lista de servidores.", flush=True)
    print(f"Targets ({TARGETS_FILE}): {[t['label'] for t in targets]}", flush=True)
    Overlay(targets).run()
