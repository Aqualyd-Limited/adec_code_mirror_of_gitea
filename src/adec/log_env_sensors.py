"""Log system information."""

from time import sleep
import traceback
import cfg
import utils
import logging
from ina260 import INA260  # ADEC power supply current and voltage sensor (ala, battery)

# At some point the ADEC internal environment sensors will be
# upgraded and the sense hat sensors removed. This code is in preparation
# for that.
use_sense = True
if use_sense:
    from sense_hat import SenseHat
else:
    # Refer to the Adafruit docs for the BNO085 IMU sensor breakout board on how
    # to install these Python packages
    import board
    import busio
    from math import atan2, asin, degrees
    from adafruit_bno08x import BNO_REPORT_ROTATION_VECTOR
    from adafruit_bno08x.i2c import BNO08X_I2C

    # The temp, pressure, and humidity sensor
    # Install the Pimoroni bme680 library at https://github.com/pimoroni/bme680-python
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
    if use_sense:
        sense = SenseHat()
        sense.set_imu_config(True, True, True)
    else:
        bno = BNO08X_I2C(busio.I2C(board.SCL, board.SDA))
        bno.enable_feature(BNO_REPORT_ROTATION_VECTOR)
        sleep(0.5)  # wait for things to start up

        bme = bme680.BME680(bme680.I2C_ADDR_SECONDARY)
        bme.set_humidity_oversample(bme680.OS_2X)
        bme.set_pressure_oversample(bme680.OS_4X)
        bme.set_temperature_oversample(bme680.OS_8X)
        bme.set_filter(bme680.FILTER_SIZE_3)

    ina = INA260()
    ina.reset_chip()

    while True:
        if use_sense:
            h = sense.get_humidity()
            t = sense.get_temperature()
            p = sense.get_pressure()

            o = sense.get_orientation()

            v = ina.voltage()
            i = ina.current()

            logging.info('Storing data to database')
            db.add_environment_data(v, i, t, h, p, o['pitch'], o['roll'], o['yaw'])
        else:
            (roll, pitch, yaw) = quaternion_to_euler(*bno.quaternion)
            bme.get_sensor_data()

            logging.info('Storing data to database')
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


