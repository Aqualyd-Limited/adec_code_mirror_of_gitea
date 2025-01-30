"""Log system information."""

from time import sleep
from datetime import datetime, timezone
import utils
from sense_hat import SenseHat

sense = SenseHat()
sense.set_imu_config(True, True, True)


while True:
    h = sense.get_humidity()
    t = sense.get_temperature()
    p = sense.get_pressure()

    pitch, roll, yaw = sense.get_orientation()

    utils.db.add_system_data(t, h, p, pitch, roll, yaw)

    sleep(5)



