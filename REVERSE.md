# Optional reverse for BLHeli

This Pi driver generates **50 Hz conventional servo PWM**. DShot and OneShot labels alone do not establish PWM support or reversible operation. Bidirectional DShot telemetry is separate from reversible motor direction. See the [BLHeli_S manual](https://www.buzzardmodels.com/assets/images/Receivers/MXUSB-PG02/BLHeli_S-manual-SiLabs-Rev16x.pdf).

## Motor-free check

With ESC power disconnected and the Pi powered separately, stop the service and run

```bash
sudo systemctl stop f1car
python3 main.py --dry-run --no-imu --reverse
```

With R2 and L2 released and the stick centred, hold L1 for over one second. Keep holding L1 and ease in R2. Look for **track=reverse** and negative L and R percentages. Releasing L1 cuts drive immediately. Release R2 and centre the controls for over one second to rearm forward. L2 always requests zero. The one-second delay cannot detect actual motion. Wait until the wheels stop before changing direction. Reverse is capped at 15% of reverse command range and uses manual steering without gyro correction or learning.

## Hardware setup

Keep the ESC supply disconnected while changing the Pi settings. Disable any old autostart service. Check the exact firmware and read back both ESC configurations with a compatible configurator. Both units must accept conventional 50 Hz PWM, use centred bidirectional motor direction and share verified endpoints. If either unit is unidirectional, uses a brake sequence, or only accepts digital signals, do not use this mode.

Only after confirming these conditions, edit esc_profile.py and replace None with the verified tuple of low, neutral and high pulse widths in microseconds. Never guess neutral. These settings must match the installed ESCs even when --reverse is absent. An old driver or mismatched profile could send reverse instead of stop or forward instead of neutral. Keep the profile across updates and recheck it before powering the ESCs. The included service does not enable reverse.

With the car secured, wheels raised, no propellers and an independent power cutoff, start the verified driver with ESC power off. Confirm the correct neutral signal on both outputs before connecting ESC power. Check arming, each direction and L2 at low command before any ground test. Stop immediately on any unexpected motion.

```bash
sudo python3 main.py --no-imu --reverse
```

Omit --reverse to forbid negative output. Omit --no-imu only with a working gyro and saved calibration. Never run an old copy of the software with centred ESCs.
