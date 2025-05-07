

import utils
import cfg

import lib8relind

lib8relind.set(4, 6, 1)

# /dev/ttySC5 for modem with RS422

import serial
from time import sleep

ser = serial.Serial(cfg.modem_port, baudrate=9600)

ser.write('test!'.encode('ASCII'))

while True:
	b = ser.read(100)
	print(b.decode('ASCII')
	sleep(1)

ser.close()
