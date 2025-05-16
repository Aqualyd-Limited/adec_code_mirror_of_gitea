#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <termios.h>
#include <string.h>

#define SERIAL_PORT "/dev/ttySC2" // Change this to your serial port device

// Function to configure the serial port
int configure_serial_port(int fd) {
    struct termios options;

    // Get the current configuration of the serial port
    if (tcgetattr(fd, &options) < 0) {
        perror("tcgetattr");
        return -1;
    }

    // Set baud rate
    cfsetispeed(&options, B9600);  // Input baud rate
    cfsetospeed(&options, B9600);  // Output baud rate

    // Set 8N1 mode (8 data bits, no parity, 1 stop bit)
    options.c_cflag &= ~PARENB;    // No parity
    options.c_cflag &= ~CSTOPB;    // 1 stop bit
    options.c_cflag &= ~CSIZE;     // Mask data bits
    options.c_cflag |= CS8;        // 8 data bits
    options.c_cflag |= CLOCAL;     // Local connection, no modem control
    options.c_cflag |= CREAD;      // Enable receiver

    // Set raw input mode (no processing of input data)
    options.c_lflag &= ~(ICANON | ECHO | ECHOE | ISIG);

    // Set raw output mode (no processing of output data)
    options.c_oflag &= ~OPOST;

    // Set the new options for the serial port
    if (tcsetattr(fd, TCSANOW, &options) < 0) {
        perror("tcsetattr");
        return -1;
    }

    // Flush the serial port buffers
    tcflush(fd, TCIFLUSH);

    return 0;
}

int main() {
    int fd; // File descriptor for the serial port
    unsigned char byte;

    // Open the serial port for reading and writing
    fd = open(SERIAL_PORT, O_RDWR | O_NOCTTY | O_SYNC);
    if (fd < 0) {
        perror("open");
        return -1;
    }

    // Configure the serial port
    if (configure_serial_port(fd) < 0) {
        close(fd);
        return -1;
    }

    printf("Listening for data on %s...\n", SERIAL_PORT);

    // Listen for incoming bytes
    while (1) {
        int n = read(fd, &byte, 1); // Read one byte
        if (n > 0) {
            printf("Received byte: 0x%02X\n", byte);
        } else if (n < 0) {
            perror("read");
            break;
        }
    }

    close(fd);
    return 0;
}
