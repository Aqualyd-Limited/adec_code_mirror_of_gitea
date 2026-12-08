import logging
from collections import namedtuple
from math import fabs
from time import sleep

import cfg
import linear
import numpy as np
import utils

# from scipy.optimize import minimize

plan_step = namedtuple('plan_step', ['motor_id', 'extension'])
platform_pos = namedtuple('platform_pos', ['pitch', 'roll', 'height'])


def power_off():
    linear.power_off([1, 2, 3])


class Platform:
    """Control the echosounder platform."""

    def __init__(self):

        # Used when working out if an actuator has reached the
        # requested length
        self.at_tolerance = 0.005  # [m]

        self.db = utils.database(cfg.db_file)


        # Create actuator instances, but don't have IP address yet.
        # Use the _startup() function to turn the motor controllers on
        # and get their IP addresses.
        self.act = {name: linear.Linear(name, '') for name in cfg.stf_label}

    def jog(self, speed: float, act_id: str, timeout=500):
        """Jog the specified actuator.
        speed is mm/s
        """
        # Negative speeds retract, positive extends
        self.act[act_id].jog(speed)

    def jog_setup(self, act_id, timeout):
        self.act[act_id].jog_setup(timeout)

    def stop(self, act_id: str):
        self.act[act_id].halt()
        self.act[act_id].set_watchdog_timeout(0)  # turns off watchdog

    def get_status(self, act_id: str):
        return self.act[act_id].get_request_status()

    def enable_all(self):
        # only necessary when using move
        for a in self.act.values():
            a.enable()

    def disable_all(self):
        # only necessary when using move
        for a in self.act.values():
            a.disable()

    def beam_map(self, pitch_extent=10.0, roll_extent=10.0, pattern='cross'):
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
        method = 'lengths'  # 'angles' or 'lengths'

        if method == 'angles':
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
        elif method == 'lengths':
            short_len = 0.030  # [m]
            mid_len = 0.1  # [m]
            long_len = 0.170  # [m]
            match pattern:
                case 'cross':
                    logging.info('Doing cross platform pattern')
                    self._startup()
                    logging.info('Starting step 1 of 6')
                    self._goto_lengths([0.120, mid_len, mid_len])
                    logging.info('Starting step 2 of 6')
                    self._goto_lengths([0.120, long_len, short_len])
                    logging.info('Starting step 3 of 6')
                    self._goto_lengths([0.120, short_len, long_len])
                    logging.info('Starting step 4 of 6')
                    self._goto_lengths([short_len, mid_len, mid_len])
                    logging.info('Starting step 5 of 6')
                    self._goto_lengths([long_len, mid_len, mid_len])
                    logging.info('Starting step 6 of 6')
                    self._goto_lengths([0.120, mid_len, mid_len])
                    logging.info('Completed all steps')
                    self._shutdown()
                case '_':
                    logging.error('Unknown beam mapping pattern (%s)', pattern)

    def at_pos(self, position: str) -> bool:
        """Returns whether the platform is at the most recently named
        position, within a tolerance."""

        if position not in cfg.platform_pos:
            logging.error('Requested goto position (%s) is not known', position)
            return False

        # just compare the target actuator lengths with the actual lengths to see if
        # we are at the target position
        length_tol = 0.010  # [m]

        for target, actual in zip(cfg.platform_lengths[position], self.at()):
            # logging.warning('target = {%.3f}, actual = {%.3f}', target, actual)
            if fabs(target-actual) > length_tol:
                logging.info('Linear not at {} position', position)
                return False

        logging.info('Linear at {} position', position)
        return True

    # def goto_position(self, position: str):
    #     """Goto a named platform position."""

    #     if position not in cfg.platform_pos.keys():
    #         logging.error('Requested goto position (%s) is not known', position)
    #         return

    #     if not self.at_pos(): #position):
    #         self._startup()
    #         self._goto(*cfg.platform_pos[position])
    #         self._shutdown()

    def goto_position(self, position: str):
        """Goto a named platform position."""

        if position not in cfg.platform_pos:
            logging.error('Requested goto position (%s) is not known', position)
            return

        if not self.at_pos(position):
            self._startup()
            self._goto_lengths(cfg.platform_lengths[position])
            self._shutdown()

    def _goto_lengths(self, lengths: list):
        """Goto specified actuator lengths."""

        for motorid, extension in enumerate(lengths):
            motor_id = str(motorid+1)
            if extension < 0.0 or extension > cfg.actuatorStroke:
                logging.error(
                    'Requested actuator length (%.3f m) is outside allowed limits', extension
                    )
                return

            a = self.act[motor_id]

            if abs(a.at() - extension) < self.at_tolerance:
                logging.info(
                    'Actuator %s already at requested length of %.3f m', motor_id, extension
                    )
                continue

            a.enable()
            sleep(0.1)

            if not a.enabled():
                logging.warning('Could not enable motor controller %s', motor_id)
                continue

            logging.info('Moving actuator %s to %.3f m', motor_id, extension)
            # db.add_message_data(f'Moving actuator {motor_id} to {extension:.3f} m')
            # Move the actuator
            a.goto(extension)

            # wait for it to reach the extension or timeout
            prev_at = a.at()
            while abs(a.at() - extension) > self.at_tolerance:
                at = a.at()
                logging.info('%.3f m to go (at %.3f m)', abs(at - extension), at)
                self.db.add_attitude_data(*self.at())
                sleep(2.0)

                if fabs(a.at() - prev_at) < 0.001:
                    logging.warning('Movement timed out')
                    # TODO: - sent a stop movement to actuator to ensure it stops!
                    break

            logging.info('Finished moving actuator')
            # db.add_message_data(f'Finished moving actuator {motor_id} to {extension:.3f} m')
            a.disable()

    # def _goto(self, pitch: float, roll: float, height: float):
    #     """Goto a specified position.

    #     The motors need to be powered on before calling this function and if necessary
    #     turned off afterwards.
    #     """

    #     # Is the requested position achievable?
    #     valid = True
    #     if abs(pitch) > cfg.pitch_limit:
    #         logging.warning('Requested pitch (%.1f°) is outside allowed limits', pitch)
    #         valid = False

    #     if abs(roll) > cfg.roll_limit:
    #         logging.warning('Requested roll (%.2f°) is outside allowed limits', roll)
    #         valid = False

    #     if height < cfg.height_limit_min or height > cfg.height_limit_max:
    #         logging.warning('Requested height (%.3f m) is outside allowed limits', height)
    #         valid = False

    #     if not valid:
    #         return

    #     # Where are we now? Calling this doesn't need the motors turned on
    #     start_ext = self.at()

    #     # Plan on how to move (one actuator at a time, shortest first)
    #     _, _, end_ext = Platform.calcLinearLengths(pitch, roll, height)

    #     change = np.abs(np.array(end_ext) - np.array(start_ext))

    #     # Don't bother if the extensions are close to the required
    #     if np.all(change <= cfg.movement_tolerance):
    #         logging.info('Already very close to requested attitude, not moving')
    #         return

    #     # TODO: check that the requested lengths are achievable

    #     # Do the longer extension changes first
    #     sort_i = np.argsort(change)

    #     # Make up a plan of required actuator extensions
    #     plan = []
    #     for i in sort_i[::-1]:
    #         plan.append(plan_step(str(i+1), end_ext[i]))

    #     # And carry out the plan
    #     for i, step in enumerate(plan):
    #         logging.info('Executing step %d of %d: move actuator %s to %f m',
    #                      i+1, len(plan), step.motor_id, step.extension)
    #         db.add_message_data(f'Moving actuator {step.motor_id} to {step.extension:.3f} m')

    #         # Enable the relevant motor
    #         a = self.act[step.motor_id]
    #         a.enable()
    #         sleep(0.1)

    #         if not a.enabled():
    #             logging.warning('Could not enable motor controller %s', a.name)
    #             continue

    #         # Move the actuator
    #         a.goto(step.extension)

    #         # wait for it to reach the extension or timeout
    #         prev_at = a.at()
    #         while abs(a.at() - step.extension) > self.at_tolerance:
    #             logging.info('%.3f m to go', abs(a.at() - step.extension))
    #             db.add_attitude_data(*self.at())
    #             sleep(2.0)

    #             if fabs(a.at() - prev_at) < 0.001:
    #                 logging.warning('Movement timed out for step %i', i+1)
    #                 break
    #             prev_at = a.at()

    #         logging.info('Finished executing step %d of %d', i+1, len(plan))
    #         db.add_message_data(
    #           f'Finished moving actuator {step.motor_id} to {step.extension:.3f} m'
    #           )
    #         a.disable()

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

        for label in cfg.stf_label:
            logging.info(f'Turning on power to motor controller {label}')
            linear.power_on([label, ])
            sleep(5)

        sleep(10)  # they need time to start

        # Find the IP address of the motor controllers
        logging.info('Finding motor controller IP addresses')
        stf = utils.get_stf_ip()
        logging.info('Found %d controllers', len(stf))

        # Add the IP address to the existing instances
        for name, ip in stf.items():
            self.act[name].ip = ip
            logging.info('Connecting to motor controller %s', name)
            self.act[name].connect()

    def _shutdown(self):
        """Power off the motor controllers."""

        for name, act in self.act.items():
            logging.info('Disabling and disconnecting from motor controller %s', name)
            act.disable()
            act.disconnect()

        logging.info('Turning off power to all motor controllers')
        linear.power_off([1, 2, 3])

    @staticmethod
    def attitudeFromLengths(lengths: list[float]):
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
            _, actExt = Platform.calcLinearLengths(x[0], x[1], x[2], log=False)
            return np.sum((actExt - np.array(lengths))**2)

        # res = minimize(func, [0.0, 0.0, cfg.height_centre], method='Nelder-Mead',
        #            bounds=[(-cfg.pitch_limit, cfg.pitch_limit),
        #                    (-cfg.roll_limit, cfg.roll_limit),
        #                    (cfg.height_limit_min, cfg.height_limit_max)],
        #            options={'xatol': 0.001, 'fatol': 0.0001, 'disp': True})

        # if not res.success:
        #     logging.warning('Failed to estimate platform attitude from lengths: %s', res.message)

        # return res.x
        return (0.0, 0.0, .1)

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
        actExtensions:
            The actuator extensions to achive the requested attitude.
        """

        if abs(pitch) > cfg.pitch_limit:
            logging.error('Requested pitch is outside the limit (%.1f deg)', cfg.pitch_limit)
        if abs(roll) > cfg.roll_limit:
            logging.error('Requested roll is outside the limit (%.1f deg)', cfg.roll_limit)
        if abs(height) > cfg.height_limit_max:
            logging.error(
                'Requested height is greater than the limit (%.1f m)', cfg.height_limit_max
                )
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
            logging.info(
                f'To get pitch = {pitch:.1f}°, roll = {roll:.1f}°, height = {height:.3f} m:'
                )
        actExtensions = []
        for i in range(3):
            extension = actLengths[i]-cfg.actuatorMinLength
            actExtensions.append(extension)
            if log:
                logging.info(f'\tActuator {i+1}: length = {actLengths[i]:.3f} m, '
                            f'extension = {extension:.3f} m')
                if extension < 0.0:
                    logging.warning(
                        f'Extension for actuator {i+1} is too short at {extension:.3f} m.'
                        )
                if extension > cfg.actuatorStroke:
                    logging.warning(
                        f'Extension for actuator {i+1} is too long at {extension:.3f} m.'
                        )

        return (actFinal, actLengths, actExtensions)
