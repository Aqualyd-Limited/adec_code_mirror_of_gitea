"""Control the linear actuators."""

import logging
import re
import socket
import string
import struct
import time

import cfg
import lib16univin
import SM16relind

relay = SM16relind.SM16relind(cfg.linear_stack)


def power_on(names: list):
    """
    Parameters
    ----------
    names :
        List of int or int'able str
    """
    for r in names:
        relay.set(int(r), 1)
        time.sleep(0.5)


def power_off(names: list):
    for r in names:
        relay.set(int(r), 0)


class Linear:
    """Control a linear actuator using the STF motor controller."""

    def __init__(self, name: str, ip: str):

        self.distance_per_rev = 0.0625 * 0.0254  # [m/rev] 0.0625 inches per rev
        self.steps_per_rev = 200  # [steps/rev] from motor specs
        self.steps_per_m = self.steps_per_rev / self.distance_per_rev  # [steps/m]
        self.stroke = 8 * 0.0254  # [m] 8 inch actuator
        self.ip = ip
        self.name = name
        self.a = None  # will be a STFMotor() instance

        # These are the calibrated ratios of potV/refV at min and max actuator
        # extension
        self.pot_ratio_min = 0.0382
        self.pot_ratio_max = 0.9828

        self.relay = SM16relind.SM16relind(0)

        logging.debug('Using %g motor steps/m for actuator %s', self.steps_per_m, self.name)

        # Setup ADC for the potentiometer in the linear actuator
        self.pot = lib16univin.SM16univin(stack=2)
        self.adc_channel = cfg.linear_ADC_channel[self.name]
        self.adc_ref_channel = cfg.linear_ADC_ref_channel

    def __str__(self):
        return f'Linear actuator {self.name} at IP address {self.ip}'

    def connect(self):
        """Connect to and configure the motor controller."""

        self.a = STFMotor(self.ip)
        revs = self.speed_to_revs(cfg.actuatorSpeed)
        logging.info(f'Linear actuator speed set to {cfg.actuatorSpeed} mm/s')
        logging.info(f'Setting linear actuator speed to {revs:.2f} rpm')
        self.a.setup_motor(velocity=revs, accl_decl_rate=2, gearing=self.steps_per_rev)
        self.a.set_motor_current_rated(3.0)

        # Using the potentiometer calculate the position of the extension and set
        # the correct number of absolute steps in the motor controller.
        abs_steps = round(self.at() * self.steps_per_m)  # [steps]
        logging.debug('Actuator is at absolute position of %.1f mm', self.at()*1e3)
        self.a.set_position(abs_steps)
        logging.debug('Set controller current step value to %d', abs_steps)

    def enable(self):
        if self.a:
            self.a.set_motor_enable()

    def disable(self):
        if self.a:
            self.a.set_motor_disable()

    def disconnect(self):
        """Stop motor and close Ethernet connection to motor driver."""

        if self.a:
            self.disable()
            self.a.close()

    def halt(self):
        """Stop immediately and clear command queue."""
        if self.a:
            self.a.stop_and_kill('D')

    def enabled(self):
        """Is the controller enabled?"""
        if not self.a:
            return False

        s = self.a.get_request_status()
        if 'D' in s:
            return False

        if 'R' in s:
            return True

        return None

    def collate_status(self):
        """Collate status information about the linear actuators."""
        vel, curr, volt, temp = self.stats()
        id = self.id
        pos = self.at()
        status = 'enabled' if self.enabled() else 'disabled'

        # Uncomment this when able to test it
        # utils.add_linear_data(id, temp, volt, curr, pos, status)

    def stats(self) -> tuple[float]:
        """Stats from the motor controller."""
        vel = self.a.get_immediate_velocity_actual()  # [rev/minute]
        curr = self.a.get_immediate_current()  # [A]
        volt = self.a.get_immediate_voltage()  # [V]
        temp = self.a.get_immediate_temperature()  # [V]
        return vel, curr, volt, temp

    def at(self, num_readings: int = 10) -> float:
        """Get absolute extension of actuator.

        This can be called regardless of whether a connection has been made
        to the motor controller.

        Returns extension [m]
        """
        # Read ADC, take multiple samples and average
        wiperV = 0.0
        refV = 0.0
        for _ in range(num_readings):
            wiperV += self.pot.get_u_in(self.adc_channel)  # [V]
            refV += self.pot.get_u_in(self.adc_ref_channel)  # [V]
            time.sleep(0.004)  # = 1/250 to go slower than the ADC sample rate
        wiperV /= num_readings
        refV /= num_readings
        logging.debug('Actuator %s wiper voltage is %.2f V', self.name, wiperV)
        logging.debug('Actuator %s reference voltage is %.2f V', self.name, refV)

        # Calculate actuator extension in physical units
        position = ((wiperV/refV) - self.pot_ratio_min)\
            / (self.pot_ratio_max - self.pot_ratio_min) * self.stroke  # [m]

        return position

    def goto(self, extension: float):
        """Goto absolute actuator extension."""
        if extension < 0.0 or extension > self.stroke:
            logging.warning('Extension of %.1f m is outside allowed extensions', extension)
            return

        # This is the number of steps required from fully retracted
        step_target = int(round(extension * self.steps_per_m))

        logging.debug('Going to extension of %.1f mm', extension*1e3)
        logging.debug('This is absolute steps of %d', step_target)
        # Absolute position request
        self.a.feed_to_position(step_target)
        # TODO: - consider monitoring the position and applying feedback. This will
        # deal with the motor missing steps.


    def jog_setup(self, timeout):
        """Also sets up the watchdog timer."""
        try:
            self.a.set_jog_acceleration_rate(10.0)
            self.a.set_jog_decceleration_rate(10.0)

            self.a.set_watchdog_action('14')  # 14 = stop and remain enabled
            # timeout is only read at powerup
            r=self.set_watchdog_timeout(timeout)  # non-zero enables the timeout
            return(r)
        except RuntimeError as e:
            print('Error setting jog (de/a)cceleration')

    def set_watchdog_timeout(self, timeout):
        self.a.set_watchdog_timeout(timeout)

    def jog(self, speed: int):
        """Move the actuator at given speed with timeout [ms].

        speed is mm/s
        """

        # set the direction of jogging

        try:
            if speed < 0:
                self.a.move_distance(-20000)  # only the sign matters here
            else:
                self.a.move_distance(20000)  # only the sign matters here

            # s = speed / 1000 / self.distance_per_rev  # [rev/s]
            s = self.speed_to_revs(speed)

            self.a.set_jog_speed(abs(s))  # units are revolutions per second
            self.a.commence_jogging()
        except RuntimeError as e:
            print('jog commands errored, continuing')
        # self.a.set_watchdog_timeout(0)  # A 0 value disables the timeout

    def get_status(self):
        return self.a.get_request_status()

    def speed_to_revs(self, speed):
        """Convert speed in mm/s to resolutions per second of the linear actuators."""
        return speed / 1000 / self.distance_per_rev

