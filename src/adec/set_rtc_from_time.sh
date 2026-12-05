#!/bin/bash
echo "Setting RTC time from computer time"
t=$(date +"%m %d %Y %H %M %S")
/home/adec/SequentMicrosystems/16univin-rpi/16univin 2 rtcwr $t
tt=$(/home/adec/SequentMicrosystems/16univin-rpi/16univin 2 rtcrd)
echo RTC set to "$tt"
