"""Log system information."""

from time import sleep
import sys
import cfg
import utils
import logging
import signal
from sense_hat import SenseHat

# TODO
# add in battery voltage and current sensor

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

        v = 0.0  # [V]
        i = 0.0 * 1e-3  # [A]

        logging.info('Stored data to database')
        utils.db.add_environment_data(t, v, i, h, p, o['pitch'], o['roll'], o['yaw'])

        sleep(cfg.environmental_interval)


if __name__ == "__main__":

    try:
        signal.signal(signal.SIGINT, signal_handler)
        utils.setupLogging(cfg.logDirectory, 'ENV')
        main()
    except Exception as e:
        logging.info('Caught exception: "%s"', e)

    logging.info('Ending due to exception')
    finish()


