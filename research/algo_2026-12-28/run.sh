ST=$(grep -o 'ST="[^"]*' dl.py | cut -c5-); set -- $ST
(python3 bt.py sim ix NIFTY BANKNIFTY FINNIFTY MIDCPNIFTY SENSEX > /tmp/s0 2>&1; python3 bt.py sim st ${@:1:11} > /tmp/s1 2>&1) & python3 bt.py sim st ${@:12} > /tmp/s2 2>&1; wait; cat /tmp/s0 /tmp/s1 /tmp/s2 | grep -v "^[A-Z&]* [0-9]*$"
