import logging
from enum import Enum
from time import sleep

import cfg
import utils
import lib8relind
import rotary


def power_down():
    lib8relind.set(stack=cfg.r_stack[1], relay=cfg.r_relay[1], value=0)
    lib8relind.set(stack=cfg.r_stack[2], relay=cfg.r_relay[2], value=0)


class Winch:
    """Control the sphere and weight winch."""

    class w_state(Enum):
        STOWED = 1
        DEPLOYED = 2
        UNKNOWN = 3

    def __init__(self, db: utils.database, winch=1):

        self.winch = winch
        self.rot = rotary.Rotary(cfg.rotary_port[self.winch], db)
        self.rot_tolerance = 5.0  # [deg]
        self.powered = False
        self.state = Winch.w_state.UNKNOWN

    def deploy(self):

        if self.state != Winch.w_state.DEPLOYED:
            logging.info('Deploying sphere')
            self._startup()
            self._goto(cfg.r_deployed_angle[self.winch])
            self.state = Winch.w_state.DEPLOYED
            self._shutdown()
        else:
            logging.debug('Deploy requested, but already deployed')

    def stow(self):

        if self.state != Winch.w_state.STOWED:
            logging.info('Stowing sphere')
            self._startup()
            self._goto(cfg.r_stowed_angle[self.winch])
            self.state = Winch.w_state.STOWED
            self._shutdown()
        else:
            logging.debug('Stow requested, but already stowed')

    def at(self):
        """Get the current rotation.

        Needs to turn on the winch for this, but will return
        the winch to how it was before calling this function.
        """

        started = False

        if not self.powered:
            self._startup()
            started = True

        opened = False
        if not self.rot.is_open():
            self.rot.open()
            opened = True

        sleep(1.0)  # give it time to sort itself out...

        angle = self.rot.system_info().total_degrees

        if started:
            self._shutdown()

        if opened:
            self.rot.close()

        return angle

    def move(self, speed, timeout=500):
        """Rotate the winch at given speed with timeout.

        Speed in RPM.
        """
        self.rot.move_at_speed(speed, timeout)

    def _goto(self, target):

        logging.info('Running winch to angle %.1f°', target)

        if not self.rot.is_open():
            logging.warning('Serial port to winch is not open')
            return

        self.rot.enable()

        self.rot.goto_angle(target)

        # TODO: how to tell if we have wound too far? Will this ever happen?
        angle = self.rot.system_info().total_degrees
        prev_angle = None
        logging.info('Winch starting angle is %.1f°', angle)

        while abs(angle - target) > self.rot_tolerance:

            if prev_angle:
                if abs(angle - prev_angle) < self.rot_tolerance:
                    logging.warning('Winch movement stopped unexpectantly')
                    self.rot.disable()
                    break

            logging.info('Winch at %.1f°', angle)
            prev_angle = angle
            sleep(1.0)
            angle = self.rot.system_info().total_degrees

        self.rot.disable()

        logging.info('Winch stopped at angle %.1f', self.rot.system_info().total_degrees)

    def _startup(self):

        logging.info('Turning on the winch')

        lib8relind.set(
            stack=cfg.r_stack[self.winch],
            relay=cfg.r_relay[self.winch],
            value=1
        )
        self.powered = True

        # need to wait this time for the motor to power on.
        sleep(2.0)

        self.rot.open()

    def _shutdown(self):

        logging.info('Turning off the winch')
        if self.rot.is_open():
            self.rot.disable()
        self.rot.close()

        sleep(1.0)
        lib8relind.set(
            stack=cfg.r_stack[self.winch],
            relay=cfg.r_relay[self.winch],
            value=0
        )
        self.powered = False
