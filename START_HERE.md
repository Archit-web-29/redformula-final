# RedFormula | Straight-line setup

**Keep ESC power disconnected for steps 1–3.** Use the current Raspberry Pi 5, controller and MPU-6050. Keep the original installation intact. Use a fresh folder and stop any older copy of the driver, including autostart. On a shared power supply, arrange independent Pi power for motor-free tests.

## 1   Prepare the Pi

Copy the ZIP to the Pi's home directory. If the old service is installed, stop it with `sudo systemctl stop f1car`. It may restart after reboot. Check before each test.

```bash
cd ~
unzip RedFormula_Race_Fix.zip
cd RedFormula
python3 test_logic.py
sudo python3 check_pwm.py
```

Already running the old program? Keep the working overlay and pairing. Only install missing packages, using `sudo apt install python3-evdev python3-smbus python3-pygame`. Pygame is optional for SSH. Check any team-specific pin, pulse and controller settings against the supplied `config.py`. Do not copy over old trims.

## 2   Measure the car and gamepad

**Desktop** — From the Pi desktop terminal run `python3 pit.py`. The user needs I²C and input device access. If the display or permissions fail, use the SSH method below. To preview without equipment use `python3 pit.py --demo` and click Start three times. Demo values cannot be saved.

**SSH or headless Pi** — Run `sudo python3 pit_setup.py`. Same measurements, text interface. Neither method drives motors.

1. Connect the DualSense. Keep the chassis level and motionless at startup. Let go of the stick and both triggers. Start the neutral capture.
2. Start the left capture. Looking down, rotate the whole chassis about 60° anticlockwise over two seconds. Hold it there until the capture ends.
3. Start the right capture. Return clockwise to the original heading and hold. Each turn has a 3.5-second window.
4. Press **S** on the desktop or type **SAVE** in the terminal. Exit the tool. The file `pit.json` supplies yaw axis, sign and stick centre to the driver. Repeat after changing the pad or remounting the gyro.

## 3   Verify direction with motor power off

```bash
sudo python3 main.py --dry-run
```

Keep still during gyro zeroing. Release both triggers and centre the stick. With fresh trims, hold R2 halfway in green. Confirm `track=hold` and approximately equal L/R while still. Start each check from rest by pressing L2 and releasing R2, then releasing L2. Use a gentle turn.

| Action | Expected at the start of the turn |
|---|---|
| Rotate the chassis right by hand | Negative yaw, negative assist, **R greater than L** |
| Rotate the chassis left by hand | Positive yaw, positive assist, **L greater than R** |
| Move stick right | Steering mode, assist zero, L greater than R |
| Press L2 or disconnect pad | Both outputs zero |

**Stop if these checks fail.** See README.md. Quit with Ctrl+C. Preview never opens PWM or saves trim.

## 4   Verify motor sides

Secure the chassis with **all wheels clear**, remove any propellers, keep people clear and have a physical power cutoff within reach. Stop all drivers. Start with motor power off.

```bash
python3 test_motor.py
sudo python3 test_motor.py --live
```

First command is a menu preview. Quit it with Q. The second asks for LIFTED, sends minimum and prompts for ESC power. Test **L**, then **R**, then **B**. Each GO requests one 0.65-second burst starting at 4%. Use + or - to adjust by 1% within 2–10%. Wait for the wheels to stop. L must operate the car's left front only, R its right front only, both forward when viewed from behind. If either fails, stutters, or starts much later, cut power and investigate before driving. Q exits. Disconnect motor power.

## 5   First run

Run `sudo python3 main.py` with the car still and secured. Confirm minimum drive, connect ESC power, wait for arming and verify stop controls with wheels raised. Never handle the car while live. Isolate motor power before moving it. Use a clear test lane, a spotter and the lowest green preset. Begin at light throttle. Make several short passes before increasing speed. Check for oscillation, drift and excess heat.

**L2 commands zero drive. The car can coast.** Release R2 before releasing L2. R2 release alone ramps down and can take four seconds from full command. Keep physical power isolation available. Ctrl+C requests zero on exit. Loss of the Pi or a frozen process can leave PWM active.

If a repeatable right pull remains, stop and tap **D-pad Left once** to reduce left drive by one percentage point. Test again. Use Right for a left pull. Each tap locks that preset's trim. Up resumes learning, Down resets that preset. Allow a second at zero for saving. Verify the same preset in both directions along the lane. Do not race if correction reverses, the car oscillates, or a stop test fails.
