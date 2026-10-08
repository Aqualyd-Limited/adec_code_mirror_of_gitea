import logging
from enum import Enum
from math import pi
from time import sleep

import cfg
import lib8relind
import utils
import winch


class Lines:

    class state(Enum):
        STOWED = 1
        DEPLOYED = 2
        UNKNOWN = 3

    def __init__(self, db: utils.database, use_steps=False):
        self.w1 = winch.Winch(db, winch=1)
        self.w2 = winch.Winch(db, winch=2)
        self.state = Lines.state.UNKNOWN
        self.steps = cfg.line_control
        self.use_steps = use_steps

    def startup(self):
        self.w1._startup()
        self.w2._startup()

    def shutdown(self):
        self.w1._shutdown()
        self.w2._shutdown()

    def deploy(self):
        """Deploy the sphere and weight."""
        if self.state != Lines.state.DEPLOYED:
            logging.info('Deploying sphere')
            if self.use_steps:
                self.startup()
                for step in self.steps:
                    self._move_winches(step)
                self.state = Lines.state.DEPLOYED
                self.shutdown()
            else:
                self.w1._startup()
                self.w1._goto(cfg.r_deployed_angle[1])
                self.state = Lines.state.DEPLOYED
                self.w1._shutdown()
        else:
            logging.debug('Deploy requested, but already deployed')

    def stow(self):
        """Stow the sphere and weight."""
        if self.state != Lines.state.STOWED:
            logging.info('Stowing sphere')
            if self.use_steps:
                self.startup()
                for step in reversed(self.steps):
                    self._move_winches(step, reversed=True)
                self.state = Lines.state.STOWED
                self.shutdown()
            else:
                self.w1._startup()
                self.w1._goto(cfg.r_stowed_angle[1])
                self.state = Lines.state.STOWED
                self.w1._shutdown()
        else:
            logging.debug('Stow requested, but already stowed')

    def _move_winches(self, step, reversed=False):
        """Move the winches one step and wait for that step to finish."""
        # circum1 = cfg.w1_diameter * pi  # [m]
        # circum2 = cfg.w2_diameter * pi  # [m]

        sign = -1.0 if reversed else 1.0

        # target1 = self.w1.at() + (sign * step['d1'] / circum1 * 360)  # [deg]
        # target2 = self.w2.at() + (sign * step['d2'] / circum2 * 360)  # [deg]

        target1 = self.w1.at() + (sign * step['r1'])  # [deg]
        target2 = self.w2.at() + (sign * step['r2'])  # [deg]

        # convert requested speed from m/min
        # speed1 = step['s1'] / circum1  # [RPM]
        # speed2 = step['s2'] / circum2  # [RPM]

        target1 = step['r1']
        target2 = step['r2']

        speed1 = step['s1']
        speed2 = step['s2']

        print(f'target1 is {target1}, target2 = {target2}')
        print(f'speed 1 is {speed1}, speed2 = {speed2}')

        # self.w1._goto(target1, speed1, blocking=False)
        # self.w2._goto(target2, speed2, blocking=False)

        # Wait until we get to the requested target rotations
        at_target = False
        tol = 10  # degrees
        while not at_target:
            sleep(1)  # seconds
            w1_at = self.w1.at()
            w2_at = self.w2.at()
            print(f'w1 at {w1_at}, w2 at {w2_at}')
            if abs(w1_at - target1) < tol and abs(w2_at - target2) < tol:
                print('Both winches at target')
                at_target = True

    @staticmethod
    def power_down():
        """Ensure that all winches are powered off."""
        lib8relind.set(stack=cfg.r_stack[1], relay=cfg.r_relay[1], value=0)
        lib8relind.set(stack=cfg.r_stack[2], relay=cfg.r_relay[2], value=0)
