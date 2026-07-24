#!/usr/bin/env python3
import os
import queue
import random
import threading
import time

import keyboard
import pydivert

HOTKEY = "ctrl+alt+p"
DELAY_S = float(os.environ.get("PINGUP_DELAY_MS", "150")) / 1000
JITTER_S = float(os.environ.get("PINGUP_JITTER_MS", "50")) / 1000

active = False
lock = threading.Lock()
pending = queue.PriorityQueue()
_seq = 0


def sender_loop():
    while True:
        release_time, _, packet, w = pending.get()
        now = time.time()
        if release_time > now:
            time.sleep(release_time - now)
        w.send(packet)


def divert_loop():
    global _seq
    with pydivert.WinDivert("outbound and ip") as w:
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
    print(f"netem-sim {'ON' if state else 'OFF'} (delay {DELAY_S * 1000:.0f}ms +/- {JITTER_S * 1000:.0f}ms)", flush=True)


def main():
    threading.Thread(target=divert_loop, daemon=True).start()
    keyboard.add_hotkey(HOTKEY, toggle)
    print(f"Escuchando {HOTKEY} (requiere Administrador)... Ctrl+C para salir.", flush=True)
    keyboard.wait()


if __name__ == "__main__":
    main()
