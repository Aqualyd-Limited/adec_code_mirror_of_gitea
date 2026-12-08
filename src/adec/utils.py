"""Utility code."""

import logging
import logging.handlers
import os
import shlex
import socket
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from subprocess import PIPE, Popen
from time import monotonic

import cfg
import lib8relind
import numpy as np
import requests

start_time = monotonic()


def modem_power(state: bool):
    """Switch appropriate relay.

    Use True or 1 to turn on, False or 0 to turn off.
    """
    lib8relind.set(cfg.modem_stack, cfg.modem_relay, state)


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
        cmd = 'arp -i eth0 -n'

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
                    mac = line[33:50]
                devices[ipaddr] = mac
    return devices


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
        if mac in cfg.stf_mac:
            label = [ll for m, ll in zip(cfg.stf_mac, cfg.stf_label) if m == mac]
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


def get_time_now():
    return datetime.now(timezone.utc).strftime('%H:%M:%S')


def make_iso8601(r):
    """Make ISO8601 timestring from Nortek date/time tuple."""
    dt = datetime(r.year, r.month, r.day, r.hour, r.minute, r.second, r.microseconds,
                  tzinfo=timezone.utc)
    return dt.isoformat(sep=' ', timespec='milliseconds').replace('+00:00', 'Z')


def get_iso8601_now():
    """Return time now in iso8601 format, UTC timezone."""
    return datetime.now(timezone.utc)\
            .isoformat(sep=' ', timespec='milliseconds').replace('+00:00', 'Z')


def pressure_to_depth(p: float, atm_p: float) -> float:
    """Convert total pressure to depth.

    Parameters
    ----------
    p : float
        Signature100 measured pressure [hPa]
    atm_p : float
        Atmospheric pressure [hPa]

    Returns
    -------
    :
        Depth [m]
    """

    return (p + cfg.factory_pressure_offset - atm_p)*100.0\
            / (cfg.seawater_density * cfg.gravity)


def depth_to_pressure(d: float, atm_p: float) -> float:
    """Convert depth to total pressure

    Parameters
    ----------
    d : float
        True depth [m]
    atm_p : float
        Atmospheric pressure [hPa]

    Returns
    -------
    :
        Signature100 reported pressure [hPa]
    """

    return (d * cfg.seawater_density * cfg.gravity) / 100.0\
            - cfg.factory_pressure_offset + atm_p


