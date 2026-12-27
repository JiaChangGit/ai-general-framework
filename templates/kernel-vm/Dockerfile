# A throw-away virtual machine for trying Linux kernel modules: Fedora's debug kernel (KASAN, lockdep, sleep-in-atomic and
# hung-task checks), started by virtme-ng inside a container. Nothing is loaded into the computer's own kernel, and no root is needed.
FROM fedora:43
RUN dnf install -y -q --setopt=install_weak_deps=False virtme-ng qemu-system-x86-core kernel-debug-core kernel-debug-devel \
      kernel-debug-modules-core make gcc busybox file elfutils-libelf-devel sparse diffutils && dnf clean all
# At the start udev looks at every device, which takes half the time with all these checks on (23 of 50 seconds, measured on
# 2026-12-27). virtme-ng needs it only for the ports that carry input and output; the kernel makes the other files in /dev itself.
RUN mv /usr/bin/udevadm /usr/bin/udevadm.all && ln -sf /usr/bin/udevadm.all /usr/lib/systemd/systemd-udevd && printf '%s\n' '#!/bin/sh' \
      'if [ "$1" = trigger ]; then exec udevadm.all trigger --action=add --subsystem-match=virtio-ports; fi' 'exec udevadm.all "$@"' > /usr/bin/udevadm && chmod 755 /usr/bin/udevadm
COPY try.sh /try.sh
ENTRYPOINT ["bash", "/try.sh"]
