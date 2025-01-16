"""Test the linear actuator."""

# %%
import sys
import logging
import linear
from time import sleep
from utils import get_stf_ip

root = logging.getLogger()
# root.setLevel(logging.DEBUG)
root.setLevel(logging.WARNING)

handler = logging.StreamHandler(sys.stdout)
formatter = logging.Formatter('%(levelname)s - %(message)s')
handler.setFormatter(formatter)
root.addHandler(handler)

stf = get_stf_ip()  #  should find 3 devices
act = {}
for name, ip in stf.items():
    act[name] = linear.STFMotor(ip)

# Get data from all STFs
for _ in range(20):
    for n, a in act.items():
        t = a.get_immediate_temperature()
        v = a.get_immediate_voltage()
        print(f'For STF {n}, driver temperature is {t:.1f} °C and voltage is {v:.2f} V')
    sleep(1.0)


# %%
a = act['1']
a.setup_motor(velocity=1.0, accl_decl_rate=2)
a.set_motor_current_rated(4.0)

t = a.get_immediate_temperature()
v = a.get_immediate_voltage()
print(f'Driver temperature is {t:.1f} °C and voltage is {v:.2f} V')

a.set_motor_enable()
a.set_position(0)  # sets current position as home
a.feed_to_length(-20000)  # relative move
a.feed_to_position(-20000)  # absolute move

for _ in range(20):
    vel = a.get_immediate_velocity_actual()
    curr = a.get_immediate_current()
    print(f'Velocity = {vel}, current: {curr:.1f} A')
    sleep(0.5)

a.set_motor_disable()  # reduces power consumption

# Emergency stop
#  a.stop()
a.set_motor_disable()

# %%
a.close()
