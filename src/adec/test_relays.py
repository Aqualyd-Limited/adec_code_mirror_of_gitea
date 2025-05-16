
########################################################################
## Mechanical relays
import lib8relind
# is on stack level 4

# Norteks are relays 1, 2, 3, and 4
lib8relind.set(4, 1, 1)

# Rotary actuators are relays 8 (rot 1) and 7 (rot 2)
lib8relind.set(4, 8, 1)

# Modem power is relay 6
lib8relind.set(4, 6, 1)

########################################################################
## Solid state relays
import SM16relind
# is on stack level 0
rel = SM16relind.SM16relind(0)

# Linear actuators are on relays 1, 2, and 3
rel.set(1, 1)

# CT sensor is on relay 5
rel.set(5, 1)

# 48V power supply enable is on relay 16
rel.set(16,1)
# 
