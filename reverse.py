"""Opt-in L1 direction selector. R2 sets magnitude and L2 always stops."""
import math
from control import Outputs, centered_stick, deadzone, expo, mix_differential


class Direction:
    def __init__(self):
        self.back = False
        self.waiting = True
        self.elapsed = self.power = 0.0

    def update(self, car, held, steer, throttle, brake, connected, yaw, imu_ok, dt, now):
        c = car.c
        fault = (not connected or not 0 < dt <= c.MAX_LOOP_DT_S
                 or not all(map(math.isfinite, (steer, throttle, brake, now))))
        stopping = brake > c.TRIGGER_DEADZONE
        if held != self.back or fault or stopping:
            self.back = held
            self.waiting = True
            self.elapsed = self.power = 0.0
            car.needs_neutral = True
            car._stop()
            return Outputs(inhibited=True, braking=stopping, tracking="interlock")
        stick = centered_stick(steer, c.STICK_CENTER)
        if self.waiting:
            if throttle <= c.TRIGGER_DEADZONE and abs(stick) <= c.STICK_DEADZONE:
                self.elapsed += dt
            else:
                self.elapsed = 0.
            if self.elapsed < 1.0:
                return Outputs(inhibited=True, tracking="interlock")
            self.waiting = False
            car.needs_neutral = False
        if not held:
            return car.update(steer, throttle, brake, connected, yaw, imu_ok, dt, now)

        # Never carry forward throttle, learning or heading hold into reverse.
        cap = min(.15, car.max_cmd())
        target = cap * deadzone(max(0., min(throttle, 1.)), c.TRIGGER_DEADZONE)
        self.power = min(target, self.power + .4 * dt)
        turn = expo(deadzone(stick, c.STICK_DEADZONE), c.STEER_EXPO)
        trim = car.alignment.offsets[car.level]
        # Right stick turns the nose right, so right wheel backs up faster.
        left, right = mix_differential(self.power, -turn, c.DIFFERENTIAL_GAIN, cap,
            c.LEFT_MOTOR_TRIM * (1 + min(0., trim)),
            c.RIGHT_MOTOR_TRIM * (1 - max(0., trim)))
        if not turn and min(left, right) < c.ESC_START_DEADBAND:
            left = right = 0.
        return Outputs(motor_left=-left, motor_right=-right, speed_cmd=-self.power,
                       steer=turn, tracking="reverse")
