"""Global variables."""

from pathlib import Path
import os

# Hard coded defaults. Could move these to a config file.
if os.name == 'nt':
    projectDir = Path(r'C:\Users\GavinMacaulay\OneDrive - Aqualyd Limited\Documents') / \
                   Path(r'Aqualyd\Projects\2023-09 AAD Calibration kit')
else:  # linux
    projectDir = Path('/home/adec/ADEC-code')

logDirectory = projectDir/'logs'
dbDirectory = logDirectory

db_file = dbDirectory/'adec.db'

echo_file = logDirectory/'echodata.csv'

deploy_dir = projectDir/'ADEC-code'/'resources'
# deploy_file = deploy_dir/'AD2CP_100kHz_101610_ADECcal.deploy'
deploy_file = deploy_dir/'AD2CP_100kHz_101610_calibrate_with_currents.deploy'

nortek_port = 9001  # for communicating over TCP with the nortek

# Make the various directories, if not already done.
os.makedirs(logDirectory, exist_ok=True)
os.makedirs(dbDirectory, exist_ok=True)
