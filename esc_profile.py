"""Persistent hardware setup, independent of the driver's --reverse permission."""

# Leave None for conventional forward-only PWM. Only after verifying BOTH
# ESCs use centred bidirectional PWM, enter their common (low, neutral, high)
# in microseconds. Example ONLY if verified: (1000, 1500, 2000).
BIDIRECTIONAL_PWM = None


def endpoints(cfg):
    if BIDIRECTIONAL_PWM is None:
        return None, cfg.ESC_MIN_US, cfg.ESC_MAX_US
    low, zero, high = BIDIRECTIONAL_PWM
    if (not all(type(x) is int for x in (low, zero, high))
            or not 900 <= low < zero < high <= 2100
            or min(zero-low, high-zero) < 200 or not 1300 <= zero <= 1700
            or cfg.PWM_FREQUENCY_HZ != 50):
        raise ValueError("Check both ESCs' 50 Hz PWM endpoints in esc_profile.py")
    return low, zero, high
