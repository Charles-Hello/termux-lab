"""Run through a real Lab terminal, not a root-assisted impersonated UID."""
import concurrent.futures
import errno
import fcntl
import os
import pty
import select
import signal
import socket
import struct
import subprocess
import termios
import time

LAB = '/data/data/io.github.local.termux/files'
BRIDGE = LAB + '/dev/runner/bin/lab-root-bridge'
assert os.getuid() == 10671
with open('/proc/self/attr/current') as f:
    assert f.read().startswith('u:r:untrusted_app_27:')
subprocess.run([BRIDGE, '--probe'], check=True)
for executable in ['su', '/system/bin/su', os.environ['PREFIX'] + '/bin/su']:
    p = subprocess.run([executable, '-c', 'id'], capture_output=True, text=True, timeout=20)
    assert p.returncode == 0 and p.stdout.startswith('uid=0(root)'), (executable, p)
    print(executable, p.stdout.strip())
p = subprocess.run(['su', '-c', 'cat; printf ROOT_STDERR >&2; exit 7'],
                   input='ROOT_STDIN_OK\n', text=True, capture_output=True, timeout=20)
assert (p.returncode, p.stdout, p.stderr) == (7, 'ROOT_STDIN_OK\n', 'ROOT_STDERR'), p
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    values = list(pool.map(lambda _: subprocess.check_output(['su', '-c', 'id -u'], text=True, timeout=20).strip(), range(4)))
assert values == ['0'] * 4
os.chdir('/data/data/com.termux/files/home/projects')
p = subprocess.run(['su', '-c', 'pwd'], text=True, capture_output=True, timeout=20)
assert p.returncode == 0 and p.stdout.strip() == LAB + '/home/projects', p
print('PASS: real root, stdin/stdout/stderr, exit code, concurrency, physical cwd')
p = subprocess.Popen(['su', '-c', 'sleep 30'], stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
time.sleep(0.5)
p.send_signal(signal.SIGINT)
out, err = p.communicate(timeout=5)
assert p.returncode == 130, (p.returncode, out, err)
print('PASS: interrupting a root command with pipe stdio')

# A malformed local request cannot make the listener execute anything or crash.
s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
s.connect(LAB + '/dev/run/su.sock')
s.send(b'invalid')
assert struct.unpack('i', s.recv(4))[0] == 126
s.close()
subprocess.run([BRIDGE, '--probe'], check=True)
p = subprocess.run([BRIDGE, '--ensure'], capture_output=True, timeout=10)
assert p.returncode == 1 and b'native Lab app shell' in p.stderr
print('PASS: malformed request rejected; traced listener creation rejected')

# Exercise a real interactive terminal, controlling tty, Ctrl-C and resize.
pid, master = pty.fork()
if pid == 0:
    os.execvp('su', ['su'])
received = b''
def until(marker, timeout=12):
    global received
    deadline = time.monotonic() + timeout
    while marker not in received:
        if time.monotonic() >= deadline:
            raise AssertionError(('PTY timeout', marker, received[-2000:]))
        if select.select([master], [], [], 0.2)[0]:
            try:
                b = os.read(master, 4096)
            except OSError as e:
                if e.errno == errno.EIO:
                    raise AssertionError(('PTY closed', received[-2000:])) from e
                raise
            assert b
            received += b
    result, received = received, b''
    return result
try:
    startup = until(b'# ')
    assert b'No controlling tty' not in startup and b'job control' not in startup, startup
    os.write(master, b'id -u\n')
    assert b'\r\n0\r\n' in until(b'# ')
    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 33, 101, 0, 0))
    time.sleep(0.2)
    # SIGWINCH may redraw the shell prompt before the next command is sent.
    while select.select([master], [], [], 0)[0]:
        os.read(master, 4096)
    os.write(master, b'stty size\n')
    size_output = until(b'# ')
    assert b'33 101' in size_output, size_output
    os.write(master, b'sleep 30\n')
    time.sleep(0.3)
    os.write(master, b'\x03')
    until(b'# ', timeout=5)
    os.write(master, b'exit 9\n')
    deadline = time.monotonic() + 5
    while True:
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            assert os.waitstatus_to_exitcode(status) == 9, status
            break
        assert time.monotonic() < deadline, 'interactive su did not exit'
        time.sleep(0.1)
finally:
    os.close(master)
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
print('PASS: interactive root shell, controlling tty, resize, Ctrl-C, exit status')
assert subprocess.check_output(['id', '-u'], text=True).strip() == '10671'
print('LAB_ROOT_BRIDGE_VERIFIED')
