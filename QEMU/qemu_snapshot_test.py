"""Run on Windows: py -m pip install paramiko; py qemu_snapshot_test.py.

Requires an already-running Debian VM, SSH forwarding, and a loopback QMP
listener. Snapshots cover supported VM disks/RAM, not external side effects
or Windows shared folders. Do not run other VM operations during this test.
"""

import getpass  # Read passwords without displaying them in the terminal.
import json  # QMP sends commands and replies as JSON messages.
from pathlib import Path
import shlex  # Safely quote values placed inside Debian shell commands.
import socket  # Connect to QEMU's management port over TCP.
import time  # Measure timeouts and pause between connection attempts.
import uuid  # Give each snapshot a unique name.

import paramiko  # Third-party library for SSH connections to Debian.


# Match the hostname used when accepting the key with Windows OpenSSH.
SSH_HOST = "localhost"
SSH_PORT = 2222
SSH_USER = "debian"
# QMP controls QEMU itself; SSH above controls commands inside Debian.
QMP_HOST = "127.0.0.1"
QMP_PORT = 4445
# Only this demonstration file is deliberately edited by the script.
TEST_FILE = "/home/debian/snapshot-demo.txt"
# Timeout values are in seconds. Package installation can take several minutes.
COMMAND_TIMEOUT = 600
SNAPSHOT_TIMEOUT = 300
RECONNECT_TIMEOUT = 120


class QMP:
    """Minimal, synchronous QEMU management connection."""

    def __init__(self):
        # QEMU must already be running with its QMP listener enabled.
        self.socket = socket.create_connection((QMP_HOST, QMP_PORT), timeout=10)
        self.socket.settimeout(SNAPSHOT_TIMEOUT)
        # Treat the connection like a file so each JSON line can be read/written.
        self.stream = self.socket.makefile("rwb")
        try:
            greeting = self._read()
            if "QMP" not in greeting:
                raise RuntimeError("Port did not return a QMP greeting.")
            self.execute("qmp_capabilities")  # Required QMP handshake step.
        except Exception:
            self.close()
            raise

    def _read(self):
        # An empty read means the connection ended, not a successful reply.
        line = self.stream.readline()
        if not line:
            raise ConnectionError("QEMU closed the QMP connection.")
        return json.loads(line)

    def execute(self, command, arguments=None):
        # Tag the request so unrelated notifications are not treated as replies.
        request_id = uuid.uuid4().hex
        request = {"execute": command, "id": request_id}
        if arguments is not None:
            request["arguments"] = arguments
        self.stream.write((json.dumps(request) + "\n").encode())
        self.stream.flush()  # Send buffered bytes immediately.
        while True:
            response = self._read()
            if response.get("id") != request_id:
                continue  # Ignore asynchronous QEMU events.
            if "error" in response:
                raise RuntimeError(f"QMP error: {response['error']}")
            return response["return"]

    def monitor(self, command):
        # QMP can forward traditional QEMU monitor commands such as savevm.
        return self.execute("human-monitor-command", {"command-line": command})

    def snapshot(self, action, name):
        # Successful savevm/loadvm commands normally return no text. Treat any
        # diagnostic as a failure rather than mistaking an HMP error for success.
        diagnostic = self.monitor(f"{action} {name}")
        if diagnostic.strip():
            raise RuntimeError(f"QEMU {action}: {diagnostic.strip()}")

    def close(self):
        self.stream.close()
        self.socket.close()


def connect_ssh(password):
    """Connect using a previously trusted host key and the supplied password."""
    client = paramiko.SSHClient()
    client.load_system_host_keys()
    known_hosts = Path.home() / ".ssh" / "known_hosts"
    if known_hosts.exists():
        client.load_host_keys(str(known_hosts))
    # Reuse the key accepted by Windows ssh. Do not silently trust unknown keys.
    client.set_missing_host_key_policy(paramiko.RejectPolicy())
    try:
        # Use password authentication explicitly, not an SSH agent or private key.
        client.connect(
            SSH_HOST, port=SSH_PORT, username=SSH_USER, password=password,
            look_for_keys=False, allow_agent=False, timeout=10,
            auth_timeout=10, banner_timeout=10,
        )
    except Exception:
        client.close()
        raise
    return client


