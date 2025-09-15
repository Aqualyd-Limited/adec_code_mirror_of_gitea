"""Communicate with a Nortek Signature100."""

import sys
import socket
import requests
from time import sleep
from collections import namedtuple
import struct
import logging
import csv
from datetime import datetime, timezone
import numpy as np
import utils
import cfg
import lib8relind

def turn_all_off():
    logging.info('Turning all Nortek relays off')
    for relay in cfg.nortek_relays:
        lib8relind.set(cfg.nortek_stack, relay, 0)


class nortekControl:
    """Control a Nortek Signature100."""

    def __init__(self, ipaddr):
        self.n = None
        self.db = utils.database(cfg.db_file)
        self.echodata_f = None
        self.ipaddr = ipaddr

    def run(self):
        """Run the Nortek Signature100."""

        # TODO: this code might not be necessary as we've already done this
        # as part of turning on a Nortek
        # Check that the given ip address is a Nortek.
        try:
            logging.info('Checking that a device is at IP %s', self.ipaddr)
            r = requests.get('http://' + self.ipaddr, timeout=10)
        except requests.exceptions.ConnectTimeout:
            logging.error('Device at IP %s did not respond to http request, exiting', self.ipaddr)
            sys.exit(-1)

        if 'Nortek' in str(r.content):
            logging.info('Nortek confirmed at {}'.format(self.ipaddr))
        else:
            logging.error('Device at IP address %s is not a Nortek, exiting',  self.ipaddr)
            sys.exit(-1)

        # Get the deployment plan
        try:
            with open(cfg.deploy_file, 'r') as f:
                config = [line.strip() for line in f if not line[0] == '#']
        except OSError:
            logging.error('Failed to load configuration file: {}.'.format(cfg.deploy_file))
            sys.exit(-1)

        # Connect to the Nortek
        logging.info('Connecting to {}'.format(self.ipaddr))
        self.n = nortekComms(self.ipaddr, cfg.nortek_port)
        sleep(0.5)
        self.db.add_message_data(f'Connected to Nortek with serial {self.n.serial}')

        # Start the process of configuring it and starting to ping
        # force to the command state just to be sure
        logging.info('Changing to command mode')
        self.n.interrupt()
        self.n.send('MC')
        sleep(0.5)

        self.n.setdatetime()
        sleep(0.5)

        # Send the calibration configuration
        logging.info('Sending configuration')
        for line in config:
            self.n.send(line)
            sleep(0.5)
            self.n.recv()

        # Start pinging
        logging.info('Starting pinging')
        self.n.send('START')
        sleep(0.5)
        self.n.recv()
        sleep(3)  # wait for all of GETALL to be received

        self.echodata_f = open(cfg.echo_file, mode='a', newline='')
        self.echodata = csv.writer(self.echodata_f)

        avg_cur = utils.average_currents(cfg.current_average_over)

        self.db.add_message_data('Started pinging')

        # receive data
        while True:
            r = self.n.recv()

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
                                self.db.add_ping_metadata(record)
                                # write r[3] to a txt file
                                h = [*[utils.make_iso8601(record), record.frequency,
                                       record.serial_number], *r[3]]
                                self.echodata.writerow(h)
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
                                    self.db.add_current_data(record, depth, vel_east,
                                                             vel_north, vel_up1, vel_up2)
                            case _:
                                logging.info('Unexpected message type '
                                             ' received 0x{:x}'.format(header.data_series_id))
                case 'timeout':
                    logging.info('Timed out waiting for data from Nortek')
                case _:
                    logging.info('Unknown data received')

    def finish(self):
        """End nicely."""
        # end the data collection and turn off

        if self.n is not None:
            logging.info('Interrupting Nortek')
            self.n.interrupt()

            self.n.send('MC')
            sleep(0.5)
            self.n.recv()

            self.n.send('POWERDOWN')  # only works in COMMAND mode
            sleep(0.5)
            self.n.recv()  # should be a 3 line response

            self.db.add_message_data('Stopped pinging')

            logging.info('Closing network connection to Nortek')
            self.n.close()

            logging.info('Closing echodata file')
            self.echodata_f.close()

            logging.info('Closing database connection')
            self.db.close()


