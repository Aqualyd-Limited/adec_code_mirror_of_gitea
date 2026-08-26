import csv
import datetime as dt
import queue
import threading
from collections import deque, namedtuple
from math import isnan, nan
from time import sleep

from kivy.app import App
from kivy.clock import Clock
from kivy.logger import LOG_LEVELS, Logger
from kivy.uix.floatlayout import FloatLayout
from kivy.utils import platform as kivy_platform
from kivy_garden.matplotlib.backend_kivyagg import FigureCanvasKivyAgg

if kivy_platform == 'android':
    # This prevents errors when importing the usb4a packages from a thread.
    from jnius import autoclass
    autoclass('org.kivy.android.PythonActivity')
    autoclass('org.kivy.android.PythonService')

import matplotlib.dates as mdates
import matplotlib.pyplot as plt

# Reduce log info. This comes from kivy setting up a Python logger and then matplotlib's
# logging is activated from that. Some log messages are produced before we get to here, so 
# will still see some debug output when run.
Logger.setLevel(LOG_LEVELS['info'])
plt.set_loglevel('WARN')

# TODO:
# - add a GUI configuration page? 
# - make the depth plot auto range for the y-axis? Or make it zoomable by the user?
# - add ability for any status variable can be plotted? Another page or replace depth plot?

# Configuration things
# Serial port selection is done automatically if set to an empty string.
# Set it to 'simulate' and messages will be internally generated
serial_port_name = ''
maxDataAge = 5  # how much depth data to show in the plot [minutes]
maxPlotDepth = 1500  # max depth shown in plot [m]
plotBackgroundColour = (0.8, 0.8, 0.8)  # Any Matplotlib colour specification
serial_port_baudrate = 9600  # set by the Kongsberg modem

# Use a larger font size for the depth plot
plt.rcParams['font.size'] = 20

# Queue for inter-thread communication
msg_queue = queue.Queue()

# The number and order of the tuple elements given here must match the number and order
# in the received ADEC status message.
MsgData = namedtuple('ADECstatus', ['datetime', 
                                    'env_current', 'env_voltage', 'env_temp', 'env_humidity',
                                    'ct_temp', 'ct_salinity', 'depth', 'adcp_east', 'adcp_north',
                                    'adec_activity', 'serial_no', 'pitch', 'roll'])


def to_float(value):
    try:
        return float(value)
    except Exception:
        return nan


def now():
    return dt.datetime.now(dt.UTC)


