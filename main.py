#!/usr/bin/env python3
"""Rear differential drive with PID heading hold and a motor-free preview."""
import argparse
import signal
from pathlib import Path
import time

import config as cfg
from actuators import RearDrive
from control import CarController, centered_stick
from pit_setup import load_profile, summary, vertical
from drive_lock import exclusive
from runtime import Display, GyroStream
from imu import MPU6050
from esc_profile import endpoints
from reverse import Direction

LEVEL_COLOURS = [(0, 255, 0), (255, 140, 0), (255, 0, 0)]
TRIM_FILE = Path(__file__).resolve().with_name("rear_trim.json")


def save_trim(car):
    try:
        car.alignment.save(TRIM_FILE)
    except OSError as exc:
        print(f"[TRIM] Could not save alignment: {exc}")


def _sigterm(*_):
    raise SystemExit(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--reverse", action="store_true", help="hold L1 for reverse with verified centred PWM")
    parser.add_argument("--no-imu", action="store_true", help="run without gyro assistance")
    parser.add_argument("--dry-run", action="store_true",
                        help="show live commands without opening PWM or saving trim")
    parser.add_argument("--dashboard", action="store_true", help="local dashboard on port 8765")
    parser.add_argument("--dashboard-ip", metavar="PI_IPV4",
                        help="enable local network dashboard on this Pi private IPv4 address")
    args = parser.parse_args()
    if args.dry_run:
        run(args)
    else:
        with exclusive():
            run(args)


def run(args):
    direction = Direction() if getattr(args, "reverse", False) else None
    if direction and endpoints(cfg)[0] is None:
        if not args.dry_run:
            raise SystemExit("Reverse locked. Verify centred PWM on BOTH ESCs and configure esc_profile.py first.")
        print("[PREVIEW] Reverse simulation only. No verified bidirectional ESC profile.")
    from controller import DualSense
    try:
        print("[SETUP]", summary(load_profile(cfg)))
    except FileNotFoundError:
        if not (args.no_imu or args.dry_run):
            raise SystemExit("No pit.json. Disconnect motor power and run pit_setup.py first.")
        print("[SETUP] No pit.json. Using unverified config defaults.")
    except (ValueError, OSError) as exc:
        raise SystemExit(f"Check pit.json and repeat pit_setup.py: {exc}")

    car = CarController(cfg)  # validate settings before touching hardware
    try:
        car.alignment.load(TRIM_FILE)
        cfg.DIFFERENTIAL_GAIN = car.alignment.gain
    except (ValueError, OSError) as exc:
        print(f"[TRIM] Using zero preset offsets: {exc}")
    signal.signal(signal.SIGTERM, _sigterm)
    signal.signal(signal.SIGHUP, _sigterm)
    print(f"=== RedFormula REAR differential drive | mass {cfg.CAR_MASS_KG:.2f} kg ===")
    drive = None if args.dry_run else RearDrive(cfg, allow_reverse=bool(direction))
    imu = stream = display = panel = None
    try:
        if args.dry_run:
            print("[PREVIEW] PWM outputs disabled. Trim changes will not be saved.")
        else:
            print(f"[ESC] arming at zero drive for at least {cfg.ESC_ARM_SECONDS}s...")
        arm_end = time.monotonic() + (0 if args.dry_run else cfg.ESC_ARM_SECONDS)
        if not args.no_imu:
            imu = MPU6050(cfg.I2C_BUS, cfg.IMU_ADDRESS)
            print("[IMU] calibrating - keep the car still and level...")
            imu.calibrate(cfg.GYRO_CAL_SECONDS)
            accel, _ = imu.read()
            if vertical(accel) != (cfg.YAW_AXIS, cfg.YAW_SIGN):
                raise SystemExit("IMU mount differs from setup. Check level and run pit_setup.py.")
            stream = GyroStream(imu, cfg)
        while time.monotonic() < arm_end:
            time.sleep(0.05)

        address = getattr(args, "dashboard_ip", None)
        if getattr(args, "dashboard", False) or address:
            from dashboard import Dashboard
            panel = Dashboard(args.dry_run, bool(direction), address=address)
        pad = DualSense(cfg)
        display = Display(pad)
        if direction:
            print("Hold L1 for reverse. Stop completely and centre controls for 1 s on each change.")
        print("R2 = drive, L2 = zero drive, left stick = differential steering")
        print("Circle/Square = estimated RPM preset (NOT a measured speed limit)")
        print("D-pad left/right = trim, up = resume learning, down = reset current trim")
        print("Centre stick and release BOTH triggers to enable drive after startup/reconnection/fault.")
        period = 1.0 / cfg.LOOP_HZ
        last = next_t = time.perf_counter()
        last_print, last_level, worst_dt = 0.0, -1, 0.0
        next_save = 0.0

        while True:
            now = time.perf_counter()
            dt, last = now - last, now
            worst_dt = max(worst_dt, dt)
            if direction:
                steer, throttle, brake, connected, presses, held = pad.read(with_direction=True)
            else:
                steer, throttle, brake, connected, presses = pad.read()
            if connected:
                for action in presses:
                    if isinstance(action, int):
                        car.change_level(action)
                    else:
                        car.adjust_trim(action)
                        display.post(f"[TRIM] preset {car.level + 1} {action}: "
                              f"{car.alignment.offsets[car.level]:+.1%}")
                if car.level != last_level:
                    last_level = car.level
                    display.post(f"[PRESET] Cap {car.max_cmd():.1%}",
                                 LEVEL_COLOURS[car.level % len(LEVEL_COLOURS)])
            else:
                last_level = -1

            yaw, imu_ok = stream.read() if stream else (0., False)
            stale = stream is not None and not imu_ok
            inputs = steer, throttle, brake, connected and not stale, yaw, imu_ok, dt, now
            out = direction.update(car, held, *inputs) if direction else car.update(*inputs)

            if drive is not None:
                drive.write(out.motor_left, out.motor_right)
                # Disk writes can block. Only save after sending zero to both ESCs.
                if not out.speed_cmd and car.alignment.dirty and now >= next_save:
                    save_trim(car)
                    next_save = now + 1.0

            if panel is not None:
                panel.tick(car, out, inputs, dt, now, stale,
                           lambda: car.alignment.save(TRIM_FILE))

            if now - last_print > 1.0 / cfg.STATUS_PRINT_HZ:
                last_print = now
                state = "INHIBITED" if out.inhibited else "ZERO-DRIVE" if out.braking else "DRIVE"
                if out.inhibited and (out.motor_left or out.motor_right):
                    state = "INHIBITED (ramping down)"
                mode = "manual" if car.alignment.manual[car.level] else "auto"
                if mode == "auto" and not (imu_ok and cfg.ASSIST_ENABLED and cfg.AUTO_TRIM_ENABLED):
                    mode = "fixed"
                if stale:
                    state = "STALE-IMU"
                stick = centered_stick(steer, cfg.STICK_CENTER)
                display.post(f"{'[PREVIEW] ' if args.dry_run else ''}{'PAD' if connected else 'NO-PAD'} {state:10s} "
                      f"base={out.speed_cmd:.2%} L={out.motor_left:.2%} R={out.motor_right:.2%} "
                      f"stick={stick:+.3f} track={out.tracking} peak_dt={worst_dt*1000:.1f}ms "
                      f"assist={out.assist:+.3f} yaw={yaw:+6.1f} "
                      f"heading={car.heading:+.2f} trim={car.alignment.offsets[car.level]:+.2%} {mode}")
                worst_dt = 0.0

            next_t += period
            delay = next_t - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            else:
                next_t = time.perf_counter()
    except KeyboardInterrupt:
        pass
    finally:
        errors = drive.stop() if drive is not None else []
        if panel is not None:
            panel.close()
        if stream is not None:
            stream.close()
        elif imu is not None:
            imu.bus.close()
        if display is not None:
            display.close()
        if errors:
            raise RuntimeError("Could not send zero drive to every ESC")
        if drive is not None:
            save_trim(car)
            print("Both rear ESCs commanded to zero drive. The car may still coast.")


if __name__ == "__main__":
    main()
