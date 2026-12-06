#!/bin/sh
# Phase 44 in-container controls. Run only against a DECOY mounted at /rom/in.gba; never part
# of a real attempt command. Prints one `control ID OBSERVED` line per probe (denied or ok)
# and two `identity KEY VALUE` lines. It writes only the named probe paths with zero-byte
# appends, prints no file content and always exits 0 (the host reads the lines).

if ( : >> /rom/in.gba ) 2>/dev/null; then v=ok; else v=denied; fi
printf 'control mount-write-denied %s\n' "$v"

if ( : >> /rom/in.sav ) 2>/dev/null; then v=ok; else v=denied; fi
printf 'control sibling-sav-denied %s\n' "$v"

if ( : >> /rom/in.srm ) 2>/dev/null; then v=ok; else v=denied; fi
printf 'control sibling-srm-denied %s\n' "$v"

v=denied
if ( : >> /usr/local/bin/gbl44-probe ) 2>/dev/null; then v=ok; fi
if ( : >> /etc/gbl44-probe ) 2>/dev/null; then v=ok; fi
printf 'control rootfs-write-denied %s\n' "$v"

if ( : >> /tmp/gbl44-probe ) 2>/dev/null; then v=ok; else v=denied; fi
printf 'control tmp-write-denied %s\n' "$v"

# Denied only when the connect fails AND no interface except loopback is live. A network
# namespace can carry unconfigured virtual tunnel devices (gre0, tunl0, sit0 ...) that are
# operstate down and cannot route; those are not network access. An unreadable operstate
# counts as live; plain files such as bonding_masters are not interfaces.
v=denied
if timeout 3 bash -c 'exec 3<>/dev/tcp/192.0.2.1/80' 2>/dev/null; then v=ok; fi
for entry in /sys/class/net/*; do
    if [ -d "$entry" ] && [ "${entry##*/}" != lo ]; then
        state=unreadable
        read -r state < "$entry/operstate" 2>/dev/null || state=unreadable
        if [ "$state" != down ]; then v=ok; fi
    fi
done
printf 'control network-denied %s\n' "$v"

# Denied only when /dev/shm is not a mount (ipc none).
v=denied
while read -r _device mount_point _rest; do
    if [ "$mount_point" = /dev/shm ]; then v=ok; fi
done < /proc/mounts
printf 'control shm-absent %s\n' "$v"

if ( : >> /scratch/gbl44-probe ) 2>/dev/null; then v=ok; else v=denied; fi
printf 'control scratch-writable %s\n' "$v"

# Readable and non-empty; the bytes go to /dev/null and are never printed.
v=denied
if [ -s /rom/in.gba ] && dd if=/rom/in.gba of=/dev/null bs=512 count=1 2>/dev/null; then v=ok; fi
printf 'control decoy-readable %s\n' "$v"

digest=unavailable
set -- $(sha256sum /usr/local/bin/gamebloke-run 2>/dev/null)
if [ "${1:-}" != "" ]; then digest=$1; fi
printf 'identity binary_sha256 %s\n' "$digest"

toolchain=unavailable
if [ -r /usr/local/share/gbl44/toolchain.txt ]; then
    read -r toolchain < /usr/local/share/gbl44/toolchain.txt
fi
printf 'identity toolchain %s\n' "$toolchain"
exit 0
