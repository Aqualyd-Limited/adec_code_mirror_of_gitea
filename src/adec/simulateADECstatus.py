"""Simple code to write ADEC status messages out on a serial port.

Use in conjunction with a null modem cable to provide data to the adecStatus.py code.
"""
import datetime as dt
from time import sleep

import serial

env_current = 0.567
env_voltage = 14.3
env_temp = 26.4
env_humidity = 56.3
ct_temp = -0.5
ct_salinity = 35.2
adcp_east = 0.543
adcp_north = 0.03
adec_activity = 'WAITING'

def NMEAchecksum(sentence: str) -> str:
    checksum = 0
    for char in sentence:
        checksum ^= ord(char)
    return f"{checksum:02X}"

with serial.Serial('COM6', 9600) as s:
    while True:
        depth = range(0, 1000, 10)
        for d in depth:
            msg = ','.join([
                '$PADEC',
                dt.datetime.now(dt.UTC).isoformat(sep=' ',
                timespec='milliseconds').replace('+00:00', 'Z'),
                str(env_current),
                str(env_voltage),
                str(env_temp),
                str(env_humidity),
                str(ct_temp),
                str(ct_salinity),
                str(d),
                str(adcp_east),
                str(adcp_north),
                adec_activity]
            )
            m = msg + '*' + NMEAchecksum(msg[1:]) + '\r\n'
            print(m)
            s.write(m.encode('ASCII'))
            sleep(5.0)
