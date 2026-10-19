"""Snapshot demonstration for a user-selected Debian package.

Run from Windows: py qemu_package_test.py
Keep qemu_snapshot_test.py in this folder: its SSH/QMP helpers are reused,
but its tree demonstration is not run and the original file is not modified.
Requires Paramiko: py -m pip install paramiko
"""

import getpass
import re
import shlex
import uuid

# Reuse the tested connection code and its localhost/port/timeout settings.
# Importing the original module does not execute its main() function.
from qemu_snapshot_test import QMP, connect_ssh, reconnect, require, run


def ask_package():
    """Accept one plain Debian package name, not shell commands or APT options."""
    while True:
        package = input("Package to install (for example, jq or figlet): ").strip()
        # Debian names use lowercase letters, digits, +, -, and periods, and
        # begin with a letter or digit. Deliberately exclude version selectors,
        # architecture suffixes, wildcards, paths, and multiple package names.
        if re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", package):
            return package
        print("Enter one plain package name using lowercase letters, digits, +, -, or .")


def package_state(ssh, package):
    """Read the exact dpkg status, including partially installed/config-only states."""
    code, output = run(
        ssh, "LC_ALL=C dpkg-query -W -f='${Status}' -- " + shlex.quote(package)
    )
    if code == 0:
        return output.strip()
    if code == 1 and "no packages found matching" in output.lower():
        return "ABSENT"
    raise RuntimeError(f"Cannot determine package state: {output.strip()}")


def file_state(ssh, path):
    """Record file contents by fingerprint, or record that the file is absent."""
    quoted = shlex.quote(path)
    # Reject links and directories instead of accidentally modifying their targets.
    return require(ssh, (
        f"if [ -L {quoted} ]; then exit 1; "
        f"elif [ -f {quoted} ]; then sha256sum -- {quoted}; "
        f"elif [ -e {quoted} ]; then exit 1; else echo ABSENT; fi"
    ))


def main():
    ssh = None
    qmp = None
    snapshot_ready = False
    changes_started = False
    snapshot_name = "package_demo_" + uuid.uuid4().hex[:12]

    print("Use a test VM. Do not make other guest changes during this test.")
    print("Rollback discards ALL guest changes made after the snapshot.")
    print("Choose a small, noncritical package; avoid system/boot/security packages.")
    package = ask_package()
    # Every package gets a recognizable file; the name is never hardcoded to jq.
    test_file = f"/home/debian/{package}-file-test.txt"
    print(f"Demonstration file: {test_file}")

    password = getpass.getpass("Debian SSH password: ")
    sudo_password = getpass.getpass("Sudo password (Enter to reuse SSH password): ") or password

    try:
        print("\n1. Connecting and recording the starting state...")
        ssh = connect_ssh(password)
        require(ssh, "true", sudo_password)
        qmp = QMP()
        if qmp.execute("query-status").get("status") != "running":
            raise RuntimeError("The VM must be running before starting the test.")

        initial_package = package_state(ssh, package)
        if initial_package == "install ok installed":
            raise RuntimeError(f"{package} is already installed. Choose another package.")
        # Permit a clean absent state or leftover configuration from removal,
        # but do not try to repair an already broken/partial package installation.
        if initial_package not in ("ABSENT", "deinstall ok config-files"):
            raise RuntimeError(f"Package has a non-clean initial state: {initial_package}")
        initial_file = file_state(ssh, test_file)
        print(f"Package baseline: {initial_package}; file baseline: {initial_file}")

        while True:
            choice = input("Simulate failure AFTER installing the package? (y/n): ").strip().lower()
            if choice in ("y", "n"):
                break
        simulate_failure = choice == "y"

        print("\n2. Creating the pre-execution snapshot...")
        require(ssh, "sync")
        qmp.snapshot("savevm", snapshot_name)
        if snapshot_name not in qmp.monitor("info snapshots"):
            raise RuntimeError("QEMU did not list the new snapshot.")
        snapshot_ready = True
        print(f"Snapshot: {snapshot_name}")

        expected_failure_reached = False
        try:
            print("\n3. Writing the package-specific demonstration file...")
            changes_started = True  # Set before any operation that could partly fail.
            contents = f"Snapshot demo: installed package {package}"
            require(ssh, "printf '%s\\n' " + shlex.quote(contents)
                    + " > " + shlex.quote(test_file))

            print(f"\n4. Installing {package}...")
            code, _ = run(
                ssh,
                "export DEBIAN_FRONTEND=noninteractive; "
                "apt-get update && apt-get install -y -- " + shlex.quote(package),
                sudo_password,
                display=True,
            )
            print(f"\nInstallation exit code: {code}")

            print("\n5. Validating the installation and file contents...")
            if code != 0:
                raise RuntimeError("APT reported installation failure.")
            installed_state = package_state(ssh, package)
            if installed_state != "install ok installed":
                raise RuntimeError(f"Package is not fully installed: {installed_state}")
            # Packages do not all provide an executable or a --version option.
            # Verify dpkg status instead, and check the file's expected text.
            require(ssh, "test \"$(cat -- " + shlex.quote(test_file)
                    + ")\" = " + shlex.quote(contents))
            print(f"Confirmed: {package} is fully installed; file contains the expected text.")

            if simulate_failure:
                # Install the REAL selected package first, then deliberately fail.
                # This shows rollback undoing an actual package installation.
                print("Simulating a failed follow-up command: false")
                failure_code, _ = run(ssh, "false")
                expected_failure_reached = failure_code != 0
                raise RuntimeError(f"Deliberate follow-up failure (exit code {failure_code}).")
        except (Exception, KeyboardInterrupt) as error:
            print(f"\nOperation failed/interrupted: {error}")
            print("\n6. Restoring the pre-execution snapshot...")
            ssh.close()
            ssh = None
            qmp.snapshot("loadvm", snapshot_name)
            if qmp.execute("query-status").get("status") != "running":
                qmp.execute("cont")
            # Restoring guest RAM/network state invalidates the old SSH session.
            ssh = reconnect(password)
            restored_package = package_state(ssh, package)
            restored_file = file_state(ssh, test_file)
            if restored_package != initial_package or restored_file != initial_file:
                raise RuntimeError("Post-rollback checks do not match the starting state.")
            changes_started = False
            print(f"Rollback verified: {package} returned to {restored_package}.")
            print(f"File restored: {test_file} ({restored_file})")
            # An unexpected install failure still returns an error, even if the
            # user selected simulation: only reaching the deliberate failure is
            # counted as a successful failure demonstration.
            return 0 if expected_failure_reached else 1

        changes_started = False
        print(f"\nSuccess! Keeping {package} installed and the file: {test_file}")
        print("Validation checks installation state, not package-specific functionality.")
        return 0
    except (Exception, KeyboardInterrupt) as error:
        print(f"\nERROR: {error}")
        if changes_started:
            print("Recovery could not be confirmed. Inspect the VM before continuing.")
        return 1
    finally:
        if snapshot_ready:
            print(f"Snapshot kept for manual recovery: {snapshot_name}")
            print("Snapshots use disk space; manage them through QEMU when no longer needed.")
        if ssh is not None:
            ssh.close()
        if qmp is not None:
            qmp.close()
        print("Connections closed. The VM has not been deleted or shut down.")


if __name__ == "__main__":
    raise SystemExit(main())
