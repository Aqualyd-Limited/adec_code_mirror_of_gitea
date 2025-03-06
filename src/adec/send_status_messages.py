"""Send status messages to the surface using the acoustic modem."""

import sys
import serial
import signal
from time import sleep
import sqlite3
import utils
import cfg
import logging


def signal_handler(sig, fname):
    """Catch signals."""
    logging.info('Caught signal to end')
    finish()
    sys.exit(0)


def finish():
    logging.info('Closing modem serial port')
    # ser.close()
    # db.close()


def main():
    with serial.Serial(cfg.modem_port, baudrate=9600) as ser:
        logging.info('Connected to acoustic modem on port %s', cfg.modem_port)
        db = sqlite3.connect(cfg.db_file)
        while True:
            # Get status info from the database
            for row in db.execute('SELECT datetime, current, temperature, humidity '
                                  'FROM environment ORDER BY datetime DESC LIMIT 1'):
                env_datetime = row[0]  # Use a shorter datetime format here!
                env_current = row[1]
                env_temp = row[2]
                env_humidity = row[3]

            for row in db.execute('SELECT datetime, temperature, salinity '
                                  'FROM ct ORDER BY datetime DESC LIMIT 1'):
                ct_temp = row[1]
                ct_salinity = row[2]

            for row in db.execute('SELECT datetime, depth, vel_east, vel_north '
                                  'FROM currents ORDER BY datetime DESC LIMIT 1'):
                adcp_depth = row[1]
                adcp_east = row[2]
                adcp_north = row[3]

            for row in db.execute('SELECT datetime, mode ORDER BY datetime DESC LIMIT 1'):
                adec_mode = row[1]  # convert to a number of each mode state

            msg = f'{env_datetime},'\
                  f'{env_current:.1f},{env_temp:.1f},{env_humidity:.0f},'\
                  f'{ct_temp:.1f},{ct_salinity:.1f},'\
                  f'{adcp_depth:.1f},{adcp_east:.1f},{adcp_north:.1f},'\
                  f'{adec_mode}'

            # Send it
            logging.debug(msg)
            ser.write(msg.encode('ASCII'))

            sleep(cfg.status_interval)


if __name__ == "__main__":
    try:
        signal.signal(signal.SIGINT, signal_handler)
        utils.setupLogging(cfg.logDirectory, 'status', level=logging.DEBUG)
        main()
    except Exception as e:
        logging.info('Caught exception: "%s"', e)

    logging.info('Ending due to exception')
    finish()
