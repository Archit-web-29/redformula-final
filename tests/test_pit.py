"""Pi-free regression tests for calibration, mixed outputs and stop behaviour."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import config as cfg
from esc_profile import endpoints
from actuators import FrontDrive, motor_to_us
from control import CarController, centered_stick
from drive_lock import exclusive
import main
from pit_setup import check_profile, load_profile, save_profile, Setup, vertical
from runtime import GyroStream
from test_motor import burst, pair

REST = (.085, 0, 0, True, [])


def capture(setup, axis=2, up=1, turn=0, pad=REST):
    accel = [up if j == axis else 0 for j in range(3)]
    setup.begin(0)
    for i in range(1, 352):
        rates = [turn * up if j == axis and 40 < i <= 240 else 0 for j in range(3)]
        setup.sample(i/100, pad, accel, rates)
        if not setup.active:
            return
    raise AssertionError("Capture did not finish")


class PitTests(unittest.TestCase):
    def test_all_six_mounts_and_profile_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "pit.json"
            for axis in range(3):
                for sign in (-1, 1):
                    test = Setup()
                    for rate in (0, 30, -30):
                        capture(test, axis, sign, rate)
                    save_profile(test.result, path)
                    data = SimpleNamespace()
                    load_profile(data, path)
                    self.assertEqual((data.YAW_AXIS, data.YAW_SIGN, data.STICK_CENTER),
                                     (axis, sign, .085))

    def test_wrong_direction_or_insufficient_rotation(self):
        for degrees in (-30, 5, 0, 100):
            test = Setup()
            capture(test)
            with self.assertRaises(ValueError):
                capture(test, turn=degrees)
            self.assertIsNone(test.result)

    def test_wrong_return(self):
        for rate in (-16, 30):
            test = Setup()
            capture(test)
            capture(test, turn=30)
            with self.assertRaises(ValueError):
                capture(test, turn=rate)

    def test_reject_unstable_center_input_and_timing(self):
        for pad in ((.16,0,0,True,[]), (0,.2,0,True,[]), (0,0,.2,True,[]),
                    (0,0,0,False,[])):
            with self.assertRaises(ValueError):
                capture(Setup(), pad=pad)
        test = Setup()
        test.begin(0)
        with self.assertRaises(ValueError):
            test.sample(.13, REST, (0,0,1), (0,0,0))
        test = Setup()
        test.begin(0)
        with self.assertRaises(ValueError):
            for i in range(1, 151):
                test.sample(i*.01, REST if i%2 else (0,0,0,True,[]), (0,0,1), (0,0,0))

    def test_bad_gravity_and_bad_profile(self):
        for v in ((0,0,0), (.7,0,.7), (0,0,2)):
            with self.assertRaises(ValueError):
                vertical(v)
        for bad in (dict(axis=True), dict(sign=0), dict(center=float("nan")),
                    dict(center=.19), dict(version=2)):
            data = dict(axis=2,sign=1,center=0,version=1)
            data.update(bad)
            with self.assertRaises(ValueError):
                check_profile(data)

    def test_neutral_calibration_preserves_full_lock(self):
        for bias in (.085, -.13):
            self.assertEqual(centered_stick(bias, bias), 0)
            for end in (-1, 1):
                self.assertEqual(centered_stick(end, bias), end)
            with patch.object(cfg, "STICK_CENTER", bias):
                c = CarController(cfg)
                c.update(bias, 0, 0, True, 0, True, .01, 0)
                for i in range(40):
                    out = c.update(bias, .5, 0, True, -6, True, .01, i*.01)
                self.assertEqual(out.tracking, "hold")
                self.assertGreater(out.motor_right, out.motor_left)

    def test_off_center_cannot_arm(self):
        c = CarController(cfg)
        for stick, trigger in ((.1, 0), (0, 1)):
            self.assertTrue(c.update(stick, trigger, 0, True, 0, True, .01, 0).inhibited)
        self.assertFalse(c.update(0, 0, 0, True, 0, True, .01, 0).inhibited)

    def test_deadband_cannot_start_one_wheel_straight(self):
        for key in ("left", "right"):
            c = CarController(cfg)
            for _ in range(10):
                c.adjust_trim(key)
            c.update(0, 0, 0, True, 0, True, .01, 0)
            for i in range(1, 41):
                out = c.update(0, .04+i*.005, 0, True, 0, True, .01, i*.01)
                l, r = (motor_to_us(cmd, cfg) for cmd in (out.motor_left, out.motor_right))
                self.assertEqual(l == endpoints(cfg)[1], r == endpoints(cfg)[1])
            self.assertGreater(min(l, r), endpoints(cfg)[1])

    def test_motor_burst_cap_side_and_cleanup(self):
        self.assertEqual(pair("l", 4), (.04,0))
        self.assertEqual(pair("r", 10), (0,.1))
        self.assertEqual(pair("b", 8), (.08,.08))
        for key, pct in (("b", 11), ("l", 0), ("x", 8), ("l", float("nan"))):
            with self.assertRaises(ValueError):
                pair(key, pct)
        drive = Mock()
        drive.stop.return_value = []
        with patch("test_motor.time.sleep", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                burst(drive, "r", 8)
        drive.write.assert_called_once_with(0, .08)
        drive.stop.assert_called_once()

    def test_esc_failure_attempts_both_stops(self):
        drive = FrontDrive.__new__(FrontDrive)
        drive.cfg = cfg
        left, right = drive.escs = [Mock(), Mock()]
        left.set_pulse_us.side_effect = [OSError, None]
        with self.assertRaises(OSError):
            drive.write(.1, .2)
        for esc in (left, right):
            esc.set_pulse_us.assert_called_with(endpoints(cfg)[1])

    def test_drive_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"lock"
            with exclusive(path), self.assertRaises(SystemExit):
                with exclusive(path):
                    self.fail("two writers")
            with exclusive(path):
                pass

    def test_stale_gyro(self):
        stream = GyroStream.__new__(GyroStream)
        stream.latest = None
        self.assertEqual(stream.read(), (0, False))
        stream.latest = (1., -6.)
        with patch("runtime.time.monotonic", side_effect=[1.01, 1.041]):
            self.assertEqual(stream.read(), (-6., True))
            self.assertEqual(stream.read(), (0, False))

    def test_missing_profile_blocks_live_before_pwm(self):
        with patch.dict(sys.modules, {"controller": Mock()}), patch.object(main, "FrontDrive") as drive, \
                patch.object(main, "load_profile", side_effect=FileNotFoundError):
            with self.assertRaises(SystemExit):
                main.run(SimpleNamespace(dry_run=False, no_imu=False))
            drive.assert_not_called()

    def test_stale_stream_stops_and_requires_rearm(self):
        pad, sensor, stream, drive = Mock(), Mock(), Mock(), Mock()
        pad.read.side_effect = [(0,t,0,True,[]) for t in (0,1,1,1,1,0,1,1)] + [KeyboardInterrupt()]
        stream.read.side_effect = [(0,True)]*3 + [(0,False)] + [(0,True)]*4
        sensor.read.return_value = ((0,0,1), (0,0,0))
        drive.stop.return_value = []
        fake = SimpleNamespace(DualSense=lambda c:pad)
        with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, {"controller": fake}))
            stack.enter_context(patch.object(main, "TRIM_FILE", Path(d)/"trim"))
            stack.enter_context(patch.object(main, "load_profile", return_value=dict(
                version=1,axis=2,sign=1,center=0)))
            stack.enter_context(patch.object(main, "FrontDrive", return_value=drive))
            stack.enter_context(patch.object(main, "MPU6050", return_value=sensor))
            stack.enter_context(patch.object(main, "GyroStream", return_value=stream))
            stack.enter_context(patch.object(cfg, "ESC_ARM_SECONDS", 0))
            stack.enter_context(patch.object(main.signal, "signal"))
            stack.enter_context(patch.object(main.time, "sleep"))
            stack.enter_context(patch.object(main.time, "perf_counter",
                side_effect=[0.] + [t*.01-.0001 for t in range(1, 10) for _ in range(2)]))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            main.run(SimpleNamespace(dry_run=False,no_imu=False))
        calls = [x.args for x in drive.write.call_args_list]
        self.assertGreater(min(calls[2]),0)
        self.assertEqual(calls[3:6],[(0,0)]*3)
        self.assertGreater(min(calls[-1]),0)
        drive.stop.assert_called_once()
        stream.close.assert_called_once()
