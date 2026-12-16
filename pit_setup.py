#!/usr/bin/env python3
"""Motor-free calibration. Run directly over SSH or use pit.py on the desktop."""
import json
import math
import os
from pathlib import Path
import statistics
import tempfile
import time

import config as cfg

PROFILE = Path(__file__).resolve().with_name("pit.json")
GUIDE = (
    "Release both triggers and the stick. Keep the chassis still and level.",
    "Turn LEFT by hand about 60 degrees, then hold. Do not turn back yet.",
    "Turn RIGHT back to the start, then hold the chassis still.",
)


def vertical(accel):
    length = math.hypot(*accel)
    axis = max(range(3), key=lambda i: abs(accel[i]))
    if not .85 <= length <= 1.15 or abs(accel[axis]) < .94 * length:
        raise ValueError("Set the car level. Check the sensor mount and accelerometer.")
    return axis, 1 if accel[axis] > 0 else -1


def rotation(angles):
    axis = max(range(3), key=lambda i: abs(angles[i]))
    turn = angles[axis]
    if not 25 <= abs(turn) <= 120 or abs(turn) < .94 * math.hypot(*angles):
        raise ValueError("Turn smoothly 45-90 degrees on a level surface. Hold at the end.")
    return axis, 1 if turn > 0 else -1


def check_profile(data):
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unknown pit profile")
    axis, sign, center = (data.get(key) for key in ("axis", "sign", "center"))
    if (type(axis) is not int or axis not in (0, 1, 2)
            or type(sign) is not int or sign not in (-1, 1)
            or type(center) not in (float, int) or not -.15 <= center <= .15):
        raise ValueError("Invalid calibration values")
    return axis, sign, center


def load_profile(c, path=PROFILE):
    info = json.loads(path.read_text(encoding="utf-8"))
    c.YAW_AXIS, c.YAW_SIGN, c.STICK_CENTER = check_profile(info)
    return info


def save_profile(data, path=PROFILE):
    check_profile(data)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


class Setup:
    """Three explicit capture windows. No access to PWM or motor power."""
    def __init__(self):
        self.step = 0
        self.active = False
        self.result = None
        self.progress = 0.0
        self.angles = [0.0] * 3

    def begin(self, now):
        if self.active or self.result:
            return
        self.start = self.last = now
        self.active = True
        self.progress = 0.0
        self.sticks = []
        self.angles = [0.0] * 3
        self.motion = [0.0] * 3

    def sample(self, now, pad, accel, gyro):
        if not self.active:
            return
        steer, throttle, brake, online, _ = pad
        dt, self.last = now - self.last, now
        if (not online or max(throttle, brake) > cfg.TRIGGER_DEADZONE
                or not math.isfinite(steer) or abs(steer) > .15):
            raise ValueError("Connect DualSense. Release R2, L2 and the left stick.")
        if not 0 <= dt <= .12 or not all(map(math.isfinite, gyro)) or max(map(abs, gyro)) > 220:
            raise ValueError("Sample gap or excessive rotation. Try again more slowly.")
        if not self.step:
            if max(map(abs, gyro)) > 2.0:
                raise ValueError("Movement detected. Keep the car still.")
            self.up = vertical(accel)
            self.sticks.append(steer)
        else:
            for i, rate in enumerate(gyro):
                self.angles[i] += rate * dt
                self.motion[i] += abs(rate) * dt
        self.progress = min(1., (now - self.start) / (3.5 if self.step else 1.5))
        if self.progress < 1:
            return
        self.active = False
        if not self.step:
            if len(self.sticks) < 20 or max(self.sticks) - min(self.sticks) > .04:
                raise ValueError("Unstable stick. Release it and check the controller.")
            self.center = statistics.median(self.sticks)
        else:
            axis, sign = rotation(self.angles)
            if self.motion[axis] > abs(self.angles[axis]) * 1.20 or max(map(abs, gyro)) > 5:
                raise ValueError("Make one smooth turn and stop before the timer ends.")
            if (axis, sign if self.step == 1 else -sign) != self.up:
                raise ValueError("Turn disagrees with vertical. Check direction and mount.")
            if self.step == 1:
                self.left = self.angles[axis]
            else:
                if abs(self.left + self.angles[axis]) > .25 * abs(self.left):
                    raise ValueError("Return through the same angle as the first turn.")
                self.result = dict(version=1, axis=axis, sign=-sign, center=self.center)
        self.step += 1


def devices():
    from controller import DualSense
    from imu import MPU6050
    pad = DualSense(cfg)
    sensor = MPU6050(cfg.I2C_BUS, cfg.IMU_ADDRESS)
    try:
        print("Motor power OFF. Keep still for gyro zeroing...", flush=True)
        sensor.calibrate(cfg.GYRO_CAL_SECONDS)
        return pad, sensor
    except BaseException:
        sensor.bus.close()
        raise


def summary(data):
    axis, sign, center = check_profile(data)
    return f"Yaw {'XYZ'[axis]}  sign {sign:+d}   |   stick centre {center:+.3f}"


def main():
    pad, sensor = devices()
    try:
        while True:
            setup = Setup()
            try:
                for instruction in GUIDE:
                    input(instruction + "  [Enter to begin]")
                    setup.begin(time.monotonic())
                    while setup.active:
                        a, g = sensor.read()
                        setup.sample(time.monotonic(), pad.read(), a, g)
                        n = int(setup.progress * 30)
                        print(f"\r[{'='*n}{'.'*(30-n)}]   XYZ degrees " +
                              " ".join(f"{x:+6.1f}" for x in setup.angles), end="", flush=True)
                        time.sleep(.015)
                    print("  OK")
                break
            except ValueError as exc:
                print("\nRetry from start.", exc)
        print(summary(setup.result))
        if input("Type SAVE to use these values in main.py: ").strip() == "SAVE":
            save_profile(setup.result)
            print("Saved pit.json. Verify both directions with main.py --dry-run.")
    finally:
        sensor.bus.close()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
