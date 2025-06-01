from collections import deque
import queue
import threading
from time import sleep

import datetime as dt

from kivy.logger import Logger, LOG_LEVELS
from kivy.utils import platform
from kivy_garden.matplotlib.backend_kivyagg import FigureCanvasKivyAgg
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.floatlayout import FloatLayout

import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# Reduce log info. This comes from kivy setting up a Python logger and then matplotlib's
# logging is activated from that. Some log messages are produced before we get to here, so 
# will still see some debug output when run.
Logger.setLevel(LOG_LEVELS['warning'])
plt.set_loglevel('WARN')

# Configuration things
maxDataAge = 5  # how much depth data to show in the plot [minutes]
maxPlotDepth = 1500  # max depth shown in plot [m]
plotBackgroundColour = (0.8, 0.8, 0.8)  # Any Matplotlib colour specification
serial_port_name = 'COM5'
serial_port_baudrate = 9600  # set by the Kongsberg modem

# Use a larger font size for the depth plot
plt.rcParams['font.size'] = 20

# Queue for inter-thread communication
queue = queue.Queue()

def now():
    return dt.datetime.now(dt.UTC)

class statusDisplay(FloatLayout):
    """Create and update the GUI."""

    def __init__(self):
        super().__init__()
        
        # Storage for the depth data
        self.timestamps = deque([])
        self.depths = deque([])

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
        self.ax.set_xlabel(dt.datetime.now(dt.UTC).tzname())
        self.ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))

        self.fig.tight_layout()
        self.fig.set_facecolor(plotBackgroundColour)
        self.ax.set_facecolor(plotBackgroundColour)


    def check_queue(self, dt: float) -> None:
        """Checks message queue, parses, and sends data to the GUI update function."""
        while not queue.empty():
            try:
                message = queue.get(block=False)
            except queue.Empty:
                # This makes the depth plot move with time even if there is no new data
                self.update_xaxis()
                self.update_ago()
            else:
                # parse the message
                
                # update the GUI
                self.add_depth(now(), message)
                self.update_values(now(), 'WAITING', 1, 2, 3, 4, 5, 6, 7, 8)

    def update_values(self, time: dt.datetime, state: str,
                      water_temp: float, water_salinity: float, 
                      current_ns: float, current_ew: float,
                      batt_voltage: float, batt_current: float,
                      int_temp: float, int_humidity: float) -> None:
        """Updates the numeric/text values shown in the GUI."""
        
        self.ids.message_time.text = time.strftime('%Y-%m-%d %H:%M:%S %Z')
        self.update_ago()
        self.ids.state.text = state
    
        self.ids.water_temp.text = f'{water_temp:.1f} °C'
        self.ids.water_salinity.text = f'{water_salinity:.1f} PSU'
        self.ids.current_ns.text = f'{current_ns:.1f} m/s'
        self.ids.current_ew.text = f'{current_ew:.1f} m/s'
        
        self.ids.batt_voltage.text = f'{batt_voltage:.1f} V'
        self.ids.batt_current.text = f'{batt_current:.1f} A'
        self.ids.int_temp.text = f'{int_temp:.1f} °C'
        self.ids.int_humidity.text = f'{int_humidity:.1f} %'

    def add_depth(self, t: dt.datetime, d: float) -> None:
        """Add a new point to the depth plot."""
        # Remove old data if too old
        while len(self.timestamps) > 0 and now() - self.timestamps[0] > dt.timedelta(minutes=maxDataAge):
            self.timestamps.popleft()
            self.depths.popleft()

        # Add the new data point
        self.timestamps.append(t)
        self.depths.append(d)
        
        # Update plot with new data
        self.line.set_data(self.timestamps, self.depths)
        self.update_xaxis()
        self.fig.canvas.draw()

    def update_ago(self) -> None:
        pass
        # self.ids.ago.text = ''

    def update_xaxis(self) -> None:
        self.ax.set_xlim(now()-dt.timedelta(minutes=maxDataAge), now())

def serial_listen() -> None:
    """Listen for new ADEC messages and put them onto a queue.
    
    Run this in a separate thread because it blocks on the serial port.
    """

    simulate_ADEC_messages()

    if platform == 'win' or platform == 'linux':
        import serial
        while True: # Any errors, just try again
            try:
                with serial.Serial(serial_port_name, serial_port_baudrate) as s:
                    while True:
                        line = s.readline()
                        if line:
                            queue.put(line)
                        else:
                            sleep(0.5)
            except (ValueError, serial.SerialException) as e:
                Logger.warning('PySerial error: %s', e)
            except Exception as e:
                Logger.warning('Unexpected error when receiving serial data: %s', e)
            sleep(5.0)
    elif platform == 'android':
        pass
    else:
        pass

def simulate_ADEC_messages() -> str:
    """"Simulate some ADEC data for testing and development."""

    while True:
        depth = range(0,1000,10)
        for d in depth:
            queue.put(d)
            sleep(2.0)

class adecStatusApp(App):
    """Build and run the ADEC stats app."""
    def build(self):
        # Create and start a thread for the function that reads from the serial port
        t = threading.Thread(target=serial_listen)
        t.daemon = True  # makes the thread close when main() ends
        t.start()

        # Create and run the Kivy GUI
        return statusDisplay()


if __name__ == '__main__':
    adecStatusApp().run()
