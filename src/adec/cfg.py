"""Global variables and settings."""

from pathlib import Path
import os

# Hard coded defaults. Could move these to a config file.
if os.name == 'nt':
    projectDir = Path(r'C:\Users\GavinMacaulay\OneDrive - Aqualyd Limited\Documents') / \
                   Path(r'Aqualyd\Projects\2023-09 AAD Calibration kit')
else:  # linux
    projectDir = Path('/home/adec')

logDirectory = projectDir/'logs'
dbDirectory = logDirectory
db_file = dbDirectory/'adec.db'  # sqlite3 database

# Make the various directories, if not already done.
os.makedirs(logDirectory, exist_ok=True)
os.makedirs(dbDirectory, exist_ok=True)

#######################################
# Electronics cylinder internal sensors 

# How often to measure the internal environmental sensors
environmental_interval = 5  # [s]

#######################################
# Linear actuators

# Linear motor controller id to linear actuator potentiometer ADC channel
linear_ADC_channel = {'1': 16, '2': 15, '3': 14}

# ADC channel that measures the input voltage to the linear actuator potentiometers
linear_ADC_ref_channel = 1

#######################################
# Rotary actuators

rotary_port1 = '/dev/ttySC0'  # RS232 comms

#######################################
# Acoustic modem

modem_port = '/dev/ttySC5'  # RS422 comms
status_interval = 30  # [s] Time between sending of status messages over acoustic modem

#######################################
# Nortek Signature100 echosounder

nortek_port = 9001  # for communicating over TCP with the nortek
nortek_ip = ''  # will cause a search for norteks on the local network
#nortek_ip = '192.168.1.192'  # only for developing (speeds up starting of communication)

deploy_dir = projectDir/'ADEC-code'/'resources'
# deploy_file = deploy_dir/'AD2CP_100kHz_101610_ADECcal.deploy'
deploy_file = deploy_dir/'AD2CP_100kHz_101610_calibrate_with_currents.deploy'

# File that contains Signature100 backscatter data
echo_file = logDirectory/'echodata.csv'  # 

# calculate average current over this many ADCP pings
current_average_over = 15
