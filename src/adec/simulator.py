import logging
import utils
import cfg
import sys
import numpy as np
from time import sleep, monotonic
import matplotlib.pyplot as plt

def main(args):

    utils.setupLogging(cfg.logDirectory, 'simulator', level=logging.INFO)


    # Simulator for ADEC depth

    # have a depth profile and write to the currents database table at set intervals
    # with the depths.

    db = utils.database(cfg.db_file)

    # profile is a list of tuples. Each tuple has a time since start [s] and
    # a depth value [m]]
    profile = [(0.0, -10), (60, -10), (61, 0), (125, 10),
               (200, 100), (400, 105), (600, 30), (650, 0.0)]

    # interpolate the profile to the requirement measurement interval
    m_interval = 10.0  # [s]

    profile_t, profile_d = zip(*profile)

    depths = np.interp(np.arange(profile_t[-1]+m_interval, step=m_interval), profile_t, profile_d)

    # insert data to the database as if the ADEC was being used
    timer = monotonic()
    for d in depths:
        t = monotonic() - timer
        logging.info('At time %.0f s, depth = %.1f m', t, d)
        r = 1  # how we get the Nortek timestamps


        # dt, r.serial_number, r.frequency, r.pressure,
        #        r.pitch, r.roll, r.heading, r.batt_voltage)
        # r = XXXX
        #db.add_ping_metadata(r):

        sleep(m_interval)

    db.close()

    return 0

if __name__ == '__main__':

    sys.exit(main(sys.argv))
