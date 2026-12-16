# Motor desk

Open dashboard.html directly on a laptop for a standalone simulator. It cannot control hardware. Adjust gain and bias, press Apply to demo and move the simulated base command and steering sliders.

## Direct connection on a trusted private hotspot

With ESC power disconnected, use an existing IPv4 SSH session on the Pi.

```bash
cd ~/redformula-final
sudo systemctl stop f1car.service
PI_IP=$(echo "$SSH_CONNECTION" | cut -d ' ' -f 3)
echo "$PI_IP"
sudo python3 main.py --no-imu --dry-run --dashboard-ip "$PI_IP"
```

Open the complete printed [DASHBOARD] URL in Safari or Chrome on the same hotspot. Include the # and random key. Each restart changes the key. Keep it private. This is plain HTTP and the token is visible in the Pi terminal. Use the SSH tunnel below on shared networks or if the hotspot isolates devices. The address must be assigned to the Pi on a private IPv4 network. No wildcard bind is allowed. To save real settings after preview, stop the preview, keep motor power off and omit --dry-run. The same zero-drive restrictions apply.

## Connect the Pi to a Mac via SSH forwarding

Keep ESC power disconnected during setup. On the Mac, open Terminal and connect using the Pi's current address.

```bash
ssh -L 8765:127.0.0.1:8765 pi@192.168.43.222
```

In the same terminal on the Pi, stop autostart before using a manual session.

```bash
cd ~/redformula-final
sudo systemctl stop f1car.service
git pull --ff-only
python3 test_logic.py
sudo python3 main.py --dashboard --no-imu --dry-run
```

On the Mac visit [Motor desk](http://127.0.0.1:8765/). Keep SSH open. No XQuartz, internet connection or third-party dashboard library is required. In loopback mode the local server trusts users of the Pi and the forwarded Mac port. Use trusted machines only. Do not expose port 8765 on the network.

## Tune

* Use the DualSense as usual. Circle and Square change the active preset. Differential gain controls steering strength on all three presets. Start at 60%. A higher gain produces a larger split for the same stick input.
* For a right pull, move motor bias left by 1 percentage point. This reduces left drive. For a left pull, move right. The active preset uses your configured TRIM_LIMIT up to 50%. This dashboard uses 1-point adjustments independent of the D-pad step. A fresh clone has a 10% default limit.
* Wait for the wheels to stop, centre the stick and release both triggers. The driver checks zero commands again before applying. There is no wheel-speed sensor. Applying sets manual bias for the current preset. D-pad Up resumes learning with a working IMU. Revert discards unsent edits. Zero bias stages zero for the active preset.
* Preview changes stay in memory. For persistent tuning stop the preview using Ctrl+C. With motor power still off, start the real driver using the following command. This opens PWM. The controller can move the car if powered.

```bash
sudo python3 main.py --dashboard --no-imu
```

Refresh the page, set the sliders and select Save to Pi. Saved gain and bias live in rear_trim.json and load even without the dashboard flag. The former front-drive settings in race_trim.json are ignored. Follow START_HERE.md for raised-wheel tests. For optional reverse follow REVERSE.md first. The dashboard never authorizes reverse.

The chart shows signed commands over the last 20 seconds. CSV exports the most recent 3,600 samples from this browser session. The browser samples below the control loop rate. Calculated pulse widths and duties do not measure ESC response, actual RPM, torque, current, voltage or temperature. A stale page freezes its last values. Closing the page does not stop the driver. Use L2 for zero drive and keep a physical cutoff accessible.