def run(ssh, command, password=None, display=False):
    """Return (exit code, combined output), draining output to avoid deadlock."""
    if password is not None:
        # -S reads sudo's password from standard input; -p '' hides its prompt.
        # sh -c runs the entire command (including &&) with elevated privileges.
        command = "sudo -S -p '' -- sh -c " + shlex.quote(command)
    stdin, stdout, stderr = ssh.exec_command(command, timeout=COMMAND_TIMEOUT)
    channel = stdout.channel
    if password is not None:
        # Send the password over encrypted SSH, not as a command-line argument.
        stdin.write(password + "\n")
        stdin.flush()
    channel.shutdown_write()  # No more input will be sent to the guest command.
    chunks = []
    deadline = time.monotonic() + COMMAND_TIMEOUT
    try:
        while True:
            # Read both normal output and errors while the command is running.
            # Waiting for completion before reading can fill SSH's output buffer
            # and leave a verbose command such as apt-get stuck indefinitely.
            for ready, receive in (
                (channel.recv_ready, channel.recv),
                (channel.recv_stderr_ready, channel.recv_stderr),
            ):
                if ready():
                    data = receive(32768)
                    chunks.append(data)
                    if display:
                        print(data.decode("utf-8", errors="replace"), end="", flush=True)
            # Exit code 0 means success. Read remaining output before returning.
            if (channel.exit_status_ready() and not channel.recv_ready()
                    and not channel.recv_stderr_ready()):
                return channel.recv_exit_status(), b"".join(chunks).decode(
                    "utf-8", errors="replace"
                )
            if time.monotonic() > deadline:
                raise TimeoutError(f"Guest command exceeded {COMMAND_TIMEOUT} seconds.")
            time.sleep(0.05)
    finally:
        stdin.close()
        stdout.close()
        stderr.close()
        channel.close()


def require(ssh, command, password=None):
    """Run a check that must succeed; raise an exception for a nonzero exit code."""
    code, output = run(ssh, command, password)
    if code != 0:
        raise RuntimeError(f"Guest check failed ({code}): {output.strip()}")
    return output.strip()


def file_state(ssh):
    """Return ABSENT or a SHA-256 fingerprint of the file's contents."""
    path = shlex.quote(TEST_FILE)
    # Refuse symlinks/directories: this demo should only touch an ordinary file.
    return require(ssh, (
        f"if [ -L {path} ]; then exit 1; "
        f"elif [ -f {path} ]; then sha256sum -- {path}; "
        f"elif [ -e {path} ]; then exit 1; else echo ABSENT; fi"
    ))


def tree_state(ssh):
    """Ask Debian's package database whether tree is fully installed."""
    # A command merely existing on PATH is not enough to prove package status.
    return require(ssh, (
        "if dpkg-query -W -f='${Status}' tree 2>/dev/null "
        "| grep -qx 'install ok installed'; then echo INSTALLED; "
        "else echo NOT_INSTALLED; fi"
    ))


def reconnect(password):
    """Wait for a fresh SSH connection after restoring guest network state."""
    deadline = time.monotonic() + RECONNECT_TIMEOUT
    last_error = None
    while time.monotonic() < deadline:
        try:
            return connect_ssh(password)
        except (OSError, paramiko.SSHException) as error:
            last_error = error
            time.sleep(2)
    raise RuntimeError(f"SSH did not reconnect after rollback: {last_error}")


