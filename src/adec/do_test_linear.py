"""Test the linear actuator."""

# %%
import sys
import logging
import linear

root = logging.getLogger()
# root.setLevel(logging.DEBUG)
root.setLevel(logging.WARNING)

handler = logging.StreamHandler(sys.stdout)
formatter = logging.Formatter('%(levelname)s - %(message)s')
handler.setFormatter(formatter)
root.addHandler(handler)

act = linear.STP_Motor_SCL('192.168.1.201')

# %%
act.setup_motor(velocity=1.0, accl_decl_rate=2)
act.set_motor_current_rated(4.0)

t = act.get_immediate_temperature()
v = act.get_immediate_voltage()

act.set_motor_enable()
act.feed_to_length(-20000)  # relative move
act.set_motor_disable()