class average_currents:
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
                            '(datetime PRIMARY KEY, serial, freq, pressure, pitch, roll, '
                            'heading, battery);')
            self.db.execute('')

            self.db.execute('CREATE TABLE IF NOT EXISTS ct '
                            '(datetime PRIMARY KEY, temperature, conductivity, salinity);')

            self.db.execute('CREATE TABLE IF NOT EXISTS status '
                            '(datetime PRIMARY KEY, activity);')

            self.db.execute('CREATE TABLE IF NOT EXISTS messages '
                            '(datetime PRIMARY KEY, msg);')

            self.db.execute('CREATE TABLE IF NOT EXISTS currents '
                            '(datetime PRIMARY KEY, serial, pressure, depth, vel_east, vel_north, vel_up1, vel_up2);')

            self.db.execute('CREATE TABLE IF NOT EXISTS linear '
                            '(datetime PRIMARY KEY, id, temperature, voltage, current, position, status)')

            self.db.execute('CREATE TABLE IF NOT EXISTS rotary '
                            '(datetime PRIMARY KEY, temperature1, temperature2, voltage, current, '
                            'position, status)')

            self.db.execute('CREATE TABLE IF NOT EXISTS environment'
                            '(datetime PRIMARY KEY, voltage, current, temperature, humidity, '
                            'pressure, pitch, roll, heading)')

            self.db.execute('CREATE TABLE IF NOT EXISTS comms '
                            '(datetime PRIMARY KEY, direction, message)')

            self.db.execute('CREATE TABLE IF NOT EXISTS attitude_ext '
                            '(datetime PRIMARY KEY, ext_1, ext_2, ext_3)')

    def execute(self, sql, parameters=()):
        """Execute SQL queries."""
        return self.db.execute(sql, parameters)

    def depth_now(self, max_age: float, atm_pressure: float):
        """
        Parameters
        ----------
        max_age:
            Maximum age of depth data point [s]
        atm_p:
            Atmospheric pressure [hPa]

        """
        depths = []
        for row in self.db.execute(
            "SELECT pressure FROM ping_metadata WHERE "
            "(julianday(datetime('now')) - julianday(datetime))*86400 < ? "
            "ORDER BY datetime DESC LIMIT 1", (max_age,)):
            depths.append(pressure_to_depth(row[0], atm_pressure))

            if depths:
                return depths[0]
            else:
                return None

        return None

    def depth_stats(self, mean_over: float, atm_pressure: float):
        """
        Parameters
        ----------
        mean_over:
            Number of seconds to calculate the mean depth over
        atm_p:
            Atmospheric pressure [hPa]

        """
        depths = []
        for row in self.db.execute(
            "SELECT pressure FROM ping_metadata WHERE "
            "(julianday(datetime('now')) - julianday(datetime))*86400 <= ?", (mean_over,)):
            depths.append(pressure_to_depth(row[0], atm_pressure))

        if depths:
            return np.mean(depths), np.std(depths)
        else:
            return None, None

    def in_water(self, recent: float, source='nortek') -> bool:
        """Is the ADEC in water?

        Based on the value from the conductivity sensor or from a Nortek

        Parameters
        ----------
        recent :
            How far back in time to look for values [s]
        """

        if source == 'ct':
            sql = ("SELECT conductivity FROM ct WHERE "
                  "(julianday(datetime('now')) - julianday(datetime))*86400 <= ? "
                  "ORDER BY datetime DESC")
            c = self.db.execute(sql, (recent,)).fetchone()
            if c is None:
                return False
            else:
                return c[0] > cfg.ct_cond_out_of_water

        if source == 'nortek':
            # hard-code atm pressure as the true value doesn't matter here
            depth_now = self.depth_now(cfg.max_age, 1000)
            print(f'nortek depth is {depth_now}')

            if depth_now is None:
                return False
            else:
                return depth_now > cfg.out_of_water_depth


    def add_ping_metadata(self, r):
        """Add ping metadata."""
        dt = make_iso8601(r)
        data = (dt, r.serial_number, r.frequency, r.pressure,
                r.pitch, r.roll, r.heading, r.batt_voltage)

        if False:
            p = r.pressure
            if (monotonic() - start_time) > 150:
                p = (monotonic()-start_time)*100
            p = min(p, 30000)  # hPa = 300 m

            logging.info('Adjusting pressure to be %.1f hPa', p)

            data = (dt, r.serial_number, r.frequency, p,
                    r.pitch, r.roll, r.heading, r.batt_voltage)

        with self.db:
            self.db.execute('INSERT INTO ping_metadata VALUES(?,?,?,?,?,?,?,?)', data)

    def add_ct_data(self, temperature, conductivity, salinity):
        """Add CT data."""
        dt = get_iso8601_now()
        data = (dt, temperature, conductivity, salinity)
        with self.db:
            self.db.execute('INSERT INTO ct VALUES(?,?,?,?)', data)

    def add_status_data(self, status):
        """Add status data."""
        data = (get_iso8601_now(), status)
        with self.db:
            self.db.execute('INSERT INTO status VALUES(?,?)', data)

    def add_message_data(self, msg):
        """Add action data."""
        data = (get_iso8601_now(), msg)
        with self.db:
            self.db.execute('INSERT INTO messages VALUES(?,?)', data)

    def add_current_data(self, r, depth, vel_east, vel_north, vel_up1, vel_up2):
        """Add current data."""
        dt = make_iso8601(r)
        data = (dt, r.serial_number, r.pressure, depth, vel_east, vel_north, vel_up1, vel_up2)

        with self.db:
            self.db.execute('INSERT INTO currents VALUES(?,?,?,?,?,?,?,?)', data)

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

    def add_comms_data(self, direction, message):
        """Add rotary actuator data."""
        with self.db:
            self.db.execute('INSERT INTO comms VALUES(?,?,?)',
                           (get_iso8601_now(), direction, message))

    def add_attitude_data(self, ext_1, ext_2, ext_3):
        """Add transducer platform attitude data."""
        with self.db:
            self.db.execute('INSERT INTO attitude_ext VALUES(?,?,?,?)',
                           (get_iso8601_now(), ext_1, ext_2, ext_3))

    def close(self):
        """Close the connection."""
        self.db.close()


def NMEAchecksum(sentence: str) -> str:
    """Calculates the NMEA checksum for a given sentence.

    Parameters
    ----------
    sentence:
        The NMEA sentence string without the '$' and trailing '*'.

    """
    checksum = 0
    for char in sentence:
        checksum ^= ord(char)
    return f"{checksum:02X}"


def setupLogging(log_dir, label, level=logging.INFO):
    """Set up info, warning, and error message logger to a file and to the console."""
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

    # logging.info('Log file is %s', logger_filename)
