"""Verify runtime isolation using kernel file access, not permission bits."""
import errno
import os


if os.getuid() == 0:
    raise RuntimeError('Application container is running as root')
print('PASS: application runs as a non-root user', flush=True)

# Opening an existing file read/write does not alter it. BusyBox test -w
# checks permission bits and can report writable on a read-only mount.
try:
    descriptor = os.open('/app/config.yaml', os.O_RDWR)
except OSError as error:
    if error.errno != errno.EROFS:
        raise RuntimeError('Expected config.yaml on a read-only filesystem') from error
else:
    os.close(descriptor)
    raise RuntimeError('config.yaml is writable; read-only isolation is missing')
print('PASS: kernel rejects writes to config.yaml on the read-only filesystem')
