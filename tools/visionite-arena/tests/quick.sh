#!/bin/sh
# Snabb mätrunda: glidvinklar, hopp i posen och dynamik. Kör från valfri mapp: tests/quick.sh
cd "$(dirname "$0")"
node --import ./register.mjs r2-measure.mjs > /tmp/va-measure.txt 2>&1 &
node --import ./register.mjs r2-dyn.mjs > /tmp/va-dyn.txt 2>&1 &
node --import ./register.mjs check.mjs 240 9999 0 0 > /tmp/va-check.txt 2>&1
grep '^{"bone"' /tmp/va-check.txt > /tmp/va-pops.txt
wait
grep -E "slip (fwd|backward|slow)|trunk lean rate|>150|pelvis height rate|drops with|hands toggles|still/glide|start cadence" /tmp/va-measure.txt | cut -c1-175
grep -E "accel \|a\||share >5|on-ice frames|hard stops|one-hand|pivot / back" /tmp/va-dyn.txt | cut -c1-150
grep -E "^5 slip|cadence" /tmp/va-check.txt | cut -c1-150
node popsum.js /tmp/va-pops.txt 0 | head -24
