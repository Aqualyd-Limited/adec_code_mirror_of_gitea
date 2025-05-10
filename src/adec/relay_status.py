import lib8relind
import SM16relind
import cfg

def main(args):

    print('Mechanical relays:')
    for i in range(1,9):
        state = lib8relind.get(4, i)
        print(f'  Relay {i} is {state}')

    print('Solid-state relays:')
    relay = SM16relind.SM16relind(0)
    for i in range(1,17):
        state = relay.get(i)
        print(f'  Relay {i} is {state}')



    return 0

if __name__ == '__main__':
    import sys
    sys.exit(main(sys.argv))
