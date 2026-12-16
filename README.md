# RedFormula | Raspberry Pi 5 rear-wheel drive

**[Motor dashboard](DASHBOARD.md)** · **[Optional reverse and ESC setup](REVERSE.md)** · **[Start with the race-day checklist](START_HERE.md)** · [Control equations](CALCULATIONS.md)

This rear-wheel-drive version adapts [redformula-updated at 0941452](https://github.com/skynimi/redformula-updated/tree/09414526050eba26f730f1d9e39050b751edada1). The visual tool follows the interactive approach of [gyro-test](https://github.com/skynimi/gyro-test/tree/82c8ac3b45f2cdfcc9ae29c2e0e0c97d0986fbad). The two rear motors steer by differential thrust. The front wheels are assumed passive. No steering servo is driven. The driver defaults to forward-only PWM and has no wheel-speed or position feedback.

## Moving the drive to the rear

Connect the left rear ESC to GPIO12 and the right rear ESC to GPIO18, viewed from behind. Check that each wheel propels the vehicle forward independently before ground testing. A right turn still calls for more left drive. Moving the axle does not invert the steering or gyro sign.

The previous race_trim.json stays untouched. Rear tuning starts from config.py and saves separately to rear_trim.json. Check global motor multipliers for old corrections. Recheck reverse, trim and gyro calibration with the chassis secured before use.

## What could make the car pull right?

In an upstream replay, a resting stick reading of +0.085 crossed the ±0.06 deadzone. With half R2 in green and measured yaw of −6°/s, the driver selected steering, shut off assistance and commanded **11.59% left, 11.23% right**. That reinforces a right turn. This is a reproducible input case. Measurements from the team's car are still needed to identify the cause.

* The new setup records the resting stick offset and rescales each half of its travel. Both full-lock endpoints remain available. A stick outside the corrected deadzone prevents arming. Intentional turns override heading hold.
* A reversed yaw sign can make the gyro reinforce a turn. The wizard checks both rotations against the dominant gravity axis, including upside-down mounts. A live assisted start requires a saved profile and rechecks the mount during stationary calibration.
* The old right-side multiplier could latch at +10% after two qualifying samples. Its presence prevented steady trim learning. It could overcorrect a small pull. Continuous symmetric PID now handles both directions. The new gains were tuned in the included simulation. Field tuning may still be needed.
* Trim transfers gradually from the integral term, up to two percentage points per second after 0.5 seconds of steady command. Stored trim is limited to ±10% per preset. The driver saves `rear_trim.json` at zero drive and ignores the old `alignment.json`. The same correction is removed from the live assist as it transfers. With the stick centred, both commands drop to minimum if either falls below the software deadband. Real ESC startup thresholds may differ.
* The desktop tool previews a fresh green preset without saved trim or learning. Use `main.py --dry-run` to preview the actual stored settings. A verified stick centre and gyro direction cannot compensate for swapped motor channels.

## Interpreting the tests

`python3 test_logic.py` runs the hardware-free regression suite. `python3 timing.py` simulates four 4-second passes per case and measures controller computation on the machine running it. Its yaw model uses a first-order response, 100 Hz control, 50 Hz command sampling and small sinusoidal sensor noise. It omits traction, physical motor startup, battery sag, lateral position and track geometry.

The same replay was run against the original and revised controllers. Signed final heading is in degrees. Negative means right. Each row starts with no stored trim and retains learning between passes.

| Preset | Simulated right strength | Original pass 1 | Revised pass 1 | Original pass 4 | Revised pass 4 |
|---|---:|---:|---:|---:|---:|
| Green | 98% | +1.154 | −0.097 | +1.154 | −0.001 |
| Green | 95% | −0.099 | −0.244 | −0.099 | −0.002 |
| Orange | 98% | −1.576 | −0.162 | −1.506 | −0.005 |
| Red | 95% | +0.059 | −0.429 | +0.059 | −0.007 |
| Red | 105% | +2.267 | +0.410 | +0.313 | +0.009 |

The original boost happened to fit a 5% weak right motor well in these first passes. The new controller can take longer on the first pass and improves with stored trim. These are illustrative model results. A small final heading error does not establish a straight path.

## Controls and timing

R2 accelerates. L2 sets minimum. Circle raises the preset, Square lowers it. Green, orange and red cap the commands at approximately 23.8%, 47.6% and 100%. No RPM sensor is present. D-pad Left reduces left, Right reduces right, Up enables automatic trim, Down clears the active preset and enables learning. Manual trim retains gyro assistance.

The 100 Hz loop targets 10 ms. Output PWM remains at 50 Hz, one frame every 20 ms. `peak_dt` is the largest control interval in the latest reporting window. Bluetooth, OS scheduling, PWM and physical response all affect latency. Slow terminal output and lightbar changes use a bounded queue. An I²C worker publishes only its latest sample. With gyro enabled, a sample older than 40 ms produces STALE-IMU and zero drive. Restore the sensor and return controls to neutral. For isolated diagnosis, `sudo python3 main.py --dry-run --no-imu` previews unassisted operation. Omitting --dry-run permits actual unassisted driving even without a profile.

Detected pad loss and invalid inputs cut drive. A single loop gap over 100 ms but under 200 ms triggers the upstream proportional slowdown over 0.6 seconds including the gap. **INHIBITED can still mean powered during that ramp.** L2, another overrun or a gap of at least 200 ms cancels it to zero. Re-centre the stick and release both triggers after a fault. A frozen device, radio link or process may escape software detection. A physical cutoff and independent hardware watchdog provide protection outside the Python driver.

## If the car still pulls

| Observation | Check |
|---|---|
| No pad or no steering | Pair the controller, inspect `sudo python3 test_controller.py` and compare the Linux name and axes with config.py. |
| Resting stick selects steering | Re-centre the pad and repeat setup. Unstable neutral or offsets over 15% require controller inspection. |
| Yaw is wrong or absent | Stop. Check I²C bus 1, address 0x68 and the rigid mount. Repeat setup and run `sudo python3 test_imu.py`. |
| Correct preview, wrong powered direction | Confirm L/R independently with test_motor.py. Stop before changing anything. |
| Same-side pull despite correct commands | Compare wheel startup, grip and rolling resistance. Use one D-pad step at a time. If trim saturates, stop and investigate the drivetrain. |
| Alternating left/right corrections | Stop. Check mount vibration, old trim and command timing. Re-test gently in green. Avoid increasing gains before an event. |
| STALE-IMU or recurring long intervals | Stop and check I²C, power, CPU load and other processes accessing devices. Avoid running the GUI alongside main.py. |

## Installation and recovery

The existing signal mapping is left GPIO12 (physical 32, PWM0 channel 0) and right GPIO18 (physical 12, PWM0 channel 2). See the [RP1 function table](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf#page=16) and [MPU-6050 axes](https://ieee-sensors.org/wp-content/uploads/2018/05/MPU-6000-Datasheet1.pdf#page=40). Preserve working hardware configuration. For a fresh Pi only, review the bundled setup_pwm.sh before running it. It modifies the boot configuration. Enable I²C through raspi-config and reboot after setup.

A process lock prevents simultaneous live use by this version's driver and bench tester. It cannot lock out older drivers. Stop the old f1car service before any test and recheck after reboot. Keep the old installation unchanged for rollback. The ZIP does not run installation scripts or change autostart. Only after successful manual trials, `sudo python3 setup_autostart.py` can point the service at this folder for the next boot. Keep this directory in place. To revert, disconnect ESC power, stop the new driver and restore the previous service configuration and project. Never run both copies.

The former full-throttle endpoint calibration utility is excluded. No endpoint change is needed for this software fix. Use the exact ESC manufacturer's instructions if endpoints actually require service. The motor menu only sends bounded test commands. It cannot measure RPM.
