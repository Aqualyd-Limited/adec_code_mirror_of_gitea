"""Control a Nortek Signature100 for echosounder calibration."""

import sys
import requests
from time import sleep
import logging
from datetime import datetime
import signal
from pathlib import Path

import globals  # gets us db and file paths
import nortek_comms

global n  # the Nortek communication class instance


def signal_handler(sig, frame):
    """Catch signals."""
    logging.info('Caught signal to end')

    # end the data collection and turn off
    logging.info('Interrupting Nortek')
    n.interrupt()

    n.send('MC')
    sleep(0.5)
    n.recv()

    n.send('POWERDOWN')  # only works in COMMAND mode
    sleep(0.5)
    n.recv()  # should be a 3 line response

    logging.info('Closing network connection to Nortek')
    n.close()

    globals.db.close()

    sys.exit(0)


def main():
    """Run the Nortek Signature100."""
    signal.signal(signal.SIGINT, signal_handler)

    setupLogging(globals.logDirectory, 'nortek')

    args = sys.argv[1:]

    # These will come from the command line.
    ipaddr = '192.168.1.192'
    port = 9001

    # Get the deployment plan
    try:
        with open(globals.deploy_file, 'r') as f:
            config = [line.strip() for line in f if not line[0] == '#']
    except OSError:
        logging.error('Failed to load configuration file.')

    r = requests.get('http://' + ipaddr)
    if 'Nortek' in str(r.content):
        logging.info('Nortek found')
    else:
        logging.error('No Nortek found')

    # Connect to Nortek
    logging.info('Connecting to {}'.format(ipaddr))
    global n
    n = nortek_comms.nortekComms(ipaddr, port)
    sleep(0.5)

    # force to the command state just to be sure
    logging.info('Changing to command mode')
    n.interrupt()
    n.send('MC')
    sleep(0.5)

    n.setdatetime()
    sleep(0.5)

    # Send the calibration configuration
    logging.info('Sending configuration')
    for line in config:
        n.send(line)
        sleep(0.5)
        n.recv()

    # Start pinging
    logging.info('Starting pinging')
    n.send('START')
    sleep(0.5)
    n.recv()
    sleep(3)  # wait for all of GETALL to be received

    # receive data
    while True:
        r = n.recv()

        dtype = r[0]
        match dtype:
            case 'none':
                logging.info('Nothing returned')
            case 'text':
                txt = r[1]
                if txt[0] == '$':  # telemetry data in NMEA form
                    logging.info('Telemetry data: {}'.format(txt))
                else:  # most likely a response to commands
                    logging.info('Response: {}'.format(txt))
            case 'data':
                header = r[1]
                match header.data_series_id:
                    case 0xA0:  # strings
                        for line in r[2]:
                            logging.info('Received: {}'.format(line))
                    case 0x1C:  # echosounder record
                        record = r[2]
                        # echodata = r[3]
                        logging.info('Received data for freq {}'.format(record.frequency))
                        globals.db.add_ping_metadata(record)
                        # write echo data to a txt file
                    case _:
                        logging.info('Unexpected message type '
                                     ' received 0x{:x}'.format(header.data_series_id))
            case 'timeout':
                logging.info('Timed out waiting for data from Nortek')
            case _:
                logging.info('Unknown data received')


def setupLogging(log_dir, label):
    """Set up info, warning, and error message logger to a file and to the console."""
    now = datetime.utcnow()
    logger_filename = Path(log_dir)/Path(now.strftime('log_' + label + '-%Y%m%d-T%H%M%S.log'))
    logger = logging.getLogger('')
    logger.setLevel(logging.INFO)

    logger.handlers.clear()

    formatter = logging.Formatter('%(asctime)s %(levelname)s: %(message)s')

    # A logger to a file that is changed periodically
    rotatingFile = logging.FileHandler(logger_filename)
    rotatingFile.setFormatter(formatter)
    logger.addHandler(rotatingFile)

    # add a second output to the logger to direct messages to the console
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    logging.info('Log files are in ' + str(log_dir))


if __name__ == "__main__":
    # try:
    main()
    # except Exception as e:
    #    print(e)

    logging.info('Closing network connection to Nortek')
    n.close()

    globals.db.close()

    sys.exit(0)
