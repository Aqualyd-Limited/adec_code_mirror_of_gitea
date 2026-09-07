import logging
from enum import Enum

import cfg
import lib8relind
import utils
import winch


class Lines:

    class state(Enum):
        STOWED = 1
        DEPLOYED = 2
        UNKNOWN = 3

    def __init__(self, db: utils.database, use_steps = False):
        self.w1 = winch.Winch(db)
        self.w2 = winch.Winch(db)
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
                for s in self.steps:
                    # TODO: these happen sequentially. Will be necessary for them to happen
                    # simultaneously.
                    # TODO: add in speed from the steps
                    self.w1._goto(s['w1'])
                    self.w2._goto(s['w2'])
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
                for s in reversed(self.steps):
                    self.w1._goto(s['w1'])
                    self.w2._goto(s['w2'])
                self.state = Lines.state.DEPLOYED
                self.shutdown()
            else:
                self.w1._startup()
                self.w1._goto(cfg.r_stowed_angle[1])
                self.state = Lines.state.STOWED
                self.w1._shutdown()
        else:
            logging.debug('Stow requested, but already stowed')

    @staticmethod
    def power_down():
        """Ensure that all winches are powered off."""
        lib8relind.set(stack=cfg.r_stack[1], relay=cfg.r_relay[1], value=0)
        lib8relind.set(stack=cfg.r_stack[2], relay=cfg.r_relay[2], value=0)
