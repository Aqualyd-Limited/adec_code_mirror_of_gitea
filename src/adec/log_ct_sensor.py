import sys
import signal
import serial
from collections import namedtuple
from datetime import datetime, timezone
import utils
import cfg
import logging

ct_measurement = namedtuple('ct_measurement', ['model', 'serial', 'conductivity', 'temperature',
                         'conductance', 'rawcond0', 'zamp', 'exrawtemp', 'inrawtemp',
                         'usedrange'])

def signal_handler(sig, fname):
    """Catch signals."""
    logging.info('Caught signal to end')
    finish()
    sys.exit(0)

def finish():
    logging.info('Ending')
    rel.set(5, 0)
    utils.db.close()

# TODO
# Add try/catch around conversion to int and float and on decode()
# Make serial port and baudrate configurable

signal.signal(signal.SIGINT, signal_handler)
utils.setupLogging(cfg.logDirectory, 'CT')

# Turn on the CT sensor
logging.info('Turning on CT sensor')
import SM16relind
rel = SM16relind.SM16relind(0)
rel.set(5, 1)

def main():
    with serial.Serial('/dev/ttyUSB0', baudrate=9600, xonxoff=True) as ser:
        # Add a status message to database that logging has started
        logging.info('Connected to %s port', ser.name)
        while True:
            line = ser.readline().decode('ASCII').strip(' !%')

            if line.startswith('MEASUREMENT'):
                p = line.split()
                m = ct_measurement(int(p[1]), int(p[2]), float(p[4]), float(p[6]), float(p[8]),
                                   float(p[10]), float(p[12]), float(p[14]), float(p[16]),
                                   int(p[18]))
                timestamp = datetime.now(timezone.utc).isoformat(sep=' ')

                logging.info('Data received and stored to database')
                logging.debug('Received data: "%s"', m)

                # store in database here
                utils.db.add_ct_data(timestamp, m.temperature, m.conductivity)
            else:
                logging.warning('Received unexpected data: "%s"', line)

    logging.info('Turning off CT sensor')
    rel.set(5, 0)

if __name__ == "__main__":

    try:
        main()
    except Exception as e:
        logging.info('Caught exception: "%s"', e)

    logging.info('Ending due to exception')
    finish()
