#!/bin/sh
# Set up Everyword on this laptop. Safe to run again.
exec /usr/bin/python3 "$(dirname "$(readlink -f "$0")")/everyword.py" install
