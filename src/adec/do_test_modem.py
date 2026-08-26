
from time import sleep

import cfg
import lib8relind
import serial
import utils

# Turn modem power on
lib8relind.set(cfg.modem_stack, cfg.modem_relay, 1)

# Open serial port
ser = serial.Serial(cfg.modem_port, baudrate=9600)

# Get the modem to send some data
ser.write('test!'.encode('ASCII'))

# Listen for data received by the modem
while True:
    b = ser.read(100)
    print(b.decode('ASCII'))
    sleep(1)

ser.close()

lib8relind.set(cfg.modem_stack, cfg.modem_relay, 0)
