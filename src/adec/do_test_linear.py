"""Test the linear actuator."""

# %%
import sys
import linear
from time import sleep
import utils
import SM16relind

# Turn on 48V power supply
# rel.set(16, 1)

# Turn on motor drivers
rel = SM16relind.SM16relind(0)

# Linear actuators are on relays 1, 2, and 3
rel.set(1, 1)
rel.set(2, 1)
rel.set(3, 1)

# Controller id to ADC channel map
ADC_channel = {1: 16, 2: 15, 3: 14}

# Wait for motor drivers to start up and get IP address
sleep(5)

stf = utils.get_stf_ip()  #  should find 3 devices
act = {}
for name, ip in stf.items():
    act[name] = linear.STFMotor(ip, ADC_channel[int(name)])

# Get data from all STFs
for n, a in act.items():
    p = a.get_true_position()
    t = a.get_immediate_temperature()
    v = a.get_immediate_voltage()
    print(f'{n}:, t={t:.1f}°C, v={v:.2f} V, pos={p:.1f} m')

# %%
a = act['1']  #  or '2' or '3'
a.setup_motor(velocity=1.0, accl_decl_rate=2)
a.set_motor_current_rated(4.0)

a.set_motor_enable()
a.set_position(0)  # sets current position as home
a.feed_to_length(-20000)  # relative move
a.feed_to_position(-20000)  # absolute move

# Monitor motor for 20 seconds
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

# Turn off the motor controllers
rel.set(1, 0)
rel.set(2, 0)
rel.set(3, 0)
