"""Test the linear actuator."""

# %%
import linear
from time import sleep
import utils
import cfg

# Turn on 48V power supply
# rel.set(16, 1)

# Turn on motor drivers
# linear.power_on([1, 2, 3])
linear.power_on([1])
sleep(5)

stf = utils.get_stf_ip()  # should find up to 3 devices
act = {name: linear.Linear(name, ip) for name, ip in stf.items()}

# %%
a = act['1']  # or '2' or '3'

a.connect()
a.enable()
a.goto(0.1)  # [m]

# Monitor motor for a bit
for _ in range(20):
    vel, curr, volt, temp = a.stats()
    pos = a.at()
    print(f'Pos = {pos*1e3} mm, velocity = {vel} rpm, current = {curr:.1f} A, '
          'voltage = {volt:.1f} V, temperature = {temp:.1f} degC')
    sleep(0.5)

a.disable()  # reduces power consumption

# %%
a.disconnect()

# Turn off the motor controllers
linear.power_off([1, 2, 3])
