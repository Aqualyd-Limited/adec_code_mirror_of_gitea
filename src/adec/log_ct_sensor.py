import traceback
import serial
from collections import namedtuple
import utils
import cfg
import logging
import SM16relind
import gsw

# Units of these are:
# conductivity: [mS/cm]
# temperature: [degC]
# conductance: [mS]

ct_measurement = namedtuple('ct_measurement', ['model', 'serial', 'conductivity', 'temperature',
                         'conductance', 'rawcond0', 'zamp', 'exrawtemp', 'inrawtemp',
                         'usedrange'])

# TODO
# Make serial port and baudrate configurable

db = None
ser = None

def run():
    while True:
        try:
            line = ser.readline().decode('ASCII').strip(' !%')
        except UnicodeDecodeError:
            logging.info('Unicode decode error - ignoring')
            continue

        if line.startswith('MEASUREMENT'):
            p = line.split()
            try:
                m = ct_measurement(int(p[1]), int(p[2]), float(p[4]), float(p[6]), float(p[8]),
                                    float(p[10]), float(p[12]), float(p[14]), float(p[16]),
                                    int(p[18]))
            except ValueError:
                logging.warning('Invalid data received: "%s"', m)
                continue

            logging.info('Data received')
            logging.debug('Received data: "%s"', line)

            logging.info('Storing to database')
            # Assumes we're at the sea surface.
            salinity = gsw.conversions.SP_from_C(m.conductivity, m.temperature, 0.0)
            db.add_ct_data(m.temperature, m.conductivity, salinity)
        else:
            logging.warning('Received unexpected data: "%s"', line)


def cleanup():
    if db:
        logging.info('Closing database connection')
        db.close()

    if ser:
        logging.info('Closing connection to ct sensor')
        ser.close()

    logging.info('Turning off CT sensor')
    rel = SM16relind.SM16relind(cfg.ct_stack)
    rel.set(cfg.ct_relay, 0)

    logging.info('Ending ct program')

if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'CT', logging.INFO)

    try:
        logging.info('Starting ct program')

        logging.info('Opening database')
        db = utils.database(cfg.db_file)

        logging.info('Turning on CT sensor')
        rel = SM16relind.SM16relind(cfg.ct_stack)
        rel.set(cfg.ct_relay, 1)

        logging.info('Connecting to CT sensor on port %s', cfg.ct_port)
        ser = serial.Serial(cfg.ct_port, baudrate=cfg.ct_baudrate, xonxoff=True)

        run()
    except KeyboardInterrupt:
        logging.info('Caught keyboard interrupt')
    except Exception as err:
        tb = traceback.format_exception(err)
        logging.error(''.join(tb).replace('\n', ' '))
    finally:
        cleanup()
