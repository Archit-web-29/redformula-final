#!/usr/bin/env python3
"""Repeatable mixer timing and simulated pull tests. No I2C, evdev or PWM."""
import math
import time

import config as cfg
from control import CarController


def trial(level, strength, passes=4):
    """Simple illustrative lag model matching the repository's gyro simulation."""
    car = CarController(cfg)
    car.change_level(level)
    results = []
    for run in range(passes):
        car.update(0, 0, 0, True, 0, True, .01, 0)
        yaw = angle = peak = 0.
        for i in range(400):
            reading = yaw + .25 * math.sin(2*i)
            out = car.update(0, 1, 0, True, reading, True, .01, i*.01)
            if i % 2 == 0:
                imbalance = strength * out.motor_right - out.motor_left
            yaw += .1 * (250 * imbalance - yaw)
            angle += yaw * .01
            peak = max(peak, abs(angle))
        results.append((peak, angle, car.alignment.offsets[level]))
        car.update(0, 0, 1, True, 0, True, .01, 4.)
    return results


def benchmark(n=50000):
    c = CarController(cfg)
    c.update(0, 0, 0, True, 0, True, .01, 0)
    durations = []
    for i in range(n):
        rate = 2 * math.sin(.025*i)
        start = time.perf_counter_ns()
        c.update(0, .7, 0, True, rate, True, .01, i*.01)
        durations.append((time.perf_counter_ns() - start)/1000)
    durations.sort()
    print(f"{n:,} controller updates, microseconds per update")
    print(f"Median {durations[n//2]:.1f}   p99 {durations[int(n*.99)]:.1f}   max {durations[-1]:.1f}")
    print("This excludes scheduling, Bluetooth, sensors, PWM and mechanical response.")


if __name__ == "__main__":
    print("SIMULATION ONLY    Signed heading in degrees. Negative is right.")
    print("Preset  R strength  Peak |angle|  End #1    End #4     Trim #4")
    for level in range(3):
        for strength in (.95, .98, 1., 1.02, 1.05):
            runs = trial(level, strength)
            print(f"{level+1:4d}    {strength:8.0%}    {runs[0][0]:9.3f}   "
                  f"{runs[0][1]:+7.3f}   {runs[-1][1]:+7.3f}   {runs[-1][2]:+8.2%}")
    benchmark()
