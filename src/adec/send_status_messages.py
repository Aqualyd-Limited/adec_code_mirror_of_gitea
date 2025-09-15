"""Send status messages to the surface using the acoustic modem."""

from time import sleep
import traceback
import serial
import utils
import cfg
import logging
import tomllib

db = None  # database connection
ser = None  # serial port for modem

def run():

    # Load the mission plan
    with open(cfg.mission_plan_file, 'rb') as f:
        config = tomllib.load(f)
    atm_p = config['atm_pressure']  # [hPa]

    logging.info('Opening database')
    db = utils.database(cfg.db_file)

    # Pause until we're in water
    while not db.in_water(cfg.recent_period):
        logging.info('ADEC not in water')
        sleep(cfg.status_interval)

    logging.info('Turning on modem')
    utils.modem_power(1)  # turn on
    logging.info('Waiting for modem to power up')
    sleep(10)  # TODO Check if this is sufficient!

    logging.info('Connecting to acoustic modem on port %s', cfg.modem_port)
    ser = serial.Serial(port=cfg.modem_port, baudrate=9600)

    # Common where clause for all queries
    where = "WHERE (julianday(datetime('now')) - julianday(datetime))*86400 <= ? "\
            "ORDER BY datetime DESC LIMIT 1"
    recent = cfg.recent_period  # [s]

    while True:
        # Get status info from the database
        sql = 'SELECT current, voltage, temperature, humidity FROM environment ' + where
        r = db.execute(sql, (recent,)).fetchone()
        if r and len(r) >= 4:
            env_current = f'{r[0]:.2f}'
            env_voltage = f'{r[1]:.2f}'
            env_temp = f'{r[2]:.1f}'
            env_humidity = f'{r[3]:.0f}'
        else:
            env_current = env_voltage = env_temp = env_humidity = ''

        sql = 'SELECT temperature, salinity FROM ct ' + where
        r = db.execute(sql, (recent,)).fetchone()
        if r and len(r) >= 2:
            ct_temp = f'{r[0]:.1f}'
            if r[1]:
                ct_salinity = f'{r[1]:.1f}'
            else:
                ct_salinity = ''
        else:
            ct_temp = ct_salinity = ''

        sql = 'SELECT serial, pitch, roll, pressure FROM ping_metadata ' + where
        r = db.execute(sql, (recent,)).fetchone()
        if r and len(r) >= 4:
            serial_no = f'{r[0]:d}'
            pitch = f'{r[1]:.1f}'
            roll = f'{r[2]:.1f}'
            depth = f'{utils.pressure_to_depth(r[3], atm_p):.1f}'
        else:
            serial_no = pitch = roll = depth = ''

        sql = 'SELECT vel_east, vel_north FROM currents ' + where
        r = db.execute(sql, (recent,)).fetchone()
        if r and len(r) >= 2:
            adcp_east = f'{r[0]:.1f}'
            adcp_north = f'{r[1]:.1f}'
        else:
            adcp_east = adcp_north = ''

        r = db.execute('SELECT activity FROM status ' + where, (recent,)).fetchone()
        if r and len(r) >= 1:
            adec_activity = r[0]  # convert to a number for each mode state
        else:
            adec_activity = ''

        # Format into a concise text string
        msg = ','.join(['$PADEC', utils.get_time_now(), env_current, env_voltage, env_temp, env_humidity,
                        ct_temp, ct_salinity, depth, adcp_east, adcp_north, adec_activity,
                        serial_no, pitch, roll])
        m = msg + '*' + utils.NMEAchecksum(msg[1:]) + '\r\n'

        # And send it
        if db.in_water(cfg.recent_period) and adec_activity is not 'CALIBRATING':
            logging.info('Sending %d byte message: "%s"', len(m), m)
            ser.write(m.encode('ASCII'))

            # Keep a db record of what was sent to the surface
            db.add_comms_data('up', m)
        else:
            logging.info('ADEC has come out of the water, no message sent')

        # and then the message messages
        send_msgs = True
        if send_msgs:
            r = db.execute('SELECT msg from messages ' + where, (recent,)).fetchone()
            if r and len(r) >= 1:
                adec_last_msg = r[0]
            else:
                adec_last_msg = ''
            logging.info('Last ADEC message in database is: "%s"', adec_last_msg)

            if len(adec_last_msg):
                msg = ','.join(['$PADEM', utils.get_time_now(), adec_last_msg])
                m = msg + '*' + utils.NMEAchecksum(msg[1:]) + '\r\n'

                if db.in_water(cfg.recent_period) and adec_activity is not 'CALIBRATING':
                    logging.info('Sending %d byte message: "%s"', len(m), m)
                    ser.write(m.encode('ASCII'))

                    # Keep a db record of what was sent to the surface
                    db.add_comms_data('up', m)

        sleep(cfg.status_interval)

def cleanup():
    if db:
        logging.info('Closing database connection')
        db.close()

    if ser:
        logging.info('Closing connection to modem')
        ser.close()

    logging.info('Turning off modem')
    utils.modem_power(0)

    logging.info('Ending status program')


if __name__ == "__main__":

    utils.setupLogging(cfg.logDirectory, 'status', level=logging.INFO)

    try:
        logging.info('Starting status program')
        run()
    except KeyboardInterrupt:
        logging.info('Caught keyboard interrupt')
    except Exception as err:
        tb = traceback.format_exception(err)
        logging.error(''.join(tb).replace('\n', ' '))
    finally:
        cleanup()
