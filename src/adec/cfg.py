"""Global variables and settings."""

import os
from collections import namedtuple
from pathlib import Path

# Hard coded defaults. Could move these to a config file.
if os.name == 'nt':
    projectDir = Path(r'.')
else:  # linux
    projectDir = Path('/home/adec')

programDir = projectDir/'ADEC-code/src/adec'
logDirectory = projectDir/'logs'
dbDirectory = logDirectory
db_file = dbDirectory/'adec.db'  # sqlite3 database

run_nortek_program = programDir/'run_sig100.py'

mission_plan_file = projectDir/'mission_plan.toml'

adec_controller_program = programDir/'controller.py'

# Make the various directories, if not already done.
os.makedirs(logDirectory, exist_ok=True)
os.makedirs(dbDirectory, exist_ok=True)

######################################
# Controller settings
# Parameters for deciding if the ADEC is stationary at a depth
depth_over = 60.0  # [s] depth averaging time period
max_age = 60.0  # [s] depths older than this aren't used
depth_tol = 20.0  # [m]
std_tol = 5.0  # [m]
shallow_depth = 50.0  # [m]
out_of_water_depth = 5.0  # [m]]

# Durations to wait between checking depth
wait_shallow = 5  # [s] when shallow
wait_deep = 30  # [s] when deep

in_water_recheck = 30  # [s]]
nortek_recheck = 30  # [s]]

######################################
# Stack values for the SequentMicrosystems boards
serial_ports_stack = 1
universal_inputs_stack = 2  # ADC
solid_state_relays_stack = 0
mechanical_relays_stack = 4

######################################
# Equipment/relay relationships
rs = namedtuple('relay_stack', ['stack', 'relay'])

relays = {'ct_sensor': rs(solid_state_relays_stack, 5),
          'linear_1': rs(solid_state_relays_stack, 1),
          'linear_2': rs(solid_state_relays_stack, 2),
          'linear_3': rs(solid_state_relays_stack, 3),
          '48VDC_supply': rs(solid_state_relays_stack, 16),
          'nortek_1': rs(mechanical_relays_stack, 1),
          'nortek_2': rs(mechanical_relays_stack, 2),
          'nortek_3': rs(mechanical_relays_stack, 3),
          'nortek_4': rs(mechanical_relays_stack, 4),
          'modem': rs(mechanical_relays_stack, 6),
          'rotary_1': rs(mechanical_relays_stack, 8),
          'rotary_2': rs(mechanical_relays_stack, 7),
          }

######################################
# Electronics cylinder internal sensors

# How often to measure the internal environmental sensors
environmental_interval = 5  # [s]

#######################################
# Linear actuators & transducer platform

# Linear motor controller id to linear actuator potentiometer ADC channel
linear_ADC_channel = {'1': 16, '2': 15, '3': 14}

# ADC channel that measures the input voltage to the linear actuator potentiometers
linear_ADC_ref_channel = 1

# MAC addresses of the ADEC STF stepper motor controllers.
stf_mac = ['68:27:19:ba:c0:77',
           '68:27:19:ba:94:bb',
           '68:27:19:ba:b1:cf']

# And matching names
stf_label = ['3', '2', '1']

# Limits on platform position
roll_limit = 15  # [deg]
pitch_limit = 15  # [deg]

# If a requested platform movement results in linear actuator movements
# of less than this, the platform won't move
movement_tolerance = 0.0025  # [m]

linear_stack = relays['linear_1'].stack
linear_relays = [relays[r].relay for r in ['linear_1', 'linear_2', 'linear_3']]

# Geometry of the ADEC platform and the actuator attachment points
actuatorMinLength = 0.642  # [m]
actuatorStroke = 0.200  # [m]
actuatorMaxLength = actuatorMinLength + actuatorStroke  # [m]

actuatorSpeed = 2.0  # [mm/s]

# Coordinates of the actuator connections to the base (x,y,z) [m]
actBase = [[0.0, 0.0, 0.0],  # act 1
           [0.5911, 1.0239, 0.0],  # act 2
           [-0.5911, 1.0239, 0.0]]  # act 3

# Coordinates of the actuator connections to the platform (x,y) [m]
actPlatform = [[0.0, -0.3800],  # act 1
               [0.3594, 0.5875],  # act 2
               [-0.3594, 0.5875]]  # act 3 (x,y) [m]

# Predefined platform positions

# These are valid when the plate is level
height_limit_min = 0.52  # [m]
height_limit_max = 0.68  # [m]
height_centre = (height_limit_max + height_limit_min)/2

