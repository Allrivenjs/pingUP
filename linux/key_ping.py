#!/usr/bin/env python3
import os
import subprocess
import selectors
import evdev
from evdev import ecodes

TARGET = {ecodes.KEY_LEFTCTRL, ecodes.KEY_LEFTALT, ecodes.KEY_P}
IFACE = os.environ.get("PINGUP_IFACE", "eno1")
DELAY_MS = os.environ.get("PINGUP_DELAY_MS", "150ms")
JITTER_MS = os.environ.get("PINGUP_JITTER_MS", "50ms")
STATE_FILE = os.environ.get("PINGUP_STATE_FILE", "/run/pingup_state")


def write_state(is_on):
    try:
        with open(STATE_FILE, "w") as f:
            f.write("ON" if is_on else "OFF")
        os.chmod(STATE_FILE, 0o644)
    except OSError:
        pass


def find_keyboards():
    devices = [evdev.InputDevice(p) for p in evdev.list_devices()]
    return [d for d in devices if ecodes.EV_KEY in d.capabilities() and ecodes.KEY_A in d.capabilities()[ecodes.EV_KEY]]


def netem_active():
    out = subprocess.run(["tc", "qdisc", "show", "dev", IFACE], capture_output=True, text=True)
    return "netem" in out.stdout


def toggle_netem():
    if netem_active():
        subprocess.run(["tc", "qdisc", "del", "dev", IFACE, "root"])
        write_state(False)
        print(f"[{IFACE}] netem OFF (red normal)")
    else:
        subprocess.run([
            "tc", "qdisc", "add", "dev", IFACE, "root", "netem",
            "delay", DELAY_MS, JITTER_MS, "distribution", "normal",
        ])
        write_state(True)
        print(f"[{IFACE}] netem ON (delay {DELAY_MS} +/- {JITTER_MS})")


def main():
    keyboards = find_keyboards()
    if not keyboards:
        print("No keyboard device found (check group 'input' membership / re-login).")
        return

    print(f"Listening on: {[d.name for d in keyboards]}")
    write_state(netem_active())
    sel = selectors.DefaultSelector()
    for dev in keyboards:
        sel.register(dev, selectors.EVENT_READ)

    pressed = set()
    triggered = False

    print("Escuchando Ctrl+Alt+P para togglear latencia de red... Ctrl+C para salir.")
    try:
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

                    if TARGET <= pressed and not triggered:
                        triggered = True
                        toggle_netem()
    finally:
        if netem_active():
            subprocess.run(["tc", "qdisc", "del", "dev", IFACE, "root"])
            print(f"[{IFACE}] netem OFF (cleanup al salir)")
        write_state(False)


if __name__ == "__main__":
    main()
