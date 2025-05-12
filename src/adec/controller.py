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
import tomllib

class Activity(Enum):
    WAITING = 0
    DEPLOYING_SPHERE = 1
    RETRIEVING_SPHERE = 2
    CALIBRATING = 3

activity = Activity.WAITING

db = None

def run():
    """Overall control of the ADEC.

    0. Monitor the depth and when it stabilises at a programmed depth start a calibration process
    1. Lower the sphere and weight
    2. Turn on appropriate nortek
    3. Move the transducer platform
    4. Repeat for all Norteks
    5. Return to monitoring depth
    6. When all requested cals are done or getting close to ship, retract sphere and weight
    7. When out of water turn off norteks, modem, etc.

    """
    db = utils.database(cfg.db_file)

    activity = Activity.WAITING

    # Load the mission plan and pull out the configuration
    with open(cfg.mission_plan_file, 'rb') as f:
        config = tomllib.load(f)

    targets = config['target_depths']  # [m]
    atm_p = config['atm_pressure']  # [hPa]

    # We don't allow duplicates in the target depths
    targets = sorted(list(set(targets)))

    logging.info(f'Target calibration depths are: {targets} m')

    # These can go into the cfg file eventually
    depth_over = 60.0  # [s] depth averaging time period
    max_age = 60.0  # [s] depths older than this aren't used
    depth_tol = 10.0  # [m]
    std_tol = 5.0  # [m]
    shallow_depth = 50.0  # [m]

    # Durations to wait between checking depth
    wait_shallow = 5  # [s] when shallow
    wait_deep = 30  # [s] when deep

    # Things that will be controlled
    w = winch.Winch()
    p = platform.Platform()
    #n = nortek.Signature100()

    #s100s = n.detectSignature100s()
    s100s = ['1', '2', '3', '4']

    # choose one to operate all the time to give depth

    #  n.startPingingForDepth(s100s[0])

    while True:
        depth_mean, depth_std = db.depth_stats(depth_over, atm_p)
        depth_now = db.depth_now(max_age, atm_p)

        if depth_now is None:
            logging.info('No recent depth information available, waiting')
            activity = Activity.WAITING
            w.stow()  # we don't know the depth, so do this to be sure it
            # p.goto_position('retract')  # TODO !!!
            sleep(wait_shallow)
            continue

        if activity == Activity.WAITING and depth_now < shallow_depth:
            logging.info('At shallow depth (%.1f m), waiting', depth_now)
            w.stow()
            # p.goto_position('retract')  # TODO !!!
            activity = Activity.WAITING
            sleep(wait_shallow)
            continue

        if activity == Activity.WAITING:
            if (np.any(abs(depth_mean - targets) < depth_tol)) & (depth_std <= std_tol):
                logging.info('Reached and holding at a calibration depth (std = %.1f m)', depth_std)
                activity = Activity.CALIBRATING
            else:
                logging.info('At deep depth (%.1f m), waiting', depth_now)
                sleep(wait_deep)
                continue

        if activity == Activity.CALIBRATING:
            logging.info('Calibrating')

            w.deploy()
            # p.goto_position('calibrate')  # TODO !!!

            # Which target depth are we at?
            target = [t for t in targets if abs(t-depth_mean) < depth_tol]

            if target:
                tt = target[0]  # only work with the first target depth
                logging.info('Starting calibration at requested depth of %.1f m '\
                             '(true depth is %.1f m)', tt, depth_now)

               # to ensure we don't calibrate at this depth again
                targets.remove(tt)

                # do cal process
                # # work through all available norteks
                for s100 in s100s:
                    logging.info('Calibrating %s', s100)
                    # s100.start()
                    sleep(5)
                    logging.info('Starting beam mapping')
                    # p.map_beam()
                    sleep(30)
                    logging.info('Finished beam mapping')
                    # s100.stop()

                logging.info('Calibration at %.1f m completed. '\
                             '%d calibration depths remaining', tt, len(targets))

                # go back to waiting after the calibration.
                activity = Activity.WAITING


def cleanup():
    if db:
        logging.info('Closing database connection')
        db.close()

    logging.info('Ending the controller program')


if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'controller', level=logging.INFO)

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