class nortekComms:
    """Communicate with a Nortek Signature100."""

    state_t = namedtuple('state',
                         ['mode', 'deptime', 'meastime', 'currtime', 'wakeup', 'intproc'],
                         defaults=['', '', '', '', '', ''])

    header_t = namedtuple('header', ['header_size', 'data_series_id', 'family_id',
                                     'data_size', 'data_checksum', 'header_checksum'])

    echosounder_t = namedtuple('echosounder', ['version', 'offset_of_data', 'config_bit_mask',
                                               'serial_number',
                                               'year', 'month', 'day', 'hour', 'minute',
                                               'second', 'microseconds',
                                               'speed_of_sound', 'temperature', 'pressure',
                                               'heading', 'pitch', 'roll',
                                               'number_of_cells', 'cell_size', 'blanking',
                                               'nom_corr', 'temp_press_sensor',
                                               'batt_voltage',
                                               'mag_x', 'max_y', 'mag_z',
                                               'acc_x', 'acc_y', 'acc_z',
                                               'frequency',
                                               'data_set_desc', 'transmitted_energy',
                                               'vel_scaling', 'power_level', 'mag_temp',
                                               'rtc_temp', 'error_status', 'extended_status',
                                               'status', 'ensemble_counter'])

    velocity_t = namedtuple('velocity', ['version', 'offset_of_data', 'config_bit_mask',
                                         'serial_number',
                                         'year', 'month', 'day', 'hour', 'minute',
                                         'second', 'microseconds',
                                         'speed_of_sound', 'temperature', 'pressure',
                                         'heading', 'pitch', 'roll',
                                         'data_dims', 'cell_size', 'blanking',
                                         'nom_corr', 'temp_press_sensor',
                                         'batt_voltage',
                                         'mag_x', 'max_y', 'mag_z',
                                         'acc_x', 'acc_y', 'acc_z',
                                         'ambiguity_velocity',
                                         'data_set_desc', 'transmitted_energy',
                                         'vel_scaling', 'power_level', 'mag_temp',
                                         'rtc_temp', 'error_status', 'extended_status',
                                         'status', 'ensemble_counter'])

    def __init__(self, addr, port):
        self.addr = addr
        self.port = port
        self.connect()

    def connect(self):
        """Connect (or reconnect) to the socket."""
        self.socket = socket.create_connection((self.addr, self.port), timeout=3)
        self.socket.settimeout(3)

        sleep(0.2)
        self.recv()  # asks for username
        self.send('nortek')

        sleep(0.2)
        self.recv()  # asks for password
        self.send('')

        sleep(0.2)
        r = self.recv()  # tells us the Nortek serial number
        self.serial = r[1].partition('Nortek ')[2].partition(' Command Interface')[0]

    def __repr__(self):
        """Provide string representation."""
        s = f'Serial number: {self.serial}\n' +\
            f'{self.socket}'
        return s

    def setdatetime(self):
        """Set Nortek time to same as computer."""
        self.send(f'SETCLOCKSTR,TIME="{datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")}"')
        self.recv()

    def interrupt(self):
        """Wake up the processor."""
        self.send('K1W%!Q')
        sleep(3)
        self.recv()

    def getstate(self):
        """Get state of machine."""
        self.send('GETSTATE')
        sleep(2)
        r = self.recv()
        if len(r) > 0:
            return nortekComms.state_t._make(r.split(','))._asdict()

    def recv(self):
        """Receive data from the Nortek (or timeout)."""
        try:
            r = self.socket.recv(8196)  # enough for GETALL's reply (a little over 4300 bytes)
        except TimeoutError:
            return ('timeout', None)

        # The data can be in response to a command or it can be real data.
        if len(r) > 0:
            if r[0] == 0xA5:  # real data
                return ('data',) + self.parseData(r)
            elif r[0] <= 127:  # response from a command
                if len([b for b in r if b > 127]) == 0:
                    t = r.decode('ASCII').strip().replace('\n', '|').replace('\r', '|')
                    logging.info('Response: {}'.format(t))
                else:
                    logging.warning('Received non-ASCII data when expecting text')
                    t = ''
                return ('text', t)
            else:
                logging.warning(f'Unknown data of id 0x{r[0]:x}')

        return ('none', None)

    def send(self, msg):
        """Send a command to the Nortek."""
        logging.info('Sending: {}'.format(msg))
        self.socket.sendall(bytearray(msg+'\r\n', 'ASCII'))

    def close(self):
        """Close the communication channel."""
        # self.socket.shutdown(self.socket.SHUT_RDWR) # not necessary?
        self.socket.close()

    def parseData(self, data):
        """Extract data from the Nortek message."""
        # parse out the header
        i = 0
        h1 = struct.unpack('BBB', data[1:4])
        if h1[0] == 10:
            h2 = struct.unpack('<HHH', data[4:10])
            i = 10
        else:  # is 12
            h2 = struct.unpack('<IHH', data[4:12])
            i = 12
        header = self.header_t._make(h1 + h2)

        # parse out the common data
        common = data[i:i+header.data_size]
        echoes = []

        match header.data_series_id:
            case 0xA0:  # string data
                return header, common.decode('ASCII').strip().splitlines()
            case 0x23 | 0x24:
                logging.info('Received raw echosounder data')
            case 0x1c:  # echosounder
                c1 = struct.unpack('<BBHI6BHHhLHhhHHHBBH 6h 3H bb hh HHII', common[:76])

                d = self.to_physical_units(self.echosounder_t._make(c1)._asdict())
                d['frequency'] /= 10  # [kHz]
                c = self.echosounder_t(**d)  # put back into a namedtuple

                # And then read in the echo data
                di = c.offset_of_data
                echoes = struct.unpack(f'<{c.number_of_cells}h',
                                       common[di:(di+2*c.number_of_cells)])
                echoes = [e/100 for e in echoes]  # convert to dB

                return header, c, echoes
            case 0x16:  # velocity data
                c1 = struct.unpack('<BBHI6BHHhLHhhHHHBBH 6h 3H bb hh HHII', common[:76])

                d = self.to_physical_units(self.velocity_t._make(c1)._asdict())
                # d['ambiguity_velocity'] /= ??  # [m/s]
                c = self.velocity_t(**d)  # put back into a namedtuple

                # And then sort out the velocities, etc.
                coord_sys = c.data_dims >> 10 & 0b11  # bits 10 and 11
                num_beams = c.data_dims >> 12 & 0b1111  # bits 12 to 15
                num_cells = c.data_dims & 1023  # bits 0 to 9
                has_velocity = c.config_bit_mask >> 5 & 0b1
                # has_amplitude = c.config_bit_mask >> 6 & 0b1
                # has_correlation = c.config_bit_mask >> 7 & 0b1
                # has_altimeter = c.config_bit_mask >> 8 & 0b1
                # has_altimeter_raw = c.config_bit_mask >> 9 & 0b1
                # has_AST = c.config_bit_mask >> 10 & 0b1
                # has_AHRS = c.config_bit_mask >> 12 & 0b1
                # has_percent_good = c.config_bit_mask >> 13 & 0b1
                # has_std = c.config_bit_mask >> 14 & 0b1

                di = c.offset_of_data
                if has_velocity:
                    if coord_sys != 0:
                        logging.warning('Currents coordinate system is not "ENU"')
                    num_values = num_beams*num_cells

                    vel = struct.unpack(f'<{num_values}h', common[di:di+2*num_values])
                    v = np.array(vel).astype(float).reshape(num_beams, num_cells).T
                    # convert to m/s
                    v *= np.power(10.0, c.vel_scaling)
                return header, c, v, self.calc_range(num_cells, c)
            case _:
                logging.info(f'Received unsupported data_series_id = 0x{header.data_series_id:x}')
                return (None,)

        return (None,)

    def calc_range(self, num_cells, c):
        """Calculate a range vector for the echosounder or current data."""
        blanking_scale = 0.001  # mm to m
        if c.status & 0b10:
            blanking_scale = 0.01  # cm to m
        # Nortek software looks to set the range to the furtherest away part of the cell,
        # so copy that there.
        return np.arange(num_cells) * c.cell_size + c.blanking*blanking_scale + c.cell_size

    def to_physical_units(self, d):
        """Convert to physical units in common record."""
        # convert to physical units
        d['year'] += 1900
        d['month'] += 1
        d['microseconds'] *= 100  # [microseconds]
        d['speed_of_sound'] *= 0.1  # [m/s]
        d['temperature'] *= 0.01  # [degC]
        d['pressure'] *= 0.1  # [hPa]
        d['heading'] *= 0.01  # [deg]
        d['pitch'] *= 0.01  # [deg]
        d['roll'] *= 0.01  # [deg]
        d['cell_size'] *= 0.001  # [m]
        d['batt_voltage'] *= 0.1  # [V]
        d['temp_press_sensor'] = d['temp_press_sensor']/5 - 4  # [degC]
        d['acc_x'] /= 16384  # [g]
        d['acc_y'] /= 16384  # [g]
        d['acc_z'] /= 16384  # [g]
        d['mag_temp'] /= 1000  # [degC]
        d['rtc_temp'] /= 100  # [degC]

        return d
