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
act = linear.STFMotor(stf[1])

# %%
act.setup_motor(velocity=1.0, accl_decl_rate=2)
act.set_motor_current_rated(4.0)

t = act.get_immediate_temperature()
v = act.get_immediate_voltage()
print(f'Driver temperature is {t:.1f} °C and voltage is {v:.2f} V')

act.set_motor_enable()
act.feed_to_length(-20000)  # relative move

for _ in range(20):
    vel = act.get_immediate_velocity_actual()
    curr = act.get_immediate_current()
    print(f'Velocity = {vel}, current: {curr:.1f} A')
    sleep(0.5)

act.set_motor_disable()  # reduces power consumption

# Emergency stop
#  act.set_motor_disable()

# %%
act.close()
