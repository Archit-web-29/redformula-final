#!/usr/bin/env python3
"""Interactive single-shot motor identification. Defaults to preview only."""
import argparse
import signal
import sys
import time

from actuators import RearDrive, motor_to_us
from control import validate_config
from drive_lock import exclusive
import config as cfg

SIDES = {"l": "LEFT REAR", "r": "RIGHT REAR", "b": "BOTH REAR WHEELS"}


def pair(side, pct):
    if side not in SIDES or type(pct) is not int or not 2 <= pct <= 10:
        raise ValueError("Choose L, R or B and a whole percentage from 2 to 10")
    return (pct / 100 if side != "r" else 0., pct / 100 if side != "l" else 0.)


def burst(drive, side, pct):
    commands = pair(side, pct)
    try:
        drive.write(*commands)
        time.sleep(.65)
    finally:
        if drive.stop():
            raise RuntimeError("Stop failed. Cut motor power.")


def menu(drive=None):
    pct = 4
    while True:
        print(f"\n{'POWERED' if drive else 'PREVIEW'}    {pct:2d}%  |  0.65 s  |  Ctrl+C to exit")
        key = input("[L]eft  [R]ight  [B]oth  [+/-] 1%  [Q]uit  > ").strip().lower()
        if key == "q":
            break
        if key in ("+", "-"):
            pct = min(10, max(2, pct + (1 if key == "+" else -1)))
        if key not in SIDES:
            continue
        left, right = pair(key, pct)
        print(f"{SIDES[key]}  |  L {motor_to_us(left, cfg):.0f} us  R {motor_to_us(right, cfg):.0f} us")
        if drive and input("Wheels clear? Type GO for ONE pulse > ").strip() == "GO":
            burst(drive, key, pct)
            print("Minimum sent. Wait until both wheels stop. Verify side and forward direction.")


def exit_signal(*_):
    raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="enable physical motor pulses")
    args = parser.parse_args()
    validate_config(cfg)
    if not args.live:
        return menu()
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal for powered tests.")
    signal.signal(signal.SIGTERM, exit_signal)
    signal.signal(signal.SIGHUP, exit_signal)
    with exclusive():
        print("Stop f1car. Secure chassis with ALL wheels raised. Remove propellers.")
        print("Stay clear. Have an independent power cutoff ready. Start with ESC power OFF.")
        if input("Type LIFTED to enable minimum pulses > ").strip() != "LIFTED":
            return
        drive = RearDrive(cfg)
        try:
            input("Minimum sent. Connect motor power, then press Enter to arm.")
            time.sleep(cfg.ESC_ARM_SECONDS)
            menu(drive)
        finally:
            if drive.stop():
                raise RuntimeError("Stop failed. Cut motor power.")
            print("Minimum sent to both ESCs. Disconnect motor power.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
