"""Log system information."""

from time import sleep
import sys
import cfg
import utils
import logging
import signal
from sense_hat import SenseHat

# TODO
# catch exceptions and restart the loop
# log to logger
# cope with set_imu_config() failing sometimes
# make loggin interval a variable

def signal_handler(sig, fname):
    """Catch signals."""
    logging.info('Caught signal to end')
    finish()
    sys.exit(0)

def finish():
    utils.db.close()

def main():
    logging.info('Configuring internal environmental sensors')
    sense = SenseHat()
    sense.set_imu_config(True, True, True)

    while True:
        h = sense.get_humidity()
        t = sense.get_temperature()
        p = sense.get_pressure()

        o = sense.get_orientation()

        logging.info('Stored data to database')
        utils.db.add_system_data(t, h, p, o['pitch'], o['roll'], o['yaw'])

        sleep(5)


if __name__ == "__main__":

    try:
        signal.signal(signal.SIGINT, signal_handler)
        utils.setupLogging(cfg.logDirectory, 'ENV')
        main()
    except Exception as e:
        logging.info('Caught exception: "%s"', e)

    logging.info('Ending due to exception')
    finish()


