"""Code to control the ADEC overall."""

import logging
import signal
import subprocess
import sys
import tomllib
import traceback
from enum import Enum
from time import monotonic, sleep

import adec_platform
import cfg
import lib8relind
import lines
import nortek
import numpy as np
import utils


class state(Enum):
    ERRORED = -1
    STARTUP = 0
    WAITING = 1
    CALIBRATING = 2
    STOPPED = 3


class Activity:

    def __init__(self, db):
        self.db = db
        self.activity = state.STARTUP
        self.max_update_duration = 60  # [s]
        self.last_update = monotonic()
        self.set(state.WAITING)

    def set(self, activity):
        if monotonic() - self.last_update > self.max_update_duration\
         or self.activity != activity:
            self.activity = activity
            self.db.add_status_data(activity.name)

    def __eq__(self, other):
        return self.activity == other


disable_winch = False

db = None
sig100 = None


def main():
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
    activity = Activity(db)

    # Ensure things are turned off
    adec_platform.power_off()
    lines.Lines.power_down()
    for relay in cfg.nortek_relays:
        lib8relind.set(cfg.nortek_stack, relay, 0)

    # Load the mission plan and pull out the configuration
    with open(cfg.mission_plan_file, 'rb') as f:
        config = tomllib.load(f)

    targets = config['target_depths']  # [m]
    atm_p = config['atm_pressure']  # [hPa]

    # We don't allow duplicates in the target depths
    targets = sorted(list(set(targets)))

    logging.info(f'Target calibration depths are: {targets} m')

    # Things that will be controlled
    sphere_lines = lines.Lines(db, use_steps=True)
    p = adec_platform.Platform()

    # Pause until we're in the water
    # while not db.in_water(cfg.recent_period):
    #     logging.info('ADEC not in water, checking again in %d s', cfg.in_water_recheck)
    #     sleep(cfg.in_water_recheck)

    # Find and run a nortek - we need this for depth information
    logging.info('Searching for a Nortek to provide depth data')
    db.add_message_data('Searching for depth N')
    depth_nortek_relay = None

    loop_count = 0
    while not depth_nortek_relay:
        loop_count += 1
        for relay in cfg.nortek_relays:
            logging.info('Turning on Nortek relay %d ', relay)
            db.add_message_data(f'N {relay} on')
            lib8relind.set(cfg.nortek_stack, relay, 1)
            sleep(cfg.nortek_wakeup_time)  # * loop_count)  # give more time if we have tried before
            ip = utils.get_nortek_ip()
            if len(ip):
                logging.info('Using nortek on relay %d for depth data', relay)
                db.add_message_data(f'Using {relay} for depth')
                sig100 = subprocess.Popen([sys.executable, cfg.run_nortek_program, ip[0]])
                # TODO: the subprocess could fail without starting a nortek, so need
                # to cope with that.
                depth_nortek_relay = relay
                break
            else:
                lib8relind.set(cfg.nortek_stack, relay, 0)
        if not depth_nortek_relay:
            logging.info('Did not find a Nortek for depth, trying again in %d s', cfg.nortek_recheck)
            db.add_message_data(f'No N for depth: {cfg.nortek_recheck} s')
            sleep(cfg.nortek_recheck)

    if depth_nortek_relay is None:
        logging.error('Did not find a nortek to provide depth data')
        db.add_message_data('No N for depth')

    while True:
        depth_mean, depth_std = db.depth_stats(cfg.depth_over, atm_p)
        depth_now = db.depth_now(cfg.max_age, atm_p)

        if depth_now is None:
            logging.info('No recent depth information available, waiting')
            # db.add_message_data('No recent depth information available, waiting')
            activity.set(state.WAITING)
            if not disable_winch:
                sphere_lines.stow()  # we don't know the depth, so do this to be sure
            # p.goto_position('retract')
            sleep(cfg.wait_shallow)
            continue

        if activity == state.WAITING and not db.in_water(cfg.recent_period):
            logging.info('ADEC not in water, waiting')
            logging.info(db.depth_now(cfg.max_age, 1000))
            if not disable_winch:
                sphere_lines.stow()
            # p.goto_position('retract')
            sleep(cfg.in_water_recheck)
            continue

        if activity == state.WAITING and depth_now < cfg.shallow_depth:
            logging.info('At shallow depth (%.1f m), waiting', depth_now)
            # db.add_message_data(f'At shallow depth ({depth_now:.1f} m), waiting')
            if not disable_winch:
                sphere_lines.stow()
            # p.goto_position('retract')
            activity.set(state.WAITING)
            sleep(cfg.wait_shallow)
            continue

        if activity == state.WAITING:
            if (np.any(abs(depth_mean - targets) < cfg.depth_tol)) & (depth_std <= cfg.std_tol):
                logging.info('Reached and holding at a calibration depth (std = %.1f m)', depth_std)
                # db.add_message_data(
                #  f'Reached and holding at a calibration depth (std = {depth_std:.1f} m)'
                # )
                activity.set(state.CALIBRATING)
            else:
                logging.info('At deep depth (%.1f m), waiting', depth_now)
                # db.add_message_data(f'At deep depth ({depth_now:.1f} m), waiting')
                sleep(cfg.wait_deep)
                continue

        if activity == state.CALIBRATING:
            logging.info('Calibrating')
            # db.add_message_data('Calibrating')

            if not disable_winch:
                sphere_lines.deploy()
            # p.goto_position('calibrate')

            # Which target depth are we at?
            target = [t for t in targets if abs(t-depth_mean) < cfg.depth_tol]

            if target:
                tt = target[0]  # only work with the first target depth
                logging.info('Starting calibration at requested depth of %.1f m '
                             '(true depth is %.1f m)', tt, depth_now)
                db.add_message_data(f'S CAL at {tt:.1f} m ')

                # to ensure we don't calibrate at this depth again
                targets.remove(tt)

                # do cal process

                # First one to calibrate is the one that is already on (it is
                # being used to obtain depth and currents), so put it first
                # in the list
                nortek_relays = cfg.nortek_relays
                nortek_relays.remove(depth_nortek_relay)
                nortek_relays.insert(0, depth_nortek_relay)

                # work through all available norteks
                for relay in cfg.nortek_relays:
                    if relay != depth_nortek_relay:
                        logging.info('Turning on Nortek relay %d ', relay)
                        lib8relind.set(cfg.nortek_stack, relay, 1)
                        sleep(cfg.nortek_wakeup_time)
                    else:
                        logging.info('Nortek to calibrate (on relay %d) is already on '
                                     '(being used for depth)', relay)
                    ip = utils.get_nortek_ip()

                    if len(ip) > 0:
                        logging.info('Calibrating Nortek at IP %s', ip[0])
                        db.add_message_data('Cal N')
                        # run the separate nortek program
                        sig100 = subprocess.Popen([sys.executable, cfg.run_nortek_program, ip[0]])
                        # wait for the nortek to start pinging
                        sleep(15)

                        #logging.info('Simulating beam mapping - pausing for 20 s')
                        #sleep(300)
                        p.beam_map(10, 10)

                        # nicely shutdown the nortek
                        sig100.send_signal(signal.SIGINT)
                        sleep(5)
                    else:
                        logging.error('No Nortek found on relay %d', relay)

                    # then turn the power off
                    logging.info('Turning off Nortek relay %d', relay)
                    lib8relind.set(cfg.nortek_stack, relay, 0)

                logging.info('Calibration at %.1f m completed. '
                             '%d calibration depths remaining', tt, len(targets))
                db.add_message_data(f'Cal done at {tt:.1f} m')

                # Turn on the nortek that provides depth and start it running
                lib8relind.set(cfg.nortek_stack, depth_nortek_relay, 1)
                sleep(cfg.nortek_wakeup_time)
                ip = utils.get_nortek_ip()
                if len(ip):
                    sig100 = subprocess.Popen([sys.executable, cfg.run_nortek_program, ip[0]])
                    sleep(60)  # wait for nortek to start sending out depth info
                else:
                    logging.error('Did not refind the nortek that provides depth data')
                    db.add_message_data('No d N found')

                # go back to waiting after the calibration.
                activity.set(state.WAITING)


def cleanup():
    if sig100:
        sig100.send_signal(signal.SIGINT)
        sleep(5)
        nortek.turn_all_off()

    if db:
        logging.info('Closing database connection')
        db.close()

    logging.info('Ending the controller program')


if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'controller', level=logging.INFO)

    try:
        logging.info('Starting the controller program')
        main()
    except KeyboardInterrupt:
        logging.info('Caught keyboard interrupt')
    except Exception as err:
        tb = traceback.format_exception(err)
        logging.error(''.join(tb).replace('\n', ' '))
    finally:
        cleanup()
