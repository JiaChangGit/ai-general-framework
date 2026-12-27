#!/bin/bash
# Build the module in /src, load it in the virtual machine, run test.sh beside it (as root, there), take it out again, and let the
# kernel's own checks judge. Ends with 0 only when it was built without a warning, test.sh ended with 0 and no check complained.
#   docker build -t agf-kernel-vm THIS_FOLDER
#   docker run --rm --memory 2500m --cpus 2 --device /dev/kvm -v "$PWD":/src:ro agf-kernel-vm
# About 30 seconds. It does not see memory that is never given back: kmemleak was tried on 7.3.6 and did not report 80 lost blocks.
# Without /dev/kvm (hardware acceleration) leave that part out and give it time: -e LIMIT=400.
# Module parameters: -e PARAMS="name=value". Seconds for the whole machine: -e LIMIT=120.
set -u
kernel=$(ls /lib/modules | grep debug | tail -1)
rm -rf /tmp/m; cp -r /src /tmp/m; cd /tmp/m || exit 3
make -C "/lib/modules/$kernel/build" M=/tmp/m clean >/dev/null 2>&1
make -C "/lib/modules/$kernel/build" M=/tmp/m W=1 C=2 modules > /tmp/build.txt 2>&1 || { grep -vE 'pahole|You are using|was built with' /tmp/build.txt | tail -40; echo "RESULT: FAIL (it does not build)"; exit 1; }
warned=$(grep -E '(warning|error):|WARNING: modpost' /tmp/build.txt | grep -v pahole)
modules=$(ls ./*.ko 2>/dev/null); [ -n "$modules" ] || { echo "RESULT: FAIL (no .ko was built; is there a Makefile with obj-m?)"; exit 1; }
cat > /tmp/inside.sh <<'I'
cd /tmp/m; echo 10 > /proc/sys/kernel/hung_task_timeout_secs; dmesg -C
for m in $MODULES; do insmod "$m" $PARAMS || echo "RESULT-insmod $m"; done
if [ -f test.sh ]; then timeout -k 2 "$SECONDS_FOR_TEST" bash test.sh; echo "RESULT-test $?"; fi
for m in $(echo $MODULES | tr ' ' '\n' | tac); do rmmod "$(basename "$m" .ko)" || echo "RESULT-rmmod $m"; done
echo "RESULT-kernel-log"; dmesg; echo "RESULT-end"
I
limit=${LIMIT:-120}  # a test that hangs is stopped early enough for the kernel to say why
{ printf 'MODULES=%q PARAMS=%q SECONDS_FOR_TEST=%q\n' "$(echo $modules)" "${PARAMS:-}" "$((limit * 5 / 10))"; cat /tmp/inside.sh; } > /tmp/run.sh
timeout "$limit" vng -r "/lib/modules/$kernel/vmlinuz" --memory 1G --cpus 2 --user root -- "bash /tmp/run.sh 2>&1" >> /tmp/out.txt 2>&1  # one stream, appended: two of them wrote over each other
ended=$?
[ -z "$warned" ] || { echo "== warnings while building"; echo "$warned"; }
echo "== the machine said (the last 80 lines)"; grep -vE 'loading out-of-tree|module verification failed|RESULT-end' /tmp/out.txt | tail -80
why=""
[ -z "$warned" ] || why="$why; warnings while building"
grep -q 'RESULT-end' /tmp/out.txt || why="$why; the machine stopped or hung before the end (status $ended)"
grep -qE 'RESULT-(insmod|rmmod)' /tmp/out.txt && why="$why; a module did not load or did not come out"
[ ! -f test.sh ] || grep -q 'RESULT-test 0' /tmp/out.txt || why="$why; test.sh failed or did not end"  # only its own success counts
found=$(grep -oE 'BUG: [^:]*(: [a-z-]+)?|WARNING: [^ ]+ [^ ]+.*|INFO: task .* blocked|Oops: .*|Kernel panic.*|possible (circular|recursive) locking|sleeping function called from invalid context|suspicious RCU usage' /tmp/out.txt | sort | uniq -c | head -8)
[ -z "$found" ] || why="$why; the kernel complained: $(echo $found)"
[ -f test.sh ] || echo "NOTE: there is no test.sh, so this only shows that it loads and comes out."
[ -z "$why" ] && { echo "RESULT: PASS"; exit 0; }
echo "RESULT: FAIL${why/;/:}"; exit 1
