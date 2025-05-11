"""Log system information."""

from time import sleep
import traceback
import cfg
import utils
import logging
from sense_hat import SenseHat
from ina260 import INA260

db = None

def run():
    logging.info('Configuring internal environmental sensors')
    sense = SenseHat()
    sense.set_imu_config(True, True, True)

    ina = INA260()
    ina.reset_chip()

    while True:
        h = sense.get_humidity()
        t = sense.get_temperature()
        p = sense.get_pressure()

        o = sense.get_orientation()

        v = ina.voltage()
        i = ina.current()

        logging.info('Storing data to database')
        db.add_environment_data(v, i, t, h, p, o['pitch'], o['roll'], o['yaw'])

        sleep(cfg.environmental_interval)

def cleanup():
    if db:
        logging.info('Closing database connection')
        db.close()

    logging.info('Ending env program')


if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'env', level=logging.INFO)

    try:
        logging.info('Starting env program')

        logging.info('Opening database')
        db = utils.database(cfg.db_file)

        run()
    except KeyboardInterrupt:
        logging.info('Caught keyboard interrupt')
    except Exception as err:
        tb = traceback.format_exception(err)
        logging.error(''.join(tb).replace('\n', ' '))
    finally:
        cleanup()


