"""Utility code."""

from pathlib import Path
import sqlite3
import logging
import logging.handlers
from datetime import datetime, timezone
import numpy as np
import cfg
import os
import socket
import requests
import time
import shlex
from subprocess import Popen, PIPE
import lib8relind


def modem_power(state: bool):
    """Switch appropriate relay.
    
    Use True or 1 to turn on, False or 0 to turn off.
    """
    lib8relind.set(4, 6, state)


def get_ip_mac():
    """Get the IP address and MAC address of all devices on the local network."""
    if os.name == 'nt':
        # These four lines to get the IP address of the Ethernet connection
        # will be fragile, but coping with Windows is only for development
        # and testing, so that is ok...
        cmd = 'netsh interface ip show config name="Ethernet"'
        process = Popen(shlex.split(cmd), stdout=PIPE)
        out = process.communicate()[0].decode('ASCII').splitlines()
        ip = [o.split()[2] for o in out if 'IP Address' in o][0]
        cmd = f'arp -a -N {ip}'
    else:  # linux
        cmd = 'arp -i eth0'

    devices = {}
    process = Popen(shlex.split(cmd), stdout=PIPE)
    out = process.communicate()[0]
    lines = out.decode('ASCII').splitlines()
    for line in lines:
        ll = line.split()
        if len(ll) > 0:
            if ll[0][0].isdigit():
                ipaddr = ll[0]
                if os.name == 'nt':
                    mac = ll[1].replace('-', ':')
                else:  # linux
                    mac = ll[2]
                devices[ipaddr] = mac
    return devices


# MAC addresses of the ADEC STF stepper motor controllers.
stf_mac = ['68:27:19:ba:c0:77',
           '68:27:19:ba:94:bb',
           '68:27:19:ba:b1:cf']
stf_label = ['3', '2', '1']


def classify_ip_devices():
    """Work out what device each IP address is."""
    devices = get_ip_mac()

    norteks = {}
    stf = {}

    for ip, mac in devices.items():
        # Is it a Nortek Signature ADCP?
        try:
            r = requests.get(f'http://{ip}/index.html', timeout=1)
            if 'Nortek Signature Series' in r.text:
                logging.info('Found Nortek at IP {}'.format(ip))
                norteks[ip] = mac
                continue
        except socket.error:
            pass

        # Is it a STF stepper motor controller?
        if mac in stf_mac:
            label = [ll for m, ll in zip(stf_mac, stf_label) if m == mac]
            stf[label[0]] = ip
            continue

    return norteks, stf


def get_stf_ip() -> dict:
    """Get the IP address of all STF systems on the local network."""
    _, stf = classify_ip_devices()
    return stf


def get_nortek_ip() -> list:
    """Get the IP address of all Nortek systems on the local network."""
    norteks, _ = classify_ip_devices()
    return list(norteks.keys())


def make_iso8601(r):
    """Make ISO8601 timestring from Nortek date/time tuple."""
    dt = datetime(r.year, r.month, r.day, r.hour, r.minute, r.second, r.microseconds,
                  tzinfo=timezone.utc)
    return dt.isoformat(sep=' ', timespec='milliseconds').replace('+00:00', 'Z')


def get_iso8601_now():
    """Return time now in iso8601 format, UTC timezone."""
    return datetime.now(timezone.utc)\
            .isoformat(sep=' ',timespec='milliseconds').replace('+00:00', 'Z')


class average_currents():
    """Calculate average currents."""

    def __init__(self, length):
        self.length = length  # [pings]
        self.current_sum = None  # [m/s]
        self.count = 0

    def add_currents(self, c):
        """Add currents to average."""
        self.count += 1
        if self.current_sum is None:
            self.current_sum = c
        else:
            self.current_sum += c

        if self.count >= self.length:
            avg = self.current_sum / self.count
            self.current_sum *= 0
            self.count = 0
            return avg

        return None


