"""Log system information."""

from time import sleep
import traceback
import cfg
import utils
import logging

# The voltage and current sensor
from ina260 import INA260

# The IMU sensor
import board
import busio
from math import atan2, asin, degrees
from adafruit_bno08x import BNO_REPORT_ROTATION_VECTOR
from adafruit_bno08x.i2c import BNO08X_I2C

# The temp, pressure, and humidity sensor
import bme680

def quaternion_to_euler(q_x, q_y, q_z, q_w):
    # x-axis rotation
    roll = atan2(2.*(q_w*q_x + q_y*q_z), 1.0-2.0*(q_x**2 + q_y**2))
    # y-axis rotation
    pitch = asin(2.0*(q_w*q_y - q_z*q_x))
    # z-axis rotation
    yaw = atan2(2.0*(q_w*q_z + q_x*q_y), 1.0-2.0*(q_y**2 + q_z**2))
    
    return degrees(roll), degrees(pitch), degrees(yaw)


db = None

def run():
    logging.info('Configuring internal environmental sensors')

    bno = BNO08X_I2C(busio.I2C(board.SCL, board.SDA))
    bno.enable_feature(BNO_REPORT_ROTATION_VECTOR)
    sleep(0.5)  # wait for things to start up

    ina = INA260()
    ina.reset_chip()

    bme = bme680.BME680(bme680.I2C_ADDR_SECONDARY)
    bme.set_humidity_oversample(bme680.OS_2X)
    bme.set_pressure_oversample(bme680.OS_4X)
    bme.set_temperature_oversample(bme680.OS_8X)
    bme.set_filter(bme680.FILTER_SIZE_3)

    while True:
        logging.info('Storing data to database')
        
        (roll, pitch, yaw) = quaternion_to_euler(*bno.quaternion)
        bme.get_sensor_data()
        db.add_environment_data(ina.voltage(),
                                ina.current(), 
                                bme.data.temperature,
                                bme.data.humidity,
                                bme.data.pressure,
                                pitch, roll, yaw)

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


