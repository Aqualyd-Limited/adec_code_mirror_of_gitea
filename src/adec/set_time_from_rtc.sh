#!/bin/bash
echo "Setting computer time from RTC"
t=$(/home/adec/SequentMicrosystems/16univin-rpi/16univin 2 rtcrd)
sudo date +"%m/%d/%y %H:%M:%S" --set="$t"
echo "Date is now set to " `date`
