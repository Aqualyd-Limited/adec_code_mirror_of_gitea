"""Global variables."""

from pathlib import Path

# Hard coded defaults. Could move these to a config file.
projectDir = Path(r'C:\Users\GavinMacaulay\OneDrive - Aqualyd Limited\Documents') / \
               Path(r'Aqualyd\Projects\2023-09 AAD Calibration kit')
logDirectory = projectDir/'logs'
dbDirectory = logDirectory

db_file = dbDirectory/'adec.db'

echo_file = logDirectory/'echodata.csv'

deploy_dir = projectDir/'ADEC-code'/'resources'
# deploy_file = deploy_dir/'AD2CP_100kHz_101610_ADECcal.deploy'
deploy_file = deploy_dir/'AD2CP_100kHz_101610_calibrate_with_currents.deploy'

nortek_port = 9001  # for communicating over TCP with the nortek