# values are pitch [deg], roll [deg], height [m]
platform_pos = {'retract': [0.0, 0.0, height_centre],
                'swap': [0.0, 0.0, height_limit_max],
                'calibrate': [0.0, 0.0, height_centre]}

platform_lengths = {'retract':   [0.1, 0.1, 0.1],
                    'swap':      [0.2, 0.2, 0.2],
                    'calibrate': [0.1, 0.1, 0.1]}


#######################################
# CT sensor

ct_port = '/dev/ttySC3'
# ct_port = '/dev/serial/by-id/usb-FTDI_USB-RS232-WE_AV0LF6Q7-if00-port0'
ct_baudrate = 9600

ct_stack = relays['ct_sensor'].stack
ct_relay = relays['ct_sensor'].relay

# Conductivity less than this means that the ADEC is out of water.
# Seawater is around 50 mS/cm, freshwater is 0.5 to 1.5. Pure water
# is around 0.0
ct_cond_out_of_water = 0.05
# ct_cond_out_of_water = -1.00  # for testing in air

#######################################
# Rotary actuators

# rotary_port1 = '/dev/ttySC2'
# rotary_port2 = '/dev/ttySC0'
rotary_port = {
     1: '/dev/serial/by-id/usb-FTDI_USB-RS232-WE_AV0LF3D6-if00-port0',
     2: '/dev/serial/by-id/usb-FTDI_USB-RS232-WE_AV0LND01-if00-port0'
}

rot_timeout = 600  # [s]

# Absolute angular rotation needed for retrieved and deployed sphere/weight
r_stowed_angle = {1: 44500, 2: 0}  # [deg] almost tight in frame
r_deployed_angle = {1: 31110, 2: 0}  # [deg]  6 m below frame

# New way of controlling the winch lines. Each item in the list sets the
# winch line out to move.
# Running the items in reverse goes from deployed to retrieved.
# Movement for both winches in a step happens simultaneously.
# Speed is in RPM
# Distance out is in degrees of relative rotation of the winch drum
# w1 has the sphere lines
# w2 has the weight line

#line_control = [
#    {'r1': 0, 'r2': 0, 's1': 9.0, 's2': 4.5, 'label': 'sphere and weight retrieved'},
#    {'r1': 0, 'r2': -7773, 's1': 9.0, 's2': 9.0, 'label': 'weight load on sphere lines'},
#    {'r1': -7137, 'r2': -3862, 's1': 9.0, 's2': 4.5, 'label': 'fully deployed'},
#]

#line_control = [
#    {'r1': 0, 'r2': 0, 's1': 9.0, 's2': 4.5, 'label': 'sphere and weight retrieved'},
#    {'r1': 0, 'r2': -360, 's1': 9.0, 's2': 9.0, 'label': 'weight load on sphere lines'},
#    {'r1': -360, 'r2': -360, 's1': 9.0, 's2': 4.5, 'label': 'fully deployed'},
#]

line_control = [
    {'r1': 7137, 'r2': 0, 's1': 9.0, 's2': 9.0, 'label': 'deploy'},
]

# Diameter of the winch drums
w1_diameter = 0.040  # [m]
w2_diameter = 0.080  # [m]

r_stack = {1: relays['rotary_1'].stack, 2: relays['rotary_2'].stack}
r_relay = {1: relays['rotary_1'].relay, 2: relays['rotary_2'].relay}

#######################################
# Acoustic modem

# modem_port = '/dev/ttySC5'  # RS422 comms
modem_port = '/dev/serial/by-id/usb-FTDI_USB-RS422_Cable_FT875LU2-if00-port0'
status_interval = 30  # [s] Time between sending of status messages over acoustic modem

# Database data older than this is ignored when forming the status message
recent_period = 480  # [s]

modem_stack = relays['modem'].stack
modem_relay = relays['modem'].relay

#######################################
# Nortek Signature100 echosounder

nortek_port = 9001  # for communicating over TCP with the nortek

deploy_dir = projectDir/'ADEC-code'/'resources'
deploy_file = deploy_dir/'AD2CP_100kHz_101610_calibrate_with_currents.deploy'

# File that contains Signature100 backscatter data
echo_file = logDirectory/'echodata.csv'

# calculate average current over this many ADCP pings
current_average_over = 15

# The factory set offset to the pressure sensor
factory_pressure_offset = 950  # [hPa]
# These are used to convert between pressure and depth
seawater_density = 1023.6  # [kg/m^3]
gravity = 9.80665  # [m/s^2]

nortek_stack = relays['nortek_1'].stack
nortek_relays = [relays[r].relay for r in ['nortek_1', 'nortek_2', 'nortek_3', 'nortek_4']]

# Time to wait after powering on a nortek before it's available for use
nortek_wakeup_time = 30  # [s]
