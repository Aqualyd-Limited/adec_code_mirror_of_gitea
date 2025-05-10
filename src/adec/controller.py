"""Code to control the ADEC overall."""

import traceback
from enum import Enum
import utils
import numpy as np
import cfg
import logging
from time import sleep
import platform
import winch

class Activity(Enum):
    WAITING = 0
    DEPLOYING_SPHERE = 1
    RETRIEVING_SPHERE = 2
    CALIBRATING = 3

activity = Activity.WAITING

db = None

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

    activity = Activity.WAITING
    targets = [100.0, 500.0, 1000.0]  # [m]
    # We don't allow duplicates in the target depths
    targets = list(set(targets))

    depth_over = 60.0  # [s] depth averaging time period
    depth_tol = 10.0  # [m]
    std_tol = 5.0  # [m]
    shallow_depth = 50.0  # [m]

    # Durations to wait between checking depth
    wait_shallow = 5  # [s] when shallow
    wait_deep = 30  # [s] when deep

    w = winch.Winch()
    p = platform.Platform()

    while True:
        depth_mean, depth_std = db.depth_stats(depth_over)

        if depth_mean is None:
            logging.info('No depth information available, waiting, retrieving sphere if needed')
            activity = Activity.WAITING
            w.retrieve()  # TODO - don't call this multiple times?
            sleep(wait_shallow)
            continue

        if activity == Activity.WAITING and depth_mean < shallow_depth:
            logging.info('At shallow depth, waiting, retrieving sphere if needed')
            w.retrieve()  # TODO - don't call this multiple times?
            activity = Activity.WAITING
            continue

        if activity == Activity.WAITING:
            if (np.any(abs(depth_mean - targets) < depth_tol)) & (depth_std <= std_tol):
                logging.info('Holding at a calibration depth')
                activity = Activity.CALIBRATING
            else:
                logging.info('At deep depth, waiting')
                sleep(wait_deep)
                continue

        if activity == Activity.CALIBRATING:
            logging.info('Calibrating')

            # TODO - don't call this multiple times?
            w.deploy()  # only do this for the first cal depth

            # Are we at a target depth?
            target = [t for t in targets if abs(t-depth_mean) < depth_tol]

            if target:
                tt = target[0]  # only work with the first target depth
                logging.info('Starting calibration at requested depth of %.1f m (true depth is %.1f m)', tt, depth_mean)

               # to ensure we don't calibrate at this depth again
                targets.remove(tt)

                # do cal process
                # # work through all available norteks
                sleep(5)
                # p.map_beam()

                logging.info('Calibration at %.1f m completed. %d calibration depths remaining', tt, len(targets))

                # go back to waiting after the calibration.
                activity = Activity.WAITING


def cleanup():
    if db:
        logging.info('Closing database connection')
        db.close()

    logging.info('Ending the controller program')


if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'controller', level=logging.DEBUG)

    try:
        logging.info('Starting the controller program')
        run()
    except KeyboardInterrupt:
        logging.info('Caught keyboard interrupt')
    except Exception as err:
        tb = traceback.format_exception(err)
        logging.error(''.join(tb).replace('\n', ' '))
    finally:
        cleanup()

