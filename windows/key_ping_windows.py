#!/usr/bin/env python3
import os
import queue
import random
import tempfile
import threading
import time

import keyboard
import pydivert

HOTKEY = "ctrl+alt+p"
DELAY_S = float(os.environ.get("PINGUP_DELAY_MS", "150")) / 1000
JITTER_S = float(os.environ.get("PINGUP_JITTER_MS", "50")) / 1000
IFIDX = os.environ.get("PINGUP_IFIDX", "").strip()
STATE_FILE = os.environ.get(
    "PINGUP_STATE_FILE",
    os.path.join(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()), "pingUP", "state.txt"),
)

active = False
lock = threading.Lock()
pending = queue.PriorityQueue()
_seq = 0


def write_state(is_on):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w") as f:
            f.write("ON" if is_on else "OFF")
    except OSError:
        pass


def sender_loop():
    while True:
        release_time, _, packet, w = pending.get()
        now = time.time()
        if release_time > now:
            time.sleep(release_time - now)
        w.send(packet)


def divert_loop():
    global _seq
    filter_expr = "outbound and ip"
    if IFIDX:
        filter_expr += f" and ifIdx == {IFIDX}"
    with pydivert.WinDivert(filter_expr) as w:
        threading.Thread(target=sender_loop, daemon=True).start()
        for packet in w:
            with lock:
                is_active = active
            if is_active:
                jitter = random.uniform(-JITTER_S, JITTER_S)
                delay = max(0.0, DELAY_S + jitter)
                _seq += 1
                pending.put((time.time() + delay, _seq, packet, w))
            else:
                w.send(packet)


def toggle(*_args):
    global active
    with lock:
        active = not active
        state = active
    write_state(state)
    print(f"netem-sim {'ON' if state else 'OFF'} (delay {DELAY_S * 1000:.0f}ms +/- {JITTER_S * 1000:.0f}ms)", flush=True)


def main():
    write_state(False)
    threading.Thread(target=divert_loop, daemon=True).start()
    keyboard.add_hotkey(HOTKEY, toggle)
    iface_info = f"ifIdx={IFIDX}" if IFIDX else "todas las interfaces"
    print(f"Escuchando {HOTKEY} (requiere Administrador). Interfaz: {iface_info}. Ctrl+C para salir.", flush=True)
    keyboard.wait()


if __name__ == "__main__":
    main()
