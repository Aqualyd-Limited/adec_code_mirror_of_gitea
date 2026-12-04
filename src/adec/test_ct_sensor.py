from time import sleep
import cfg
import serial
import SM16relind
from datetime import datetime

rel = SM16relind.SM16relind(cfg.ct_stack)
rel.set(cfg.ct_relay, 1)

ser = serial.Serial(cfg.ct_port, baudrate=cfg.ct_baudrate, xonxoff=True, timeout=40)
while True:
    line = ser.readline()

    if len(line) > 0:
        try:
            data = line.decode('ASCII').strip(' !%')
        except UnicodeDecodeError:
            print('Unicode decode error - ignoring')
            continue

        print(datetime.now().isoformat() + ' ' + data)
    else:
        print('readline returned 0 bytes- probably timed out')
        ser.close()
        # rel.set(cfg.ct_relay, 0)
        sleep(1)
        # rel.set(cfg.ct_relay, 1)
        ser = serial.Serial(cfg.ct_port, baudrate=cfg.ct_baudrate, xonxoff=True, timeout=10)
        print('Reopened the serial port and trying again')
