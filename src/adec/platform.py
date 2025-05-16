import cfg
import logging
import numpy as np
import linear
import utils
from collections import namedtuple
from time import monotonic, sleep

plan_step = namedtuple('plan_step', ['motor_id', 'extension'])
platform_pos = namedtuple('platform_pos', ['pitch', 'roll', 'height'])

class Platform():
    """Control the echosounder platform."""

    def __init__(self):

        # Used when working out if an actuator has reached the
        # requested length
        self.at_tolerance = 0.005  # [m]

        # Create actuator instances, but don't have IP address yet.
        # Use the _startup() function to turn the motor controllers on
        # and get their IP addresses.
        self.act = {name: linear.Linear(name, '') for name in cfg.stf_label}

    def beam_map(self, pitch_extent: float, roll_extent: float, pattern='cross'):
        """Move the platform to map the beam.

        Parameters
        ----------
        pitch_extent :
            Maximum pitch to move the platform to
        roll_extent :
            Maximum roll to move the platform to
        pattern : str
            The movement pattern.
        """
        match pattern:
            case 'cross':
                self._startup()
                self.goto(0.0, 0.0, powered=True)
                self.goto(0.0, roll_extent, powered=True)
                self.goto(pitch_extent, 0.0, powered=True)
                self.goto(-pitch_extent, 0.0, powered=True)
                self.goto(0.0, -roll_extent, powered=True)
                self.goto(0.0, 0.0, powered=True)
                self._shutdown()
            case '_':
                logging.error('Unknown beam mapping pattern (%s)', pattern)


    def goto_position(self, position: str):
        """Goto a named platform position."""
        match position:
            case 'swap':  # For swapping the transducer plate
                self.goto(0.0, 0.0, 0.400)
            case 'retract':  # For deployment and retrieval
                self.goto(0.0, 0.0, 0.0)
            case 'calibrate':  # Ready for calibration
                self.goto(0.0, 0.0, 0.200)

            case _:
                logging.warning('Requested goto position (%s) is not supported', position)

    def goto(self, pitch: float, roll: float, height: float, powered=False):
        """Goto a specified position.

        Parameters
        ----------
        powered :
            If True, don't try to startup or shutdown the actuators
        """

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
        start_len = self.at()  # doesn't need the motors turned on

        # Plan on how to move (one actuator at a time, shortest first)
        _, _, end_len = Platform.calcLinearLengths(pitch, roll, height)

        change = np.numpy(start_len) - np.numpy(end_len)

        if np.all(change <= cfg.movement_tolerance):
            logging.debug('Already very close to requested attitude, not moving')
            return

        sort_i = np.argsort(change)

        plan = []
        for i in sort_i:
            plan.append(plan_step(i, change[sort_i]))

        # Do the movement
        if not powered:
            self._startup()  # power up the motors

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
                db.add_attitude_data(*a.at())
            logging.info('Finished executing step %d of %d', i+1, len(i))
            a.disable()

        if not powered:
            self._shutdown()

    def at(self):
        """Provide the current actuator lengths.

        Does not require the motor controllers to be powered on.
        """

        pos = {k: v.at() for k, v in self.act.items()}

        for act_id, act_pos in pos.items():
            logging.debug('Actuator %s is at %.4f m extension', act_id, act_pos)

        return pos

    def attitudeFromLengths(lengths):
        """Calculates the attitude from the actuator lengths"""

        # TODO = work out the attitude
        pitch = 0.0
        roll = 0.0
        height = 0.0

        return pitch, roll, height

    @staticmethod
    def calcLinearLengths(pitch: float, roll: float, height: float):
        """Calculate the linear actuator lengths.

        Takes inputs of desired platform pitch, roll, and height and calculates
        the actuator lengths required to achieve that.

        Parameters
        ----------
        pitch :
            XX [deg
        roll :
            XXX [deg]
        height :
            XXX [m]
        """

        # initial platform state. z is the elevation of the centre of the platform
        # when all actuators are fully retracted
        # TODO - this isn't quite correct
        z_0 = cfg.actuatorMinLength  # [m]

        actBase = np.array(cfg.actBase)
        actPlatform = np.array(cfg.actPlatform)

        actExt = []
        for i in range(3):
            actExt.append(height + actPlatform[i][0]*np.sin(np.deg2rad(roll))
                                 + actPlatform[i][1]*np.sin(np.deg2rad(pitch)))

        for i, e in enumerate(actExt):
            if e < cfg.actuatorMinLength:
                print(f'Required length for actuator {i+1} is too short at {e:.3f} m.')
            if e > cfg.actuatorMaxLength:
                print(f'Required length for actuator {i+1} is too long at {e:.3f} m.')

        # Final end locations
        actInitial = np.zeros((3, 3))
        actFinal = np.zeros((3, 3))
        actLengths = np.zeros(3)

        for i in range(3):
            initial = np.append(actPlatform[i], z_0)  # x,y,z [m]
            final = np.array([initial[0]*np.cos(np.deg2rad(roll)),
                              initial[1]*np.cos(np.deg2rad(pitch)),
                              height + initial[0]*np.sin(np.deg2rad(roll))
                                     + initial[1]*np.sin(np.deg2rad(pitch))])  # x,y,z [m]
            length = np.sqrt((final[0] - actBase[i][0])**2 + (final[1] - actBase[i][1])**2
                             + (final[2] - actBase[i][2])**2)

            actInitial[i, :] = initial
            actFinal[i, :] = final
            actLengths[i] = length

        logging.info(f'To get pitch = {pitch:.1f}°, roll = {roll:.1f}°, height = {height:.3f} m:')
        for i in range(3):
            logging.info(f'\tActuator {i+1} length = {actLengths[i]:.3f} m')
        print('')

        for i in range(3):
            logging.info(f'Actuator {i+1} extension from retracted = {actLengths[i]-z_0:.3f} m')

        return (actInitial, actFinal, actLengths)


    def _startup(self):
        """Power on the motor controllers."""

        logging.debug('Turning on power to all motor controllers')
        # TODO use cfg.stf_label, but convert from str to int
        linear.power_on([1, 2, 3])
        sleep(5)  # they need time to start

        # Find the IP address of the motor controllers
        stf = utils.get_stf_ip()

        # Add the IP address to the existing instances
        for name, ip in stf.items():
            self.act[name].ip = ip
            self.act[name].connect()


    def _shutdown(self):
        """Power off the motor controllers."""

        for name, act in self.act.items():
            logging.debug('Disabling and disconnecting from motor controller %s', name)
            act.disable()
            act.disconnect()

        logging.debug('Turning off power to all motor controllers')
        linear.power_off([1, 2, 3])


