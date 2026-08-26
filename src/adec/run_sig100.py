"""Control a Nortek Signature100 for echosounder calibration."""

import logging
import signal
import sys
from argparse import ArgumentParser
from functools import partial

import cfg
import nortek
import utils


def signal_handler(nor_control, sig, frame):
    """Catch signals."""
    logging.info('Caught signal to shutdown Nortek Signature100')
    nor_control.finish()
    sys.exit(0)


def main():

    try:
        # Parse the command line arguments
        parser = ArgumentParser()
        parser.add_argument('ipaddr', help='The IP address of the Nortek Signature100 to operate')
        args = parser.parse_args()

        utils.setupLogging(cfg.logDirectory, 'nortek')

        # Create the Signature100 controller and get the device pinging
        nor_control = nortek.nortekControl(args.ipaddr)
        signal.signal(signal.SIGINT, partial(signal_handler, nor_control))
        nor_control.run()
    except Exception as e:
        logging.error(e)

    nor_control.finish()
    sys.exit(0)


if __name__ == "__main__":
    main()