def stm_ascii_only(text):
    """Strip out non ASCII."""
    if isinstance(text, (bytes, bytearray)):
        ret = ''.join([chr(i) if chr(i) in string.printable else ' ' for i in text])
        return ret.rstrip()

    return str(text)


class STFMotor:
    """Control a motor using an Applied Motion Products STP motor driver."""

    ip = ''
    port = 7775  # UDP port. The TCP port is 7776
    local_port = 15000
    sock = None
    motor_gearing = 200
    mechanical_gearing = 1.0  # Used if there are gears attached to the motor
    default_socket_timeout = 5

    def __init__(self, ip, local_port=None, logger=None):

        self.ip = ip
        if local_port is None:
            ll = re.match(r'(.*)\.(.*)\.(.*)\.(.*)', ip)
            port_offset = ll.group(4)
            logging.debug("port offset %s", port_offset)
            self.local_port = 15000 + int(port_offset)
        else:
            self.local_port = local_port

        logging.debug("Initing Stm: IP=%s local UDP port = %d", ip, self.local_port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if self.sock is None:
            raise RuntimeError("Unable to create new UDP socket")

        self.sock.bind(("0.0.0.0", self.local_port))

        self.sock.settimeout(self.default_socket_timeout)

        mv = self.get_model_revision()
        logging.debug("Model Revision is %s", mv)

        rv = self.get_revision_level()
        logging.debug("Revision Level is %d", rv)

    def ip_addr(self):
        return self.ip

    def setup_motor(self, accl_decl_rate=0.5, gearing=200, jog_speed=0.4, velocity=0.4):
        """Set initial motor settings, gearing, modes and velocities."""
        logging.info("Setting up motor...")
        self.stop_jogging()
        self.set_electronic_gearing(gearing)
        # self.set_velocity_max(1.0)
        self.set_velocity(velocity)

        self.set_acceleration_rate(accl_decl_rate)
        self.set_decceleration_rate(accl_decl_rate)
        self.set_jog_decceleration_rate(accl_decl_rate)
        self.set_jog_acceleration_rate(accl_decl_rate)
        self.set_jog_speed(jog_speed)

    def set_watchdog_timeout(self, timeout: int = 0):
        # Is only read at power up
        return self.scl_send_command(f'ZS{timeout}')

    def set_watchdog_action(self, mode: str):
        return self.scl_send_command(f'ZA{mode}')

    def get_model_revision(self):
        s = self.scl_send_command("MV", 'none')
        return ''.join([x for x in s if x in string.printable])

    def get_revision_level(self):
        return self.scl_send_command("RV", 'value')

    def get_alarm_code(self):
        return self.scl_send_command("AL", 'value')

    def get_request_status(self):
        return self.scl_send_command("RS", 'value')

    def no_operation(self):
        self.scl_send_command("NO")

    def reset(self):
        self.scl_send_command("RE")

    def set_velocity_max(self, rps):
        self.scl_send_command("VM" + str(round(rps, 4)))

    def set_jog_speed(self, rps):
        self.scl_send_command("JS" + str(round(rps, 4)))

    def set_change_speed(self, rps):
        self.scl_send_command("CS" + str(round(rps, 4)))

    def set_velocity(self, rps):
        self.scl_send_command("VE" + str(round(rps, 4)))

    def check_accl_range(self, rpsps):
        if (rpsps < 0.167 or rpsps > 5461.167):
            logging.error("ERROR: rpsps is out of range: %f", rpsps)
            raise ValueError("rpsps is out of range: " + str(rpsps))

    def set_acceleration_rate(self, rpsps):
        """ Minimum of 0.167 per manual."""
        self.check_accl_range(rpsps)
        self.scl_send_command("AC" + (str)(rpsps))

    def set_decceleration_rate(self, rpsps):
        self.check_accl_range(rpsps)
        self.scl_send_command("DE" + (str)(rpsps))

    def get_acceleration_rate(self):
        return self.scl_send_command("AC", 'value')

    def get_decceleration_rate(self):
        return self.scl_send_command("DE", 'value')

    def set_jog_acceleration_rate(self, rpsps):
        self.check_accl_range(rpsps)
        self.scl_send_command("JA" + (str)(rpsps))

    def set_jog_decceleration_rate(self, rpsps):
        self.check_accl_range(rpsps)
        self.scl_send_command("JL" + (str)(rpsps))

    def get_jog_acceleration_rate(self):
        return self.scl_send_command("JA", 'value')

    def get_jog_decceleration_rate(self):
        return self.scl_send_command("JL", 'value')

    def commence_jogging(self):
        self.scl_send_command("CJ")

    def stop_jogging(self):
        self.scl_send_command("SJ")

    def stop_and_kill(self, decel_rate=""):
        self.scl_send_command("SK"+decel_rate)

    def move_distance(self, steps):
        self.scl_send_command("DI" + (str)(steps))

    def feed_to_length(self, steps):
        self.move_distance(steps)
        self.scl_send_command("FL")

    def feed_to_position(self, steps):
        logging.info("Feeding to %d steps", steps)
        self.move_distance(steps)
        self.scl_send_command("FP")

    def set_position_limit(self, steps):
        self.scl_send_command("PL" + (str)(steps))

    def get_position_limit(self):
        return self.scl_send_command("PL", 'value')

    def set_motor_enable(self):
        self.scl_send_command("ME")
    def set_motor_disable(self):
        if self.sock:
            self.scl_send_command("MD")

    def stop(self):
        self.scl_send_command("ST")

    def seek_home(self, append):
        self.scl_send_command("SH" + (str)(append))

    def enable_input(self, append):
        self.scl_send_command("SI" + (str)(append))

    def set_position(self, fv):
        self.scl_send_command("SP" + (str)(fv))

    def get_mechanical_gearing(self):
        return self.mechanical_gearing

    def set_mechanical_gearing(self, mg):
        self.mechanical_gearing = mg

    def get_last_electronic_gearing(self):
        return self.motor_gearing

    def set_electronic_gearing(self, pulses_per_revolution):

        # 200=1.8 degrees steps
        # 400=0.9 degree steps
        # 800=0.045 degree steps
        self.motor_gearing = pulses_per_revolution
        return self.scl_send_command("EG" + (str)(pulses_per_revolution))

    def get_immediate_current(self):
        return self.scl_send_command("IC", 'value_hex_signed')*0.01  # [A]

    def get_immediate_temperature(self):
        return self.scl_send_command("IT", 'value_hex_signed')*0.1  # [V]

    def get_immediate_voltage(self):
        return self.scl_send_command("IU", 'value_hex_signed')*0.1  # [V]

    def get_immediate_velocity_actual(self):
        return self.scl_send_command("IV0", 'value_hex_signed')

    def get_immediate_velocity_target(self):
        return self.scl_send_command("IV1", 'value_hex_signed')

    def get_motor_current_rated(self):
        return self.scl_send_command("MC", 'value')

    def set_motor_current_rated(self, current):
        self.scl_send_command(f"MC{current:.1f}")

    def teardown(self):
        """Stop the motor before disconnecting."""
        self.stop_jogging()
        self.close()

    def close(self):
        """Close the socket used to communicate with the motor."""
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    def purge_rx_socket(self):
        """Purges old data that has come in via UDP."""
        got_percent = False

        # Note: After sending the stop and kill command there are various packets that come back
        # from the motor that need to be purged
        self.sock.settimeout(3)

        for _ in range(1, 15):
            try:
                data = ""
                data, _ = self.sock.recvfrom(1024)
                data = data.strip()
                logging.debug("Purged a packet from the RX socket: %s:%s", self.ip, data)

                if data.find("%") != -1:
                    logging.debug("Got a percent...")
                    got_percent = True
                    break
            except socket.error:
                logging.debug("Timeout while purging RX socket, good...")
                break

        self.sock.settimeout(self.default_socket_timeout)

        logging.debug("Got percent = %s", got_percent)
        return got_percent

    def scl_send_command(self, cmd, cmd_type='executed'):
        """Talk to the motor."""
        # Note: the STM32 is modal. If you power it up and connect via TCP,
        # it seems to got into TCP mode and no longer handles UDP. You have to
        # reset it to get it back into UDP mode.
        pack_data = "BB" + str(len(cmd)) + "sc"
        # print("pack_data:", pack_data)

        command = struct.pack(pack_data, 0, 7, cmd.encode('ASCII'), '\r'.encode('ASCII'))

        send_time = time.process_time()
        logging.debug("%s: UDP target IP:%s UDP target port:%s CMD:%s",
                        str(send_time), self.ip, self.port, cmd)

        if not self.sock.sendto(command, (self.ip, self.port)):
            raise RuntimeError("Unable to send UDP command to motor")

        # time.sleep(0.010)
        data, _ = self.sock.recvfrom(1024)  # buffer size is 1024 bytes
        data = bytearray(data)
        rx_time = time.process_time()
        cmd_time = rx_time - send_time

        # for i in range(0,len(data)):
        #  print("data[",i,"]= '",data[i],"'")
        logging.debug("Raw data from datagram is %s", stm_ascii_only(data.rstrip()))

        # The ack for an executed command is a % and a buffered command is a asterix *
        if (cmd_type == 'executed' and data[2] != ord('%') and data[2] != ord('*')):
            logging.error("ERROR: received message: '%s'", data)
            logging.error("ERROR: received message: '%s', %s", data[1], cmd_type)
            raise RuntimeError("Did not get expected response from " + str(self.ip) + ", '" +
                               cmd_type + "' command '" + str(cmd) + "', Motor: '" +
                               str(data) + "'")

        if data[0] == 0 and data[1] == 7:
            data[0] = ord(' ')
            data[1] = ord(' ')

        data = data[2:].decode('ASCII', errors='replace')
        data = data.strip()

        if cmd_type == 'value':
            data = re.sub('.*?=', '', data)

        data = data.strip()
        if (cmd_type == 'value' and re.match(r'^[0-9\.]+$', data)):
            data = float(data)

        if cmd_type == 'value_hex_signed':
            m = re.search(r'^.*=([0-9A-Z\.]+)$', data)
            if m:
                logging.debug("Group is '%s'", str(m.group(1)))

                data = int(m.group(1), 16)

                if data > 0x7FFFFFFF:
                    data -= 0x100000000

                logging.debug("Data parsed is %s", str(data))

        logging.debug("%f: %f: Return data is '%s'", time.process_time(), cmd_time,
                       stm_ascii_only(str(data)))
        return data
