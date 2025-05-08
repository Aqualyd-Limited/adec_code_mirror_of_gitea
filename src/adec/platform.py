import cfg
import logging
import linear
import utils
from collections import namedtuple
from time import monotonic, sleep

plan_step = namedtuple('plan_step', ['motor_id', 'extension'])
platform_pos = namedtuple('platform_pos', ['pitch', 'roll', 'height'])

class Platform():
    """Control the echosounder platform."""

    def __init__(self, level=logging.DEBUG):
        utils.setupLogging(cfg.logDirectory, 'platform', level=level)
        
        # Used when working out if an actuator has reached the 
        # requested length
        self.at_tolerance = 0.005  # [m]
        
        # Create actuator instances, but don't have IP address yet.
        # Use the _startup() function to turn the motor controllers on
        # and get their IP addresses.
        self.act = {name: linear.Linear(name, '') for name in cfg.stf_label}

    def goto_position(self, position: str):
        """Goto a named platform position."""
        match position:
            case 'swap':  # For swapping the transducer plate
                self.goto(0.0, 0.0, 0.400)
            case 'deploy':  # For deployment and retrieval
                self.goto(0.0, 0.0, 0.0)
            case _:
                logging.warning('Requested goto position (%s) is not supported', position)

    def goto(self, pitch: float, roll: float, height: float):
        """Goto a specified position."""

        # Is the requested position achievable?
        valid = True
        if abs(pitch) > cfg.pitch_limit:
            logging.warning('Requested pitch (%.1f°) is outside allowed limits', pitch)
            valid = False
        
        if abs(roll) > cfg.roll_limit:
            logging.warning('Requested roll (%.2f°) is outside allowed limits', roll)
            valid = False
            
        if height < cfg.height_limit_min or height > cfg.height_limit_max:
            logging.warning('Requested height (%.3f m) is outside allowed limits', height)
            valid = False

        if not valid:
            return

        # Where are we now?
        pos = self.at()  # doesn't need the motors turned on
        
        # Plan on how to move (one actuator at a time?)
        
        plan = [plan_step('1', 0.1),
                plan_step('2', 0.2),
                plan_step('3', 0.15)]
        
        # Do the movement
        
        self._startup()  # power up the motors

        for name, a in self.act.items():
            a.connect()

        for i, step in enumerate(plan):
            logging.info('Executing step %d of %d: move actuator %s to %f m', 
                         i+1, len(plan), step.motor_id, step.extension)

            a = self.act[step.motor_id]
            a.enable()
            sleep(0.1)

            if not a.enabled():
                logging.warning('Could not enable motor controller %s', a.name)
                continue

            a.goto(step.extension)

            # wait for it to reach the extension or timeout
            t = monotonic()
            while abs(a.at() - step.extension) > self.at_tolerance:
                if (monotonic() - t) > cfg.move_timeout:
                    logging.warning('Movement timed out for step %i', i+1)
                    break
                sleep(0.5)
            logging.info('Finished executing step %d of %d', i+1, len(i))
            a.disable()
            
        self._shutdown()
        
    def at(self):
        """Provide the current position.
        
        Does not require the motor controllers to be powered on.
        """
        
        pos = {k: v.at() for k, v in self.act.items()}
        
        for act_id, act_pos in pos.items():
            logging.debug('Actuator %s is at %.4f m extension', act_id, act_pos) 
        
        # Calculate the platform position from the actuator extensions
        ppos = pos  # for the moment...
        roll = -1.0
        pitch = 1.0
        height = 50.0

        return platform_pos(pitch, roll, height)

        
    def _startup(self):
        """Power on the motor controllers."""

        logging.debug('Turning on power to all motor controllers')
        linear.power_on([1, 2, 3])
        sleep(5)  # they need time to start

        # Find the IP address of the motor controllers
        stf = utils.get_stf_ip()

        # Add the IP address to the existing instances
        for name, ip in stf.items():
            self.act[name].ip = ip


    def _shutdown(self):
        """Power off the motor controllers."""

        for name, act in self.act.items():
            logging.debug('Disabling and disconnecting from motor controller %s', name)
            act.disable()
            act.disconnect()

        logging.debug('Turning off power to all motor controllers')
        linear.power_off([1, 2, 3])


