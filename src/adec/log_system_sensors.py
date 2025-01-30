"""Log system information."""

from time import sleep
import utils
from sense_hat import SenseHat

sense = SenseHat()
sense.set_imu_config(True, True, True)

# TODO
# catch exceptions and restart the loop
# log to logger
# cope with set_imu_config() failing sometimes
# make loggin interval a variable


while True:
    h = sense.get_humidity()
    t = sense.get_temperature()
    p = sense.get_pressure()

    o = sense.get_orientation()

    utils.db.add_system_data(t, h, p, o['pitch'], o['roll'], o['yaw'])

    sleep(5)



