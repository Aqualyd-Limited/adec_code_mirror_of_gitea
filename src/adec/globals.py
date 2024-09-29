"""Global variables."""

import sqlite3
from pathlib import Path
import logging
from datetime import datetime, timezone

# Hard coded defaults. Could move these to a config file.
projectDir = Path(r'C:\Users\GavinMacaulay\OneDrive - Aqualyd Limited\Documents') / \
               Path(r'Aqualyd\Projects\2023-09 AAD Calibration kit')
logDirectory = projectDir/'logs'
dbDirectory = logDirectory

db_file = dbDirectory/'adec.db'

echo_file = logDirectory/'echodata.csv'

deploy_dir = projectDir/'ADEC-code'/'resources'
# deploy_file = deploy_dir/'AD2CP_100kHz_101610_ADECcal.deploy'
deploy_file = deploy_dir/'AD2CP_100kHz_101610_calibrate_with_currents.deploy'


def make_iso8601(r):
    """Make ISO8601 timestring from Nortek date/time tuple."""
    dt = datetime(r.year, r.month, r.day, r.hour, r.minute, r.second, r.microseconds,
                  tzinfo=timezone.utc)
    return dt.isoformat(sep=' ')


def get_iso8601_now():
    """Return time now in iso8601 format, UTC timezone."""
    return datetime.now(timezone.utc).isoformat(sep=' ')


class database:
    """Work with the database."""

    def __init__(self, db_file):
        """Connect to the database (create if necessary)."""
        self.db = sqlite3.connect(db_file)

        with self.db:
            self.db.execute('CREATE TABLE IF NOT EXISTS ping_metadata '
                            '(datetime, serial, freq, pitch, roll, heading, battery);')

            self.db.execute('CREATE TABLE IF NOT EXISTS ctd '
                            '(datetime, depth, temperature, salinity, sound_speed);')

            self.db.execute('CREATE TABLE IF NOT EXISTS status '
                            '(datetime, mode);')

            self.db.execute('CREATE TABLE IF NOT EXISTS currents '
                            '(datetime, serial, depth, vel_east, vel_north, vel_up);')

    def add_ping_metadata(self, r):
        """Add ping metadata."""
        dt = make_iso8601(r)
        data = (dt, r.serial_number, r.frequency, r.pitch, r.roll, r.heading, r.batt_voltage)
        with self.db:
            self.db.execute('INSERT INTO ping_metadata VALUES(?,?,?,?,?,?,?)', data)

    def add_ctd_data(self, datetime, depth, temperature, salinity, sound_speed):
        """Add CTD data."""
        data = (datetime, depth, temperature, salinity, sound_speed)
        with self.db:
            self.db.execute('INSERT INTO ctd VALUES(?,?,?,?,?)', data)

    def add_status_data(self, mode):
        """Add status data."""
        data = (get_iso8601_now(), mode)
        with self.db:
            self.db.execute('INSERT INTO status VALUES(?,?)', data)

    def add_current_data(self, r):
        """Add current data."""
        dt = make_iso8601(r)
        data = (dt, r.serial_number, 1, 2, 3, 4)
        with self.db:
            self.db.execute('INSERT INTO currents VALUES(?,?,?,?,?,?)', data)

    def close(self):
        """Close the connection."""
        self.db.close()


def setupLogging(log_dir, label):
    """Set up info, warning, and error message logger to a file and to the console."""
    now = datetime.now(timezone.utc)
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


db = database(db_file)
