"""Two front ESC outputs. No steering-servo channel is opened or written."""
import math
from esc_profile import endpoints
from pwm import PWMChannel, find_chip


def motor_to_us(command, cfg, *, allow_reverse=False):
    low, zero, high = endpoints(cfg)
    if not math.isfinite(command) or abs(command) < cfg.ESC_START_DEADBAND:
        return zero
    if command < 0:
        if not allow_reverse or low is None:
            return zero
        return zero - min(-command, .15) * (zero - low)
    return zero + min(command, 1.) * (high - zero)


class FrontDrive:
    def __init__(self, cfg, *, allow_reverse=False):
        self.allow_reverse = allow_reverse
        low, zero, _ = endpoints(cfg)
        if allow_reverse and low is None:
            raise ValueError("Reverse needs verified bidirectional PWM")
        self.cfg = cfg
        self.escs = []
        chip = find_chip(cfg.PWM_CHIP)
        print(f"[PWM] using {chip}")
        try:
            for channel in (cfg.ESC_LEFT_CHANNEL, cfg.ESC_RIGHT_CHANNEL):
                esc = PWMChannel(chip, channel, cfg.PWM_FREQUENCY_HZ)
                self.escs.append(esc)
                esc.set_pulse_us(zero)
        except BaseException:
            self.stop()
            raise

    def write(self, left, right):
        try:
            for esc, command in zip(self.escs, (left, right)):
                esc.set_pulse_us(motor_to_us(command, self.cfg, allow_reverse=getattr(self, "allow_reverse", False)))
        except BaseException:
            self.stop()
            raise

    def stop(self):
        """Attempt BOTH outputs even if one write fails. Return any errors."""
        errors = []
        for esc in self.escs:
            try:
                esc.set_pulse_us(endpoints(self.cfg)[1])
            except Exception as exc:
                errors.append(exc)
                print(f"[STOP] ESC write failed: {exc}")
        return errors
