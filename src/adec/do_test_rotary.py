

import rotary
from time import sleep
import logging
import cfg

import lib8relind

# rotary actuators are relays 8 (rot 1) and 7 (rot 2)
lib8relind.set(cfg.r1_stack, cfg.r1_relay, 1)
sleep(2.0)  # need to wait this time for the motor to power on.

rot = rotary.Rotary(cfg.rotary_port1, level=logging.DEBUG)

rot.open()

rot.enable()
info = rot.system_info()
target_angle = info.total_degrees + 360.

print(f'Target angle is  {target_angle:.1f}')

rot.goto_angle(target_angle)

while abs(info.total_degrees - target_angle) > 2:
	info = rot.system_info()
	print(f'Actual angle is  {info.total_degrees:.1f}')
	sleep(1)

info = rot.system_info()
print(f'Actual angle is  {info.total_degrees:.1f}')


rot.disable()

rot.close()

sleep(1.0)

ib8relind.set(cfg.r1_stack, cfg.r1_relay, 0)
