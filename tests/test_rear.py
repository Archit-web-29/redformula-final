import unittest
from unittest.mock import patch
import config
from actuators import RearDrive
from control import CarController
from main import TRIM_FILE
from physics import drive_yaw_moment
from pwm import CHANNEL_PINS


class RearDriveTests(unittest.TestCase):
    def test_rear_profile_is_separate(self):
        self.assertEqual(TRIM_FILE.name, "rear_trim.json")

    def test_rear_wheel_order_and_steering(self):
        car = CarController(config)
        car.update(0,0,0,True,0,False,.01,0)
        with patch('actuators.find_chip', return_value='mock'), patch('actuators.PWMChannel') as pwm:
            drive = RearDrive(config)
            pins = [CHANNEL_PINS[call.args[1]][0] for call in pwm.call_args_list]
            self.assertEqual(pins, [12,18])
            for steer in (-1,1):
                for i in range(40):
                    out = car.update(steer,1,0,True,0,False,.01,i*.01)
                drive.write(out.motor_left,out.motor_right)
                left,right = [call.args[0] for call in pwm.return_value.set_pulse_us.call_args_list[-2:]]
                self.assertGreater((left-right)*steer,0)
                self.assertLess(drive_yaw_moment(1+steer,1-steer,.2)*steer,0)
