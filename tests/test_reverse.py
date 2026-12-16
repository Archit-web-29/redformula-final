import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import config
import main
import esc_profile
from actuators import FrontDrive, motor_to_us
from control import CarController
from reverse import Direction


class ReverseTests(unittest.TestCase):
    def setUp(self):
        self.car = CarController(config)
        self.direction = Direction()

    def tick(self, held=True, throttle=0, brake=0, online=True, dt=.01, stick=0):
        return self.direction.update(self.car, held, stick, throttle, brake, online, 10, True, dt, 1.)

    def backing(self):
        for _ in range(105):
            self.tick()
        for _ in range(60):
            out = self.tick(throttle=1)
        self.assertEqual((out.motor_left, out.motor_right), (-.15, -.15))
        self.assertEqual(out.assist, 0)

    def test_release_while_driving(self):
        self.backing()
        for _ in range(150):
            self.assertTrue(self.tick(False, 1).inhibited)
        for _ in range(110):
            self.tick(False)
        for _ in range(10):
            out = self.tick(False, 1)
        self.assertGreater(out.motor_left, 0)
        self.assertTrue(self.tick(True, 1).inhibited)

    def test_stop_overrides(self):
        for event in (dict(brake=1),dict(online=False),dict(dt=.15),dict(stick=float("nan"))):
            self.backing()
            out = self.tick(throttle=1, **event)
            self.assertEqual((out.motor_left,out.motor_right),(0,0))
            self.assertTrue(self.tick(throttle=1).inhibited)

    def test_reverse_steer_and_release(self):
        self.backing()
        turn = self.tick(throttle=1,stick=1)
        self.assertLess(turn.motor_right, turn.motor_left)
        self.assertEqual(self.tick().speed_cmd, 0)

    @patch.object(esc_profile, "BIDIRECTIONAL_PWM", None)
    def test_unverified_blocks_before_pwm(self):
        with patch.object(main, "FrontDrive") as drive, self.assertRaises(SystemExit):
            main.run(SimpleNamespace(reverse=True, dry_run=False))
        drive.assert_not_called()
        self.assertEqual(motor_to_us(-1, config, allow_reverse=True),config.ESC_MIN_US)

    @patch.object(esc_profile, "BIDIRECTIONAL_PWM", (1000,1500,2000))
    def test_neutral_without_permission_and_signed_pulses(self):
        self.assertEqual(motor_to_us(-1, config),1500)
        self.assertEqual(motor_to_us(-1, config, allow_reverse=True),1425)
        self.assertEqual(motor_to_us(.5, config),1750)
        self.assertEqual(motor_to_us(0, config),1500)

    @patch.object(esc_profile, "BIDIRECTIONAL_PWM", (1000,1500,2000))
    def test_both_escs_start_and_stop_at_center(self):
        escs = [Mock(), Mock()]
        with patch("actuators.find_chip",return_value="mock"), patch("actuators.PWMChannel",side_effect=escs):
            drive = FrontDrive(config, allow_reverse=True)
            drive.write(-.1,-.1)
            drive.stop()
        for esc in escs:
            self.assertEqual([x.args[0] for x in esc.set_pulse_us.call_args_list],[1500,1450,1500])

    def test_no_abbreviations(self):
        with patch("sys.argv",["main.py","--rev"]),patch("sys.stderr"), self.assertRaises(SystemExit) as exc:
            main.main()
        self.assertEqual(exc.exception.code,2)
