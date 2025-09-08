"""Simple class to get current and voltage from an INA260 sensor.

Obtained from https://github.com/charkster/INA260/tree/master and
modified mainly for formatting and syntax.
"""
import smbus


class INA260:
    _INA260_DEVICE_ADDRESS = 0x40
    _INA260_CONFIG_ADDR = 0x00
    _INA260_CURRENT_ADDR = 0x01
    _INA260_BUS_VOLTAGE_ADDR = 0x02
    _INA260_BUS_VOLTAGE_LSB = 1.25  # [mV]
    _INA260_CURRENT_LSB = 1.25  # [mA]

    def __init__(self, dev_address=_INA260_DEVICE_ADDRESS):
        self.i2c = smbus.SMBus(1)  # /dev/i2c-1
        self.dev_address = dev_address

    def power(self) -> float:
        """Return power [W]."""
        return 0.0

    def voltage(self) -> float:
        """Return voltage [V]."""
        raw_read = self.i2c.read_i2c_block_data(self.dev_address,
                                                self._INA260_BUS_VOLTAGE_ADDR, 2)
        word_rdata = raw_read[0] * 256 + raw_read[1]
        vbus = float(word_rdata) / 1000.0 * self._INA260_BUS_VOLTAGE_LSB
        return vbus

    def current(self) -> float:
        """Return current [A]."""
        raw_read = self.i2c.read_i2c_block_data(self.dev_address,
                                                self._INA260_CURRENT_ADDR, 2)
        word_rdata = raw_read[0] * 256 + raw_read[1]
        current_twos_compliment = word_rdata
        current_sign_bit = current_twos_compliment >> 15
        if (current_sign_bit == 1):
            current = (float(self._twos_compliment_to_int(current_twos_compliment, 16)) / 1000.0
                       * self._INA260_CURRENT_LSB)
        else:
            current = (float(current_twos_compliment) / 1000.0 * self._INA260_CURRENT_LSB)
        return current

    def reset_chip(self):
        self.i2c.write_i2c_block_data(self.dev_address,
                                      self._INA260_CONFIG_ADDR, [0x80, 0x00])

    def _twos_compliment_to_int(self, val: int, length: int) -> int:
        """Convert twos compliment to integer."""
        if (val & (1 << length - 1)):
            val = val - (1 << length)
        return val
