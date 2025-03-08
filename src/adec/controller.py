"""Code to control the ADEC overall."""

import traceback
from enum import Enum
import utils
import numpy as np
import cfg
import logging
from time import sleep
import linear
import rotary

db = None

class Platform:
    """Control the transducer platform."""

    def __init__(self):
        self.act = []

    def map_beam():
        pass

    def goto(self, pitch: float, roll: float):
        """Move transducer plate to some angle."""
        
        # Calculate actuator lengths to get to requested angle
        lengths = self.__lengths(pitch, roll)

        for a, ll in zip(self.act, lengths):
            a.goto(ll)

    def attitude(self):
        """Returns the current transducer plate angles."""
        # get actuator lengths and convert to angles
        ll = (0.0, 0.0, 0.0)
        return self.__angles(ll)
    
    def __angles(lengths):
        pitch = 0.0
        roll = 0.0
        return pitch, roll

    def __lengths(pitch, roll):
        l1 = 0.1
        l2 = 0.1
        l3 = 0.1
        return l1, l2, l3


class Winch:
    """Control the sphere and weight winch."""

    def __init__(self):
        self.retracted = True


    def deploy(self):
        if self.retracted:
            logging.info('Deploying sphere')


    def retrive(self):
        if not self.retracted:
            logging.info('Retracting sphere')


class ADEC_mode(Enum):
    WAIT_FOR_DEPTH = 0  # no depth data, so do nothing
    WAIT_SHALLOW = 1  # waiting with sphere retracted
    WAIT_DEEP = 2  # waiting with sphere deployed
    CALIBRATE = 3  # doing a calibration
    ERROR = 4  # serious error, sphere retracted, expecting to be retrieved onboard

class Activity(Enum):
    DEPLOYING_SPHERE = 1
    RETRIEVING_SPHERE = 2
    CALIBRATING_NORTEK_1 = 3
    CALIBRATING_NORTEK_2 = 4
    CALIBRATING_NORTEK_3 = 5
    CALIBRATING_NORTEK_4 = 6
    NONE = 1

def run():
    """XXX.
    
    0. Monitor the depth and when it stabilises at a programmed depth start a calibration process
    1. Lower the sphere and weight
    2. Turn on appropriate nortek
    3. Move the transducer platform
    4. Repeat for all Norteks
    5. Return to monitoring depth
    6. When all requested cals are done or getting close to ship, retract sphere and weight
    7. When out of water turn off?
    
    """
    db = utils.database(cfg.db_file)

    mode = ADEC_mode.WAIT_SHALLOW
    targets = [100.0, 500.0, 1000.0]  # [m]
    # We don't allow duplicates in the target depths
    targets = list(set(targets))

    depth_over = 60  # [s] depth averaging time period
    depth_tol = 10.0  # [m]
    std_tol = 5.0  # [m]
    shallow_depth = 50.0  # [m]

    # Durations to wait between checking depth
    wait_shallow = 5  # [s] when shallow
    wait_deep = 30  # [s] when deep

    winch = Winch()
    platform = Platform()

    while True:
        depth_mean, depth_std = db.depth_stats(depth_over)

        if depth_mean is None:
            mode = ADEC_mode.WAIT_FOR_DEPTH
            sleep(wait_shallow)
            continue

        if mode == ADEC_mode.WAIT_SHALLOW and depth_mean >= shallow_depth:
            mode = ADEC_mode.WAIT_DEEP

        if mode == ADEC_mode.WAIT_DEEP and depth_mean < shallow_depth:
            winch.retrieve()  # does nothing if already retrieved
            mode = ADEC_mode.WAIT_SHALLOW

        if mode == ADEC_mode.WAIT_DEEP:
            if (np.any(abs(depth_mean - targets) < depth_tol)) & (depth_std <= std_tol):
                mode = ADEC_mode.CALIBRATE
            else:
                sleep(wait_deep)
                continue

        if mode == ADEC_mode.WAIT_SHALLOW:
            sleep(wait_shallow)
            continue

        if mode == ADEC_mode.CALIBRATE:
            winch.deploy()  # does nothing if already deployed

            # Are we at a target depth?
            target = [t for t in targets if abs(t-depth_mean) < depth_tol]

            if target:
                tt = target[0]  # only work with the first target depth
                logging.info('Starting calibration at requested depth of %.1f m (true depth is %.1f m)', tt, depth_mean)

               # to ensure we don't calibrate at this depth again
                targets.remove(tt)

                # do cal process
                platform.map_beam()

                logging.info('Calibration at %.1f m completed. %d calibration depths remaining', tt, len(targets))

                # go back to waiting after the calibration. Will get set to WAIT_SHALLOW on next 
                # time through the loop if we've ended up shallow.
                mode = ADEC_mode.WAIT_DEEP
        

def cleanup():
    if db:
        logging.info('Closing database connection')
        db.close()

    logging.info('Ending the controller program')


if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'controller')

    try:
        logging.info('Starting the controller program')

        # logging.info('Opening database')
        # db = utils.database(cfg.db_file)

        run()
    except KeyboardInterrupt:
        logging.info('Caught keyboard interrupt')
    except Exception as err:
        tb = traceback.format_exception(err)
        logging.error(''.join(tb).replace('\n', ' '))
    finally:
        cleanup()
 