class database:
    """Work with the database."""

    def __init__(self, db_file):
        """Connect to the database (create if necessary)."""
        self.db = sqlite3.connect(cfg.db_file)

        with self.db:
            self.db.execute('CREATE TABLE IF NOT EXISTS ping_metadata '
                            '(datetime PRIMARY KEY, serial, freq, pitch, roll, heading, battery);')
            self.db.execute('')

            self.db.execute('CREATE TABLE IF NOT EXISTS ct '
                            '(datetime PRIMARY KEY, temperature, conductivity, salinity);')

            self.db.execute('CREATE TABLE IF NOT EXISTS status '
                            '(datetime PRIMARY KEY, mode);')

            self.db.execute('CREATE TABLE IF NOT EXISTS currents '
                            '(datetime PRIMARY KEY, serial, depth, vel_east, vel_north, vel_up1, vel_up2);')

            self.db.execute('CREATE TABLE IF NOT EXISTS linear '
                            '(datetime PRIMARY KEY, id, temperature, voltage, current, position, status)')

            self.db.execute('CREATE TABLE IF NOT EXISTS rotary '
                            '(datetime PRIMARY KEY, temperature1, temperature2, voltage, current, '
                            'position, status)')

            self.db.execute('CREATE TABLE IF NOT EXISTS environment'
                            '(datetime PRIMARY KEY, voltage, current, temperature, humidity, '
                            'pressure, pitch, roll, heading)')

    def execute(self, sql, parameters=()):
        """Execute SQL queries."""
        return self.db.execute(sql, parameters)

    def depth_now(self, max_age: float):
        depths = []
        for row in self.db.execute("SELECT depth FROM currents WHERE "
                                   "(julianday(datetime('now', 'subsec')) - julianday(datetime))*86400 < duration "
                                   "ORDER BY datetime DESC LIMIT 1"):
            depths.append(row[0])

            if depths:
                return depths[0]
            else:
                return None


    def depth_stats(self, duration):
        """
        duration : float
            Over duration seconds
        """
        depths = []
        for row in self.db.execute("SELECT depth FROM currents WHERE '"
                                    "(julianday(datetime('now', 'subsec')) - julianday(datetime))*86400 <= duration"):
            depths.append(row[0])

        if depths:
            return np.mean(depths), np.std(depths)
        else:
            return None, None


    def add_ping_metadata(self, r):
        """Add ping metadata."""
        dt = make_iso8601(r)
        data = (dt, r.serial_number, r.frequency, r.pitch, r.roll, r.heading, r.batt_voltage)
        with self.db:
            self.db.execute('INSERT INTO ping_metadata VALUES(?,?,?,?,?,?,?)', data)

    def add_ct_data(self, temperature, conductivity, salinity):
        """Add CT data."""
        dt = get_iso8601_now()
        data = (dt, temperature, conductivity, salinity)
        with self.db:
            self.db.execute('INSERT INTO ct VALUES(?,?,?,?)', data)

    def add_status_data(self, mode):
        """Add status data."""
        data = (get_iso8601_now(), mode)
        with self.db:
            self.db.execute('INSERT INTO status VALUES(?,?)', data)

    def add_current_data(self, r, depth, vel_east, vel_north, vel_up1, vel_up2):
        """Add current data."""
        dt = make_iso8601(r)
        data = (dt, r.serial_number, depth, vel_east, vel_north, vel_up1, vel_up2)
        with self.db:
            self.db.execute('INSERT INTO currents VALUES(?,?,?,?,?,?,?)', data)

    def add_linear_data(self, id, temperature, voltage, current, position, status):
        """Add linear actuator data."""
        dt = get_iso8601_now()
        data = (dt, id, temperature, voltage, current, position, status)
        with self.db:
            self.db.execute('INSERT INTO linear VALUES(?,?,?,?,?,?,?)', data)

    def add_rotary_data(self, temperature1, temperature2, voltage, current,
                        position, status):
        """Add rotary actuator data."""
        dt = get_iso8601_now()
        data = (dt, temperature1, temperature2, voltage, current, position, status)
        with self.db:
            self.db.execute('INSERT INTO rotary VALUES(?,?,?,?,?,?,?)', data)

    def add_environment_data(self, voltage, current, temperature, humidity, 
                             pressure, pitch, roll, heading):
        """Add system information."""
        dt = get_iso8601_now()
        data = (dt, voltage, current, temperature, humidity, pressure, pitch, roll, heading)
        with self.db:
            self.db.execute('INSERT INTO environment VALUES(?,?,?,?,?,?,?,?,?)', data)

    def close(self):
        """Close the connection."""
        self.db.close()


def setupLogging(log_dir, label, level=logging.INFO):
    """Set up info, warning, and error message logger to a file and to the console."""
    now = datetime.now(timezone.utc)
    logger_filename = Path(log_dir)/Path('log_' + label)
    logger = logging.getLogger('')
    logger.setLevel(level)

    logger.handlers.clear()

    formatter = logging.Formatter('%(asctime)s %(levelname)s: %(message)s')
    formatter.converter = time.gmtime  # log timestamps in UTC

    # A logger to a file that is changed periodically
    rotatingFile = logging.handlers.TimedRotatingFileHandler(logger_filename,
                    when='h', interval=6)
    rotatingFile.setFormatter(formatter)
    logger.addHandler(rotatingFile)

    # add a second output to the logger to direct messages to the console
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    logging.info('Log files are in ' + str(log_dir))
