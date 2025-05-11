"""Control a Nortek Signature100 for echosounder calibration."""

import sys
import requests
from time import sleep
import logging
import signal
import csv
import cfg  # gets us db and file paths
import utils
import nortek_comms
import sqlite3

global n  # the Nortek communication class instance
global echodata_f  # writes echo data to a file

db = utils.database(cfg.db_file)

def main():
    """Run the Nortek Signature100."""
    signal.signal(signal.SIGINT, signal_handler)

    if cfg.nortek_ip == '':
        logging.info('Searching network for Norteks')
        devices = utils.get_nortek_ip()
        if len(devices) == 0:
            logging.error('No Norteks found on the local network')
            sys.exit()
        if len(devices) > 1:
            logging.warning('More than one Nortek found on the local network')
        ipaddr = devices[0]  # choose the first one!
    else:
        ipaddr = cfg.nortek_ip

    # Check that the given ip address is a Nortek.
    r = requests.get('http://' + ipaddr)
    if 'Nortek' in str(r.content):
        logging.info('Nortek confirmed at {}'.format(ipaddr))
    else:
        logging.error('Nortek not responsing at {}'.format(ipaddr))

    # Get the deployment plan
    try:
        with open(cfg.deploy_file, 'r') as f:
            config = [line.strip() for line in f if not line[0] == '#']
    except OSError:
        logging.error('Failed to load configuration file: {}.'.format(cfg.deploy_file))
        sys.exit(0)

    # Connect to the Nortek
    logging.info('Connecting to {}'.format(ipaddr))
    global n
    n = nortek_comms.nortekComms(ipaddr, cfg.nortek_port)
    sleep(0.5)
    db.add_status_data(f'Connected to Nortek with serial {n.serial}')

    # Start the process of configuring it and starting to ping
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

    global echodata_f
    echodata_f = open(cfg.echo_file, mode='a', newline='')
    echodata = csv.writer(echodata_f)

    avg_cur = utils.average_currents(cfg.current_average_over)

    db.add_status_data('Started pinging')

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
                    # this is logged by the recv() call
                    # logging.info('Response: {}'.format(txt))
                    pass
            case 'data':
                header = r[1]
                if header is None:
                    logging.info('Received a None data message')
                else:
                    match header.data_series_id:
                        case 0xA0:  # strings
                            for line in r[2]:
                                logging.info('Received: {}'.format(line))
                        case 0x1C:  # echosounder record
                            record = r[2]
                            logging.info('Received echodata for {:.0f} kHz'.
                                         format(record.frequency))
                            db.add_ping_metadata(record)
                            # write r[3] to a txt file
                            h = [*[utils.make_iso8601(record), record.frequency,
                                   record.serial_number], *r[3]]
                            echodata.writerow(h)
                        case 0x16:  # velocity record
                            record = r[2]
                            logging.info('Received velocity data')
                            cur = avg_cur.add_currents(r[3])
                            if cur is not None:
                                logging.info('New average velocity data available')
                                # Store the most furtherest bin
                                depth = r[4][-1]
                                vel_east = cur[-1, 0]
                                vel_north = cur[-1, 1]
                                vel_up1 = cur[-1, 2]
                                vel_up2 = cur[-1, 3]
                                db.add_current_data(record, depth, vel_east,
                                                          vel_north, vel_up1, vel_up2)
                        case _:
                            logging.info('Unexpected message type '
                                         ' received 0x{:x}'.format(header.data_series_id))
            case 'timeout':
                logging.info('Timed out waiting for data from Nortek')
            case _:
                logging.info('Unknown data received')


def signal_handler(sig, frame):
    """Catch signals."""
    logging.info('Caught signal to end')
    finish()


def finish():
    """End nicely."""
    # end the data collection and turn off
    logging.info('Interrupting Nortek')
    n.interrupt()

    n.send('MC')
    sleep(0.5)
    n.recv()

    n.send('POWERDOWN')  # only works in COMMAND mode
    sleep(0.5)
    n.recv()  # should be a 3 line response

    db.add_status_data('Stopped pinging')

    logging.info('Closing network connection to Nortek')
    n.close()

    logging.info('Closing echodata file')
    echodata_f.close()

    logging.info('Closing database connection')
    db.close()

    sys.exit(0)


if __name__ == "__main__":
    try:
        utils.setupLogging(cfg.logDirectory, 'nortek')
        main()
    except Exception as e:
        print(e)

    logging.info('Closing network connection to Nortek')
    n.close()

    db.close()

    sys.exit(0)
