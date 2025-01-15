"""Control the linear actuators."""

import socket
import struct
import time
import re
import logging
import string


def stm_ascii_only(text):
    """Strip out non ASCII."""
    if (isinstance(text, (bytes, bytearray))):
        ret = ''.join([chr(i) if chr(i) in string.printable else ' ' for i in text])
        return ret.rstrip()

    return str(text)


class STP_Motor_SCL:
    """Control a motor using an Applied Motion Products STP motor driver."""

    ip = ''
    port = 7775  # UDP port. The TCP port is 7776
    local_port = 15000
    sock = None
    motor_gearing = 4000
    mechanical_gearing = 1.0  # Used if there are gears attached to the motor
    default_socket_timeout = 5

    def __init__(self, ip, local_port=None, logger=None):
        if logger is None:
            self._log = logging.getLogger()
        else:
            self._log = logger

        self.ip = ip
        if local_port is None:
            ll = re.match(r'(.*)\.(.*)\.(.*)\.(.*)', ip)
            port_offset = ll.group(4)
            self._log.info("port offset " + port_offset)
            self.local_port = 15000 + int(port_offset)
        else:
            self.local_port = local_port

        self._log.info("Initing Stm: IP=" + ip + " local UDP port = " + str(self.local_port))
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if self.sock is None:
            raise Exception("Unable to create new UDP socket")

        self.sock.bind(("0.0.0.0", self.local_port))

        self.sock.settimeout(self.default_socket_timeout)

        mv = self.get_model_revision()
        self._log.info("Model Revision is '" + str(mv) + "'")

        rv = self.get_revision_level()
        self._log.info("Revision Level is '" + str(rv) + "'")

    def ip_addr(self):  # noqa: D102
        return self.ip

    def setup_motor(self, accl_decl_rate=0.4, gearing=4000, jog_speed=0.4, velocity=0.4):
        """Set initial motor settings, gearing, modes and velocities."""
        self._log.info("Setting up motor...")
        self.stop_jogging()
        self.set_electronic_gearing(gearing)
        # self.set_velocity_max(1.0)
        self.set_velocity(velocity)

        self.set_acceleration_rate(accl_decl_rate)
        self.set_decceleration_rate(accl_decl_rate)
        self.set_jog_decceleration_rate(accl_decl_rate)
        self.set_jog_acceleration_rate(accl_decl_rate)
        self.set_jog_speed(jog_speed)
        self._log.info("Done Setting up motor...")

    def get_model_revision(self):  # noqa: D102
        s = self.scl_send_command("MV", 'none')
        return [x for x in s if x in string.printable]

    def get_revision_level(self):  # noqa: D102
        return self.scl_send_command("RV", 'value')

    def get_alarm_code(self):  # noqa: D102
        return self.scl_send_command("AL", 'value')

    def get_request_status(self):  # noqa: D102
        return self.scl_send_command("RS", 'value')

    def no_operation(self):  # noqa: D102
        return self.scl_send_command("NO")

    def reset(self):  # noqa: D102
        return self.scl_send_command("RE")

    def set_velocity_max(self, rps):  # noqa: D102
        return self.scl_send_command("VM" + str(round(rps, 4)))

    def set_jog_speed(self, rps):  # noqa: D102
        return self.scl_send_command("JS" + str(round(rps, 4)))

    def set_change_speed(self, rps):  # noqa: D102
        return self.scl_send_command("CS" + str(round(rps, 4)))

    def set_velocity(self, rps):  # noqa: D102
        return self.scl_send_command("VE" + str(round(rps, 4)))

    def check_accl_range(self, rpsps):  # noqa: D102
        if (rpsps < 0.167 or rpsps > 5461.167):
            self._log.error("ERROR: rpsps is out of range: " + str(rpsps))
            raise Exception("rpsps is out of range: " + str(rpsps))

    def set_acceleration_rate(self, rpsps):  # noqa: D102
        """ Minimum of 0.167 per manual."""
        self.check_accl_range(rpsps)
        return self.scl_send_command("AC" + (str)(rpsps))

    def set_decceleration_rate(self, rpsps):  # noqa: D102
        self.check_accl_range(rpsps)
        return self.scl_send_command("DE" + (str)(rpsps))

    def get_acceleration_rate(self):  # noqa: D102
        return self.scl_send_command("AC", 'value')

    def get_decceleration_rate(self):  # noqa: D102
        return self.scl_send_command("DE", 'value')

    def set_jog_acceleration_rate(self, rpsps):  # noqa: D102
        self.check_accl_range(rpsps)
        return self.scl_send_command("JA" + (str)(rpsps))

    def set_jog_decceleration_rate(self, rpsps):  # noqa: D102
        self.check_accl_range(rpsps)
        return self.scl_send_command("JL" + (str)(rpsps))

    def get_jog_acceleration_rate(self):  # noqa: D102
        return self.scl_send_command("JA", 'value')

    def get_jog_decceleration_rate(self):  # noqa: D102
        return self.scl_send_command("JL", 'value')

    def commence_jogging(self):  # noqa: D102
        return self.scl_send_command("CJ")

    def stop_jogging(self):  # noqa: D102
        return self.scl_send_command("SJ")

    def stop_and_kill(self, decel_rate=""):  # noqa: D102
        return self.scl_send_command("SK"+decel_rate)

    def move_distance(self, steps):  # noqa: D102
        return self.scl_send_command("DI" + (str)(steps))

    def feed_to_length(self, steps):  # noqa: D102
        self.move_distance(steps)
        self.scl_send_command("FL")

    def feed_to_position(self, steps):  # noqa: D102
        self._log.info("Feeding to " + str(steps))
        self.move_distance(steps)
        return self.scl_send_command("FP")

    def set_position_limit(self, steps):  # noqa: D102
        self.scl_send_command("PL" + (str)(steps))

    def get_position_limit(self):  # noqa: D102
        return self.scl_send_command("PL", 'value')

    def set_motor_enable(self):  # noqa: D102
        self.scl_send_command("ME")

    def set_motor_disable(self):  # noqa: D102
        self.scl_send_command("MD")

    def stop(self):  # noqa: D102
        self.scl_send_command("ST")

    def seek_home(self, append):  # noqa: D102
        return self.scl_send_command("SH" + (str)(append))

    def enable_input(self, append):  # noqa: D102
        return self.scl_send_command("SI" + (str)(append))

    def set_position(self, fv):  # noqa: D102
        return self.scl_send_command("SP" + (str)(fv))

    def get_mechanical_gearing(self):  # noqa: D102
        return self.mechanical_gearing

    def set_mechanical_gearing(self, mg):  # noqa: D102
        self.mechanical_gearing = mg

    def get_last_electronic_gearing(self):  # noqa: D102
        return self.motor_gearing

    def set_electronic_gearing(self, pulses_per_revolution):  # noqa: D102

        # 200=1.8 degrees steps
        # 400=0.9 degree steps
        # 800=0.045 degree steps
        self.motor_gearing = pulses_per_revolution
        return self.scl_send_command("EG" + (str)(pulses_per_revolution))

    def get_immediate_current(self):  # noqa: D102
        return self.scl_send_command("IC", 'value_hex_signed')*0.01  # [A]

    def get_immediate_temperature(self):  # noqa: D102
        return self.scl_send_command("IT", 'value_hex_signed')*0.1  # [V]

    def get_immediate_voltage(self):  # noqa: D102
        return self.scl_send_command("IU", 'value_hex_signed')*0.1  # [V]

    def get_immediate_velocity_actual(self):  # noqa: D102
        return self.scl_send_command("IV0", 'value_hex_signed')

    def get_immediate_velocity_target(self):  # noqa: D102
        return self.scl_send_command("IV1", 'value_hex_signed')

    def get_motor_current_rated(self):  # noqa: D102
        return self.scl_send_command("MC", 'value')

    def set_motor_current_rated(self, current):  # noqa: D102
        self.scl_send_command("MC" + str(current))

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

        for i in range(1, 15):
            try:
                data = ""
                data, addr = self.sock.recvfrom(1024)
                data = data.strip()
                self._log.info("Purged a packet from the RX socket: " + self.ip +
                               ": '" + str(data) + "'")

                if (data.find("%") != -1):
                    self._log.info("Got a percent...")
                    got_percent = True
                    break
            except socket.error:
                self._log.info("Timeout while purging RX socket, good...")
                break

        self.sock.settimeout(self.default_socket_timeout)

        self._log.info("Got percent = " + str(got_percent))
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
        self._log.info((str(send_time) + ": UDP target IP:", self.ip, "UDP target port:",
                        self.port, " CMD:", cmd))
        # print("Command:", command, ", Len = ", (str)(len(command)))

        if not self.sock.sendto(command, (self.ip, self.port)):
            raise Exception("Unable to send UDP command to motor")

        # time.sleep(0.010)
        data, addr = self.sock.recvfrom(1024)  # buffer size is 1024 bytes
        data = bytearray(data)
        rx_time = time.process_time()
        cmd_time = rx_time - send_time

        # for i in range(0,len(data)):
        #  print("data[",i,"]= '",data[i],"'")
        self._log.debug("Raw data from datagram is '" + stm_ascii_only(data.rstrip()) + "'")

        # The ack for an executed command is a % and a buffered command is a asterix *
        if ((cmd_type == 'executed' and data[2] != ord('%') and data[2] != ord('*'))):
            self._log.error("ERROR: received message: '" + str(data) + "'")
            self._log.error("ERROR: received message: '" + str(data[1]) + "', " + cmd_type)
            raise Exception("Did not get expected response from " + str(self.ip) + ", '" +
                            cmd_type + "' command '" + str(cmd) + "', Motor: '" + str(data) + "'")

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

        if (cmd_type == 'value_hex_signed'):
            m = re.search(r'^.*=([0-9A-Z\.]+)$', data)
            if m:
                # self._log.debug("Group is '" + str(m.group(1)) + "'")

                data = int(m.group(1), 16)

                if data > 0x7FFFFFFF:
                    data -= 0x100000000

                # self._log.debug("Data parsed is " + str(data))

        self._log.info(str(time.process_time()) + ": cmd_time = " + str(cmd_time) +
                       " Return data is '" + stm_ascii_only(str(data)) + "'")
        return data
