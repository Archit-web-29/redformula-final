#!/usr/bin/env python3
"""Shows live controller values.  sudo python3 test_controller.py   (Ctrl+C to quit)
Check: stick left = negative, R2/L2 go 0.00 -> 1.00, Circle/Square print +1/-1."""
import time
import config as cfg
from control import centered_stick
from pit_setup import load_profile, summary


def main():
    from controller import DualSense
    try:
        print(summary(load_profile(cfg)))
    except FileNotFoundError:
        print("No pit.json. Showing raw stick centre.")

    pad = DualSense(cfg)
    print("Waiting for controller... press the PS button")
    try:
        while True:
            s, t, b, ok, presses = pad.read()
            for p in presses:
                label = {1: "Circle (+1)", -1: "Square (-1)"}.get(p, f"D-pad trim {p}")
                print(f"\nButton: {label}")
            print(f"\r{'CONNECTED' if ok else 'waiting  '}  raw={s:+.3f} steer={centered_stick(s, cfg.STICK_CENTER):+.3f}  "
                  f"R2={t:.2f}  L2={b:.2f}   ", end="", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
