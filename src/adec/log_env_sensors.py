"""Log system information."""

from time import sleep
import sys
import cfg
import utils
import logging
import signal
from sense_hat import SenseHat
from ina260 import INA260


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
    
    # ina = INA260()
    # ina.reset_chip()

    while True:
        h = sense.get_humidity()
        t = sense.get_temperature()
        p = sense.get_pressure()

        o = sense.get_orientation()

        # v = ina.voltage()
        # i = ina.current()
        v = 0.0
        i = 0.0

        logging.info('Stored data to database')
        utils.db.add_environment_data(v, i, t, h, p, o['pitch'], o['roll'], o['yaw'])

        sleep(cfg.environmental_interval)


if __name__ == "__main__":

    try:
        signal.signal(signal.SIGINT, signal_handler)
        utils.setupLogging(cfg.logDirectory, 'env')
        main()
    except Exception as e:
        logging.info('Caught exception: "%s"', e)

    logging.info('Ending due to exception')
    finish()


