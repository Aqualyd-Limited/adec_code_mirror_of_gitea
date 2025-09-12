import cfg
import logging
import numpy as np
import linear
import utils
from collections import namedtuple
from time import monotonic, sleep
from scipy.optimize import minimize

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
                self._goto(0.0, 0.0)
                self._goto(0.0, roll_extent)
                self._goto(pitch_extent, 0.0)
                self._goto(-pitch_extent, 0.0)
                self._goto(0.0, -roll_extent)
                self._goto(0.0, 0.0)
                self._shutdown()
            case '_':
                logging.error('Unknown beam mapping pattern (%s)', pattern)

    def at_pos(self, pos_name: str) -> bool:
        """Returns whether the platform is at the specified position, within a tolerance."""
        pitch, roll, height = Platform.attitudeFromLengths(self.at())
        r_pitch, r_roll, r_height = self.platform_pos[pos_name]

        if abs(pitch - r_pitch) < 0.5 and abs(roll - r_roll) < 0.5\
           and abs(height - r_height) < 0.01:
            return True

        return False
    
       
    def goto_position(self, position: str):
        """Goto a named platform position."""

        if position not in cfg.platform_pos.keys():
            logging.error('Requested goto position (%s) is not known', position)
            return

        if not self.at_pos(position):
            self._startup()
            self._goto(cfg.platform_pos[position])
            self._shutdown()


    def _goto(self, pitch: float, roll: float, height: float):
        """Goto a specified position.

        The motors need to be powered on before calling this function and if necessary
        turned off afterwards.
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

        # Where are we now? Calling this doesn't need the motors turned on
        start_len = [e + cfg.actuatorMinLength for e in self.at()]

        # Plan on how to move (one actuator at a time, shortest first)
        _, end_len = Platform.calcLinearLengths(pitch, roll, height)

        change = np.array(start_len) - np.array(end_len)

        if np.all(change <= cfg.movement_tolerance):
            logging.debug('Already very close to requested attitude, not moving')
            return
        
        # TODO check that the requested lengths are achievable

        sort_i = np.argsort(change)

        plan = []
        for i in sort_i:
            plan.append(plan_step(i, change[sort_i]))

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


    def at(self) -> list[float]:
        """Provide the current actuator extensions.

        Does not require the motor controllers to be powered on.

        Returns actuator extensiuons, ordered by act (1, 2, 3)
        """

        pos = [v.at() for k, v in sorted(self.act.items())]

        for i, act_pos in enumerate(pos):
            logging.debug('Actuator %s is at %.4f m extension', i, act_pos)

        return pos


    def _startup(self):
        """Power on the motor controllers."""

        logging.debug('Turning on power to all motor controllers')
        linear.power_on(cfg.stf_label)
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


    @staticmethod
    def attitudeFromLengths(lengths: list[float]) -> np.array[float]:
        """Calculates the attitude from the actuator lengths.

        Parameters
        ----------
        lengths :
            A list of the three actuator lengths [m]

        Returns
        -------
        pitch :
            The platform pitch [deg]
        roll :
            The platform roll [deg]
        height :
            The platform height [m]
        """

        # Rather than try to invert the calcLinearLengths function, just
        # use a minimisation approach to find the pitch, roll, and height.

        def func(x):
            _, actLen = Platform.calcLinearLengths(x[0], x[1], x[2], log=False)
            return np.sum((actLen - np.array(lengths))**2)

        res = minimize(func, [0.0, 0.0, cfg.height_centre], method='Nelder-Mead',
                    bounds=[(-cfg.pitch_limit, cfg.pitch_limit),
                            (-cfg.roll_limit, cfg.roll_limit),
                            (cfg.height_limit_min, cfg.height_limit_max)],
                    options={'xatol': 0.001, 'fatol': 0.0001, 'disp': True})

        if not res.success:
            logging.warning('Failed to estimate platform attitude from lengths: %s', res.message)

        return res.x


    @staticmethod
    def calcLinearLengths(pitch: float, roll: float, height: float, log: bool = True):
        """Calculate the linear actuator lengths.

        Takes inputs of desired platform pitch, roll, and height and calculates
        the actuator lengths required to achieve that.

        Notes
        -----
        Lengths are defined as the total distance between the top and bottom pivot points
        of the ADEC actuator assemblies.

        Extensions are defined as the extension of the linear actuator's rod and goes from 0 to
        about 0.2 m for the linear actuators used in the AAD ADEC.

        Parameters
        ----------
        pitch :
            The required pitch of the transducer platform [deg]
        roll :
            The required roll of the transducer platform [deg]
        height :
            The required distance of the centre of the transducer platform from the base [m]
        log :
            Whether or not to generate log messages

        Returns
        -------
        actFinal :
            The final positions of the actuator ends on the platform [m]
        actLengths :
            The required actuator lengths to achieve the requested pitch, roll, and height[m]
        """

        if abs(pitch) > cfg.pitch_limit:
            logging.error('Requested pitch is outside the limit (%.1f deg)', cfg.pitch_limit)
        if abs(roll) > cfg.roll_limit:
            logging.error('Requested roll is outside the limit (%.1f deg)', cfg.roll_limit)
        if abs(height) > cfg.height_limit_max:
            logging.error('Requested height is greater than the limit (%.1f m)', cfg.height_limit_max)
        if abs(height) < cfg.height_limit_min:
            logging.error('Requested height is less than the limit (%.1f m)', cfg.height_limit_min)

        # Note: This value is empirical - measured from the actual ADEC frame
        z_0 = cfg.height_limit_min  # [m]

        actBase = np.array(cfg.actBase)
        actPlatform = np.array(cfg.actPlatform)

        # Final end locations of actuator ends
        actFinal = np.zeros((3, 3))
        # Final lengths of actuators
        actLengths = np.zeros(3)

        for i in range(3):
            initial = np.append(actPlatform[i], z_0)  # x,y,z [m]
            final = np.array([initial[0]*np.cos(np.deg2rad(roll)),
                            initial[1]*np.cos(np.deg2rad(pitch)),
                            height + initial[0]*np.sin(np.deg2rad(roll))
                            + initial[1]*np.sin(np.deg2rad(pitch))])  # x,y,z [m]
            length = np.sqrt((final[0] - actBase[i][0])**2 + (final[1] - actBase[i][1])**2
                            + (final[2] - actBase[i][2])**2)

            actFinal[i, :] = final
            actLengths[i] = length

        if log:
            logging.info(f'To get pitch = {pitch:.1f}°, roll = {roll:.1f}°, height = {height:.3f} m:')
        for i in range(3):
            extension = actLengths[i]-cfg.actuatorMinLength
            if log:
                logging.info(f'\tActuator {i+1}: length = {actLengths[i]:.3f} m, '
                            f'extension = {extension:.3f} m')
                if extension < 0.0:
                    logging.warning(f'Extension for actuator {i+1} is too short at {extension:.3f} m.')
                if extension > cfg.actuatorStroke:
                    logging.warning(f'Extension for actuator {i+1} is too long at {extension:.3f} m.')

        return (actFinal, actLengths)
