#!/bin/sh
# What Skynet-Mac.zip holds. A double click opens it in Terminal, and it runs the same installer as the line in the README.
TEMP=$(mktemp) || exit 1
curl -fsSL -o "$TEMP" https://ramonck.github.io/Skynet/install.sh && sh "$TEMP"
RESULT=$?
rm -f "$TEMP"
[ "$RESULT" = 0 ] || echo "Skynet was not installed. The reason is above."
exit "$RESULT"
