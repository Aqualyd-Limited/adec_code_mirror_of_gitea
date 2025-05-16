import serial

from time import sleep

import SM16relind

device = serial.Serial('/dev/ttySC2', baudrate=9600, 
                        bytesize=serial.EIGHTBITS,
                        parity=serial.PARITY_NONE,
                        stopbits=serial.STOPBITS_ONE,
                        timeout=0, xonxoff=True)

sleep(0.25)
rel = SM16relind.SM16relind(0)
rel.set(5,1)


try:
    while True:
        m = device.read()
        if len(m) > 0:
            print(f'Got {len(m)} bytes', flush=True)
        sleep(0.01)
except:
    print('closing port')
    device.close()
    print('turning off sensor')
    rel.set(5,0)