class statusDisplay(FloatLayout):
    """Create and update the GUI."""

    def __init__(self):
        super().__init__()

        # Storage for the depth data
        self.timestamps = deque([])
        self.depths = deque([])
        self.msg_received_time = None

        self.create_plot(self.timestamps, self.depths)

        # Add the Matplotlib plot to the Kivy GUI
        self.ids.depth_plot.add_widget(FigureCanvasKivyAgg(plt.gcf()))

        # Periodically check for new ADEC messages in the queue
        Clock.schedule_interval(self.check_queue, 1.0)

    def create_plot(self, t: deque, d: deque) -> None:
        """Make and configure the depth plot."""
        self.fig, self.ax = plt.subplots()
        self.line, = self.ax.plot(t, d, linewidth=5)
        self.ax.set_ylim(0, maxPlotDepth)
        self.ax.yaxis.set_inverted(True)
        self.ax.grid(True)
        self.ax.set_ylabel('Depth [m]')
        self.ax.set_xlabel(now().tzname())
        self.ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
        self.fig.tight_layout()
        self.fig.set_facecolor(plotBackgroundColour)
        self.ax.set_facecolor(plotBackgroundColour)

    def check_queue(self, since: float) -> None:
        """Checks message queue, parses, and sends data to the GUI update function."""
        try:
            message = msg_queue.get(block=False)
        except queue.Empty:
            # Make the depth plot move with time even if there is no new data
            self.update_xaxis()
            self.update_time_since()
        else:
            # Parse the message
            if len(message) >= 6 and message[:6] == '$PADEM':
                self.update_messages(message)
                return
            if len(message) >= 6 and message[:6] != '$PADEC':
                Logger.warning('Message not of $PADEC type')
                return
            if not checksumPassed(message):
                Logger.warning('Checksum failed for message')
                return

            # Pull out the ADEC status values, ignoring the $PADEC start and checksum end
            parts = list(csv.reader([message[7:-3]]))[0]

            # If we got the same number of fields from the message as expected in the
            # MsgData tuple, continue
            if len(parts) == len(MsgData._fields):
                d = MsgData(*parts)
                self.msg_received_time = now()
                # update the GUI
                self.update_depth(self.msg_received_time, to_float(d.depth))
                self.update_values(
                    self.msg_received_time,
                    d.adec_activity[:-3],
                    to_float(d.ct_temp),
                    to_float(d.ct_salinity),
                    to_float(d.adcp_north),
                    to_float(d.adcp_east),
                    to_float(d.env_voltage),
                    to_float(d.env_current),
                    to_float(d.env_temp),
                    to_float(d.env_humidity),
                    d.serial_no,
                    to_float(d.pitch),
                    to_float(d.roll)
                    )
            else:
                Logger.warning('ADEC message did not contain the expected number of data values')

    def update_messages(self, m: str):
        """Process and display an ADEC message."""
        self.ids.status_text.text = m

    def update_values(
        self,
        time: dt.datetime,
        state: str,
        water_temp: float,
        water_salinity: float,
        current_ns: float,
        current_ew: float,
        batt_voltage: float,
        batt_current: float,
        int_temp: float,
        int_humidity: float,
        serial_no: str,
        pitch: float,
        roll: float
        ) -> None:
        """Updates the numeric/text values shown in the GUI."""
        self.ids.message_time.text = time.strftime('%Y-%m-%d %H:%M:%S %Z')
        self.update_time_since()
        self.ids.state.text = state

        self.ids.water_temp.text = '---' if isnan(water_temp) else f'{water_temp:.1f} °C'
        self.ids.water_salinity.text =\
            '---' if isnan(water_salinity) else f'{water_salinity:.1f} PSU'
        self.ids.current_ns.text =\
            '---' if isnan(current_ns) else f'{current_ns:.2f} m s[sup]-1[/sup]'
        self.ids.current_ew.text =\
            '---' if isnan(current_ew) else f'{current_ew:.2f} m s[sup]-1[/sup]'

        self.ids.batt_voltage.text = '---' if isnan(batt_voltage) else f'{batt_voltage:.1f} V'
        self.ids.batt_current.text = '---' if isnan(batt_current) else f'{batt_current:.1f} A'
        self.ids.int_temp.text = '---' if isnan(int_temp) else f'{int_temp:.1f} °C'
        self.ids.int_humidity.text = '---' if isnan(int_humidity) else f'{int_humidity:.1f} %'

        self.ids.serial_no.text = serial_no if serial_no else '---'
        self.ids.pitch.text = '---' if isnan(pitch) else f'{pitch:.1f} °'
        self.ids.roll.text = '---' if isnan(roll) else f'{roll:.1f} °'

    def update_depth(self, t: dt.datetime, d: float) -> None:
        """Add a new point to the depth plot."""
        # Remove old data if too old
        while len(self.timestamps) > 0 and \
            self.timestamps[-1] - self.timestamps[0] > dt.timedelta(minutes=maxDataAge):

            self.timestamps.popleft()
            self.depths.popleft()

        self.timestamps.append(t)
        self.depths.append(d)

        self.line.set_data(self.timestamps, self.depths)
        self.update_xaxis()
        self.fig.canvas.draw()

    def update_time_since(self) -> None:
        if self.msg_received_time is not None:
            elapsed = (now() - self.msg_received_time).total_seconds()
            self.ids.time_since.text = f'({elapsed:.0f} s ago)'

    def update_xaxis(self) -> None:
        self.ax.set_xlim(now()-dt.timedelta(minutes=maxDataAge), now())


