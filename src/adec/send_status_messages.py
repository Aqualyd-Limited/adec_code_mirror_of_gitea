"""Send status messages to the surface using the acoustic modem."""

from time import sleep
import traceback
import serial
import sqlite3
import utils
import cfg
import logging

db = None  # database connection
ser = None  # serial port for modem

def run():
    while True:
        # Get status info from the database
        for row in db.execute('SELECT datetime, current, temperature, humidity '
                              'FROM environment ORDER BY datetime DESC LIMIT 1'):
            env_datetime = row[0]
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

        for row in db.execute('SELECT datetime, mode '
                              'FROM status ORDER BY datetime DESC LIMIT 1'):
            adec_mode = row[1]  # convert to a number for each mode state

        msg = f'{env_datetime},'\
              f'{env_current:.2f},{env_temp:.1f},{env_humidity:.0f},'\
              f'{ct_temp:.1f},{ct_salinity:.1f},'\
              f'{adcp_depth:.1f},{adcp_east:.1f},{adcp_north:.1f},'\
              f'{adec_mode}'

        # TODO: only use data if timestamps are recent
        # Send it
        logging.debug('Sending %d byte message: "%s"', len(msg), msg)
        ser.write(msg.encode('ASCII'))

        sleep(cfg.status_interval)

def cleanup():
    if db:
        logging.info('Closing database connection')
        db.close()

    if ser:
        logging.info('Closing connection to modem')
        ser.close()

    logging.info('Turning off modem')
    utils.modem_power(0) 

    logging.info('Ending status program')


if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'status', level=logging.DEBUG)

    try:
        logging.info('Starting status program')

        logging.info('Turning on modem')
        utils.modem_power(1)  # turn on
        logging.info('Waiting for modem to power up')
        sleep(10)  # TODO Check if this is sufficient!

        logging.info('Connecting to acoustic modem on port %s', cfg.modem_port)
        ser = serial.Serial(port=cfg.modem_port, baudrate=9600)

        logging.info('Opening database')
        db = sqlite3.connect(cfg.db_file)

        run()
    except KeyboardInterrupt:
        logging.info('Caught keyboard interrupt')
    except Exception as err:
        tb = traceback.format_exception(err)
        logging.error(''.join(tb).replace('\n', ' '))
    finally:
        cleanup()