def main():
    # Track which resources exist and whether guest changes need recovery.
    ssh = None
    qmp = None
    snapshot_ready = False
    changes_started = False
    snapshot_name = "agent_demo_" + uuid.uuid4().hex[:12]

    print("Use a disposable/test VM. Do not make concurrent guest changes.")
    print("Rollback also discards other guest changes made after the snapshot.")
    # Credentials are kept in memory for this run, not saved in the script.
    password = getpass.getpass("Debian SSH password: ")
    sudo_password = getpass.getpass("Sudo password (Enter to reuse SSH password): ") or password

    try:
        print("\n1. Connecting and checking the initial state...")
        ssh = connect_ssh(password)
        require(ssh, "true", sudo_password)  # Check sudo before attempting changes.
        qmp = QMP()
        if qmp.execute("query-status").get("status") != "running":
            raise RuntimeError("The VM must be running before starting this demo.")
        # Save the baseline for comparison after rollback. Refuse a pre-existing
        # tree installation so this demonstration has an unambiguous result.
        initial_tree = tree_state(ssh)
        if initial_tree != "NOT_INSTALLED":
            raise RuntimeError("tree is already installed; stopping without changes.")
        if run(ssh, "command -v tree")[0] == 0:
            raise RuntimeError("A tree executable already exists; stopping without changes.")
        initial_file = file_state(ssh)
        print(f"tree: {initial_tree}; demonstration file: {initial_file}")

        # Ask before snapshotting so the user's thinking time is not part of the
        # snapshot-to-rollback interval. Only y or n is accepted.
        while True:
            choice = input("\nSimulate a failed IT operation? (y/n): ").strip().lower()
            if choice in ("y", "n"):
                break
        simulate_failure = choice == "y"

        print("\n2. Creating the pre-operation VM snapshot...")
        # Flush guest filesystem writes before the full disk/RAM snapshot.
        require(ssh, "sync")
        # QEMU snapshots its supported disks plus RAM/device state, rather than
        # copying the open qcow2 file or using qemu-img against a running VM.
        qmp.snapshot("savevm", snapshot_name)
        if snapshot_name not in qmp.monitor("info snapshots"):
            raise RuntimeError("Snapshot was not found in QEMU's snapshot list.")
        snapshot_ready = True
        print(f"Snapshot retained as: {snapshot_name}")

        try:
            print("\n3. Modifying the demonstration file and installing a package...")
            # Set this BEFORE the first edit, so a partial failure is not missed.
            changes_started = True
            require(ssh, "printf '%s\\n' 'Snapshot demo: modified' > " + shlex.quote(TEST_FILE))
            expected_file = file_state(ssh)  # Check later that this edit persists.
            # The failure path still changes a real file, making rollback visible
            # even though installing a nonexistent package usually changes little.
            package = "non-existent-package-xyz-agent-demo" if simulate_failure else "tree"
            code, _ = run(
                ssh,
                # && prevents installation if updating the package lists fails.
                "export DEBIAN_FRONTEND=noninteractive; "
                f"apt-get update && apt-get install -y {package}",
                sudo_password,
                display=True,
            )
            print(f"\nInstallation exit code: {code}")

            print("\n4. Validating the operation...")
            verify_code, version = run(ssh, "tree --version")
            # Require all checks to pass; a zero installer exit code alone is
            # insufficient. Deliberate failure always selects the rollback path.
            success = (
                not simulate_failure and code == 0 and verify_code == 0
                and tree_state(ssh) == "INSTALLED"
                and file_state(ssh) == expected_file
            )
            if not success:
                raise RuntimeError("Operation failed or failure was deliberately simulated.")
        except (Exception, KeyboardInterrupt) as error:
            # Unexpected errors and Ctrl+C during the operation also attempt
            # rollback. A second interruption can still prevent recovery.
            print(f"\nOperation interrupted/failed: {error}")
            print("\n5. Restoring the pre-operation snapshot...")
            # Guest RAM/network state goes back in time. The old SSH connection
            # cannot be assumed usable, so close it and establish a fresh one.
            ssh.close()
            ssh = None
            qmp.snapshot("loadvm", snapshot_name)
            # Resume the VM if QEMU left it paused after loading the snapshot.
            if qmp.execute("query-status").get("status") != "running":
                qmp.execute("cont")
            ssh = reconnect(password)
            # Only report verified recovery after checking both baseline states.
            if (tree_state(ssh) != initial_tree or file_state(ssh) != initial_file
                    or run(ssh, "command -v tree")[0] == 0):
                raise RuntimeError("Post-rollback checks did not match the original state.")
            changes_started = False
            print("Rollback verified: tree is absent and the original file state is restored.")
            # An expected failure followed by verified rollback is a passing demo.
            return 0 if simulate_failure else 1

        print(f"Success! Keeping the changes. {version.splitlines()[0]}")
        print(f"Demonstration file: {TEST_FILE}")
        changes_started = False
        return 0
    except (Exception, KeyboardInterrupt) as error:
        print(f"\nERROR: {error}")
        if changes_started:
            print("Recovery could not be confirmed. Inspect the VM before continuing.")
        return 1
    finally:
        # Unlike the Docker example, cleanup does NOT remove the VM or its disk.
        # Keep the snapshot available for inspection or manual recovery.
        if snapshot_ready:
            print(f"Snapshot kept for manual recovery: {snapshot_name}")
            print("Snapshots consume disk space; remove it through QEMU when no longer needed.")
        if ssh is not None:
            ssh.close()
        if qmp is not None:
            qmp.close()
        print("Connections closed. The VM has not been deleted or shut down.")


if __name__ == "__main__":
    # Let PowerShell see 0 for success or 1 for an error via $LASTEXITCODE.
    raise SystemExit(main())