def find_serial_port() -> str:
    """Find the ADEC USB/RS422 converter."""
    not_found_msg = 'No ADEC RS422 USB converter found. Waiting.'
    not_found_wait = 2  # [s]
    match kivy_platform:
        case 'win' | 'linux':
            import serial.tools.list_ports
            while True:
                ports = list(serial.tools.list_ports.grep('USB Serial Port'))
                for p in ports:
                    Logger.info('Found serial port %s', p.name)
                for p in ports:
                    if p.vid == 0x0403 and p.pid == 0x6001:  # FDTI RS232 & RS422
                        return p.device
                Logger.warning(not_found_msg)
                sleep(not_found_wait)
        case 'android':
            from usb4a import usb
            while True:
                devices = usb.get_usb_device_list()
                port_names = [d.getDeviceName() for d in devices
                    if d.getVendorId() == 0x0403 and d.getProductId() == 0x6001]
                for p in port_names:
                    Logger.info('Found serial port %s', p)
                if port_names:
                    return port_names[0]
                Logger.warning(not_found_msg)
                sleep(not_found_wait)
        case _:
            return ''


def serial_listen(serial_port_name) -> None:
    """Listen for new ADEC messages and put them onto a queue.

    Run this in a separate thread because it blocks on the serial read.
    """
    if serial_port_name == 'simulate':
        Logger.info('Using internally simulated ADEC messages')
        simulate_ADEC_messages()

    if not serial_port_name:
        serial_port_name = find_serial_port()

    Logger.info('Using serial port %s', serial_port_name)

    # Import approrpriate serial libraries in a way that subsequent code
    # doesn't care which platform it is running on
    if kivy_platform == 'win' or kivy_platform == 'linux':
        import serial
        from serial import Serial as serial_open
    elif kivy_platform == 'android':
        from usbserial4a import serial4a as serial
        from usbserial4a.serial4a import get_serial_port as serial_open

    # Read from serial port and push into queue. Any errors, just wait and start again
    while True:
        try:
            with serial_open(serial_port_name, serial_port_baudrate) as s:
                while True:
                    line = s.read_until().rstrip()  # until \n
                    if line:
                        msg_queue.put(str(line, encoding='ASCII', errors='replace'))
                    else:
                        sleep(0.5)
        except (ValueError, serial.SerialException) as e:
            Logger.warning('serial read error: %s', e)
        except Exception as e:
            Logger.warning('Unexpected error when receiving serial data: %s', e)
        sleep(5.0)


def simulate_ADEC_messages() -> str:
    """"Simulate some ADEC data for testing and development."""
    env_current = 0.567
    env_voltage = 14.3
    env_temp = 26.4
    env_humidity = 56.3
    ct_temp = -0.5
    ct_salinity= 35.2
    adcp_east = 0.543
    adcp_north = 0.03
    adec_activity = 'WAITING'
    serial_no = '12345'
    pitch = 1.2 # degrees
    roll = -0.3 # degrees

    while True:
        depth = range(0, 1000, 10)
        for d in depth:
            msg = ','.join([
                '$PADEC', now().isoformat(sep=' ',
                timespec='milliseconds').replace('+00:00', 'Z'),
                str(env_current), str(env_voltage), str(env_temp), str(env_humidity),
                str(ct_temp), str(ct_salinity), str(d), str(adcp_east), str(adcp_north),
                adec_activity, serial_no, str(pitch), str(roll)])
            msg_queue.put(msg + '*' + NMEAchecksum(msg[1:]))
            sleep(5.0)


def checksumPassed(m: str) -> bool:
    """Does a NMEA message match its' checksum?"""
    if len(m) >= 4:
        if NMEAchecksum(m[1:-3]) == m[-2:]:
            return True
    return False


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


class adecStatusApp(App):
    """Build and run the ADEC stats app."""
    def build(self):
        # Create and start a thread for the function that reads from the serial port
        t = threading.Thread(target=serial_listen, args=(serial_port_name, ))
        t.daemon = True  # makes the thread close when main() ends
        t.start()

        # Create and run the Kivy GUI
        return statusDisplay()


if __name__ == '__main__':
    adecStatusApp().run()
