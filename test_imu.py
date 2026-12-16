#!/usr/bin/env python3
"""Use pit_setup.py first. Check positive yaw on left turns and negative on right."""
import time
import config as cfg
from imu import MPU6050
from pit_setup import load_profile, summary


def main():
    print(summary(load_profile(cfg)))
    imu = MPU6050(cfg.I2C_BUS, cfg.IMU_ADDRESS)
    print("Calibrating, keep still...")
    print("bias:", [round(b, 2) for b in imu.calibrate(cfg.GYRO_CAL_SECONDS)])
    heading, last = 0.0, time.perf_counter()
    try:
        while True:
            a, g = imu.read()
            now = time.perf_counter()
            yaw = g[cfg.YAW_AXIS] * cfg.YAW_SIGN
            heading += yaw * (now - last)
            last = now
            print(f"\rgyro x={g[0]:+7.1f} y={g[1]:+7.1f} z={g[2]:+7.1f} deg/s | "
                  f"yaw={yaw:+7.1f}  heading={heading:+7.1f} deg | accel z={a[2]:+.2f} g ",
                  end="", flush=True)
            time.sleep(0.02)
    except KeyboardInterrupt:
        print()
    finally:
        imu.bus.close()


if __name__ == "__main__":
    main()
