#!/bin/bash
# Safety limits for the GPU server. Runs at every boot: stops after 2 hours, or after 15 idle minutes.
cat > /var/lib/cloud/scripts/per-boot/hb-limits.sh <<'X'
#!/bin/bash
shutdown -h +120
nohup bash -c 'n=0; while sleep 60; do
  busy=$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null || echo 0)
  if [ "${busy:-0}" -gt 0 ] || pgrep -f hb_job >/dev/null || ss -Hnt state established "( sport = :22 )" | grep -q .; then n=0; else n=$((n+1)); fi
  [ $n -ge 15 ] && shutdown -h now; done' >/var/log/hb-idle.log 2>&1 &
X
chmod +x /var/lib/cloud/scripts/per-boot/hb-limits.sh
# The per-boot step has already passed on first boot, so start it here once.
/var/lib/cloud/scripts/per-boot/hb-limits.sh
