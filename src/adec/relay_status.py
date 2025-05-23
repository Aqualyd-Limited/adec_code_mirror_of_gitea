import lib8relind
import SM16relind
import cfg

# ANSI codes to highlight and unhighlight text
# currently we reverse the background and foreground colours
ON = '\033[7m'  # highlight
OFF = '\033[27m'  # unhighlight

def main(args):

    print(f'Reverse colour means that relay is {ON}on{OFF}')

    print('Mechanical relays:  ', end='')
    for i in range(1, 9):
        if lib8relind.get(4, i):
            print(f'{ON}{i:d}{OFF} ', end='')
        else:
            print(f'{i:d} ', end='')
    print('')

    relay = SM16relind.SM16relind(0)
    print('Solid-state relays: ', end='')
    for i in range(1, 17):
        if relay.get(i):
            print(f'{ON}{i:d}{OFF} ', end='')
        else:
            print(f'{i:d} ', end='')
    print('')

    return 0

if __name__ == '__main__':
    import sys
    sys.exit(main(sys.argv))
