import datetime as dt
import logging
import sys
from collections import namedtuple
from time import monotonic, sleep

import cfg
import numpy as np
import utils

data = namedtuple('data', ['year', 'month', 'day', 'hour', 'minute',
                    'second', 'microseconds', 'serial_number',
                    'frequency', 'pressure', 'pitch', 'roll',
                    'heading', 'batt_voltage'])


def main(args):

    # Simulator for ADEC depth

    # have a depth profile and write to the currents database table at set intervals
    # with the depths.

    db = utils.database(cfg.db_file)

    # profile is a list of tuples. Each tuple has a time since start [s] and
    # a depth value [m]]
    profile = [(0.0, 0), (60, 0), (125, 10),
               (200, 380), (600, 390), (700, 30), (800, 0.0)]

    # interpolate the profile to the requirement measurement interval
    m_interval = 10.0  # [s]

    profile_t, profile_d = zip(*profile)

    depths = np.interp(np.arange(profile_t[-1]+m_interval, step=m_interval), profile_t, profile_d)

    # insert data to the database as if the ADEC was being used
    timer = monotonic()
    for d in depths:
        t = monotonic() - timer
        logging.info('At relative time %.0f s, depth = %.1f m', t, d)

        p = utils.depth_to_pressure(d, 1020)  # [hPa] 1020 is atmospheric pressure on the day
        now = dt.datetime.utcnow()

        r = data(now.year, now.month, now.day, now.hour, now.minute,
            now.second, now.microsecond,
            '999999', 120.0, p, 0.0, 0.0, 0.0, 12.2
        )

        db.add_ping_metadata(r)
        # db.add_current_data(r, 10.0, 0.0, 0.0, 0.0, 0.0)

        sleep(m_interval)

    db.close()

    return 0


if __name__ == '__main__':

    utils.setupLogging(cfg.logDirectory, 'simulator', level=logging.INFO)

    sys.exit(main(sys.argv))
