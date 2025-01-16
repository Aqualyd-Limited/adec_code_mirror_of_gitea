import serial
from collections import namedtuple
from datetime import datetime, timezone

ct_measurement = namedtuple('ct_measurement', ['model', 'serial', 'conductivity', 'temperature',
                         'conductance', 'rawcond0', 'zamp', 'exrawtemp', 'inrawtemp',
                         'usedrange'])

# TODO
# Add logging
# Add storing to database
# Add try/catch around conversion to int and float and on decode()
# Make serial port and baudrate configurable
# Add code to turn on the relay that controls the power to the sensor
# Add timeout on readline() ?

# Turn on power relay here
# Have a way to stop (listen for a SIHUP, for example)

with serial.Serial('/dev/ttySC3', baudrate=9600, xonxoff=True) as ser:
    # Add a status message to database that logging has started
    print(ser.name)
    while True:
        line = ser.readline().decode('ASCII').strip()
        if line.startswith('MEASUREMENT'):
            p = line.split()
            m = ct_measurement(int(p[1]), int(p[2]), float(p[4]), float(p[6]), float(p[8]),
                               float(p[10]), float(p[12]), float(p[14]), float(p[16]),
                               int(p[18]))
            timestamp = datetime.now(timezone.utc).isoformat(sep=' ')

            print(f'{timestamp}, cond = {m.conductivity}, temp = {m.temperature}')

            # store in database here
        else:
            print(line)


