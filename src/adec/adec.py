#!/home/adec/venvs/adec/bin/python

import subprocess
from argparse import ArgumentParser
import logging
import cfg
import sys
import utils
import platform


def main():
    utils.setupLogging(cfg.logDirectory, 'adec')
    try:
        # Parse the command line arguments
        parser = ArgumentParser(prog='ADEC',
                                description='A program to control the ADEC system')
        group = parser.add_mutually_exclusive_group()
        group.add_argument('-r', '--raise_platform', action='store_true',
                            help='Raise the platform (for deployment')
        group.add_argument('-l', '--lower_platform', action='store_true',
                            help='Lower the platform (for swapping)')
        group.add_argument('-g', '--go', action='store_true',
                            help='Go for deployment (start the controller)')
        group.add_argument('-p', '--stop', action='store_true',
                            help='Stop the deployment controller')
        group.add_argument('-s', '--shutdown', action='store_true',
                            help='Shutdown the entire ADEC system')

        args = parser.parse_args()

        if args.raise_platform:
            logging.info('Moving platform to deployment position')
            p = platform.Platform()
            p.goto_position('retract')
            sys.exit(0)
        if args.lower_platform:
            p = platform.Platform()
            p.goto_position('swap')
            sys.exit(0)
        if args.go:
            subprocess.call(['sudo', 'systemctl', 'restart', 'adec_controller'])
            sys.exit(0)
        if args.stop:
            subprocess.call(['sudo', 'systemctl', 'stop', 'adec_controller'])
            sys.exit(0)
        if args.shutdown:
            subprocess.call(['sudo', 'shutdown', '-h', 'now'])
            sys.exit(0)

        parser.print_help()


    except Exception as e:
        logging.error(e)

    sys.exit(0)


if __name__ == "__main__":
    main()
