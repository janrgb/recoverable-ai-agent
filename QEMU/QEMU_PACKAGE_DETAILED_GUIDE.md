# QEMU Package Test: Detailed Guide

## What this demonstrates

`qemu_package_test.py` runs from Windows and controls your **already-running Debian VM**. It asks which package to install, creates a recovery point, writes a package-specific file, and installs the package. It either keeps the validated changes or restores the recovery point.

It follows the same general idea as `test2.py`, but uses QEMU instead of Docker. It does not launch, delete, or recreate your VM.

Keep `qemu_snapshot_test.py` in the same folder: the new version imports its SSH/QMP helpers and connection settings. Importing it does not run the original tree demonstration. The original script remains available unchanged.

**Status:** you tested both paths of the original tree example. The user-selected package version has been syntax-checked and its package-name validation checked, but has not yet been reported tested against your VM. Use a test VM and keep a separate backup of anything important.

## Two connections, two jobs

| Connection | Address          | Job                                                               |
| ---------- | ---------------- | ----------------------------------------------------------------- |
| SSH        | `localhost:2222` | Run commands inside Debian as `debian`, using `sudo` when needed. |
| QMP        | `127.0.0.1:4445` | Ask QEMU to create or restore the VM snapshot.                    |

SSH is like typing in Debian's terminal. QMP controls the virtual machine from outside Debian, so recovery does not depend on the guest's SSH server still working.

No root login is used. The script asks for passwords instead of saving them in its source code.

The disk path is not needed in the script: the running QEMU process already has your `.qcow2` disk open. The script does not run `qemu-img` against that open disk.

## Before running

- Start the Debian VM using your existing launcher.
- Enable SSH forwarding on port **2222** and QMP on port **4445**.
- Keep QMP bound to loopback only, not accessible from your network. It provides powerful control without authentication.
- Check that `debian` can use `sudo`.
- Choose a small, noncritical package that is not installed, such as `jq` or `figlet` if absent on your VM. These are examples, not fixed choices.
- The script accepts an absent package or the configuration-only state left after removal. It stops for an installed package or other non-clean package states; it does not try to repair existing package problems.
- Ensure Debian can reach its package repositories and the host has room for snapshots.
- Close other VM work. Rollback discards **all guest changes after the snapshot**, not just this script's changes.
- Avoid OneDrive syncing the active VM disk. A non-synced local directory is preferable.

Your QEMU configuration must support internal VM snapshots. A qcow2 disk alone does not guarantee this: other writable disks or devices can affect compatibility. The script checks snapshot creation before deliberately modifying the demonstration file or installing packages.

### Trust the SSH host key first

From Windows PowerShell, using the same Windows account that will run Python:

```powershell
ssh debian@localhost -p 2222
```

Verify the fingerprint before accepting it, then exit the SSH session. You have already done this, so normally you do not need to repeat it.

The script reads `%USERPROFILE%\.ssh\known_hosts` and refuses unknown or changed host keys. It deliberately uses `localhost` to match your earlier SSH command.

## How to run from Windows

Open PowerShell in Windows Terminal:

```powershell
cd "C:\Users\...\Directory where 'qemu_package_test.py' is located"
py -m pip install paramiko
py .\qemu_package_test.py
```

Install Paramiko once. Run the final command whenever you want to perform the demonstration.

When prompted:

1. Enter one plain Debian package name. Names must contain at least two characters, start with a lowercase letter or digit, and contain only lowercase letters, digits, `+`, `-`, or `.`. Shell commands, multiple packages, version selectors, and architecture suffixes are not accepted.
2. Enter your Debian SSH password. Password characters are hidden.
3. Press Enter at the sudo password prompt to reuse the SSH password, or supply a different sudo password.
4. After the initial checks, choose `y` to simulate failure **after installation**, or `n` to keep a successful installation.

**Try `y` first.** Both choices install the actual selected package. In failure mode, the script then deliberately fails a follow-up command and rolls back. After verified rollback, the package should have its original uninstalled state, allowing another run with `n`.

### Can WSL run it?

Yes, but Windows Python is simpler for this setup. WSL has a separate Python environment and usually a separate SSH known-hosts file. Whether Windows-hosted ports are reachable through `localhost` depends on WSL's networking mode. You may need to adjust addresses and host-key setup. Do not expose QMP publicly just to make it reachable from WSL.

## What happens, step by step

### 1. Choose a package and check the starting state

The package entered in the terminal determines both the installation target and the demonstration filename. The script connects to SSH and QMP, checks sudo access, and confirms the VM is running. It records the exact package status using `dpkg-query` and the initial state of:

```text
/home/debian/<package>-file-test.txt
```

For example, entering `figlet` produces `/home/debian/figlet-file-test.txt`; another package produces its own filename. If the file exists, its contents are represented by a SHA-256 fingerprint. If it does not exist, the baseline is `ABSENT`. A directory or symbolic link at this location is rejected.

### 2. Ask for the test choice and create a snapshot

After accepting `y` or `n`, the script runs `sync` inside Debian to flush pending filesystem writes. It asks QEMU to create a uniquely named internal snapshot, such as:

```text
package_demo_a1b2c3d4e5f6
```

QMP forwards the QEMU monitor command `savevm`. The script checks for reported errors and confirms the name appears in `info snapshots`. It stops before the demonstration changes if this fails.

The snapshot contains supported VM disk state, RAM, and virtual device state. Copy-on-write makes disk snapshots efficient, but saving/restoring RAM and devices still takes time and can pause VM execution.

### 3. Make changes

Both choices write this line into the demonstration file, replacing any previous contents:

```text
Snapshot demo: installed package <package>
```

Both modes run the same installation with sudo (where `<package>` is replaced by the validated, shell-quoted name):

```bash
apt-get update && apt-get install -y -- <package>
```

Changing the file first gives rollback a visible file change to undo. Installation may also add dependencies and update package lists. The failure test no longer uses a nonexistent package: it installs the real selected package before deliberately failing a separate command.

### 4. Validate

Before keeping changes or triggering the deliberate failure, the script requires:

- A zero installation exit code.
- Debian's package database reporting the selected package as `install ok installed`.
- The demonstration file containing the expected package-specific text.

There is no universal version command for arbitrary packages, so the script does not assume `<package> --version` exists. These checks confirm installation state, not functionality or trustworthiness. Package-specific functional tests could be added later.

### 5. Keep changes or roll back

**Success mode (`n`):** after validation, the selected package and modified file remain. The script retains the snapshot.

**Simulated failure mode (`y`):** after successful installation and validation, the script runs `false`. This command intentionally returns a nonzero exit code, triggering rollback. This demonstrates undoing an actual installation, not a partially broken installation.

**On failure:** the script closes the old SSH connection and asks QEMU to restore the snapshot using `loadvm`. It resumes the VM if needed, then opens a fresh SSH connection. Reconnecting matters because the guest's network state has gone back in time, while Windows' network state has not.

The script verifies that:

- The selected package has exactly its original recorded package status (`ABSENT` or `deinstall ok config-files`).
- The demonstration file has its original contents, or is absent if it was originally absent.

Only then does it print that rollback was verified. These are targeted demonstration checks, not proof that every part of the VM was independently verified.

## What remains afterward?

| Item                | Successful install (`n`) | Verified simulated failure (`y`)       |
| ------------------- | ------------------------ | -------------------------------------- |
| VM                  | Left running             | Left running                           |
| Selected package    | Installed                | Original uninstalled package status    |
| Demonstration file  | Modified                 | Original contents or originally absent |
| Snapshot            | Kept                     | Kept                                   |
| SSH/QMP connections | Closed                   | Closed                                 |

A successful install means another run selecting the same package will stop because it is already installed. Choose a different uninstalled package, restore a suitable snapshot, or deliberately prepare the test VM again. Simply removing a package is not equivalent to restoring the entire VM. A verified failure-mode rollback lets you retry the same package from its original state.

To inspect a test manually inside Debian, substitute your actual package name:

```bash
dpkg-query -W -f='${Status}\n' -- <package>
cat /home/debian/<package>-file-test.txt
```

After success, expect `install ok installed` and the package-specific text. After rollback, expect the original status and file state; an originally absent package/file can produce a not-found error. Replace the placeholders before running these commands.

Snapshots are stored by QEMU, normally within the qcow2 storage for this setup, not as a new Python-created backup file. They consume disk space. The script prints the snapshot name but does not automatically delete snapshots or provide an interactive manual-restore menu. Manage retained snapshots through QEMU when you no longer need them; do not use offline disk-editing tools against a running VM's disk.

## Understanding errors

| Message or symptom                        | Meaning / next step                                                                                                                                                                                   |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cannot connect to SSH or QMP              | Check that the VM is running and the configured ports match the launcher. A port test alone does not verify the protocol.                                                                             |
| Unknown or mismatched SSH host key        | Verify the VM identity using Windows SSH. Do not blindly remove or bypass a key warning.                                                                                                              |
| Sudo check fails                          | Check the user's permissions and sudo password.                                                                                                                                                       |
| Snapshot creation fails                   | Inspect the QEMU diagnostic, device/disk compatibility, and available host storage. The demonstration operation has not started.                                                                      |
| Package installation fails in either mode | A nonexistent package, repository/network problems, or package-manager errors cause real failure; the script attempts rollback. This is not counted as a successful deliberate-failure demonstration. |
| SSH does not reconnect after rollback     | Inspect the VM console and networking. Do not assume recovery was verified.                                                                                                                           |
| `Recovery could not be confirmed`         | Stop further operations and inspect QEMU/VM state. Use the printed snapshot name as a recovery reference if it was created.                                                                           |

Guest commands have a 600-second limit, QMP socket operations have a 300-second timeout, and SSH reconnection is retried for approximately 120 seconds. Connection attempts can make that last interval somewhat longer. A timeout does not prove that a QEMU operation stopped or never completed.

Errors or Ctrl+C during the modification/validation phase trigger a rollback attempt. Recovery is **not guaranteed** if QEMU or Python crashes, the host loses power, the management connection fails, or the script is interrupted again during recovery.

The process returns exit code `0` for a successful installation in `n` mode, or for reaching the deliberate follow-up failure in `y` mode and verifying rollback. An earlier installation/validation failure returns `1`, even if rollback succeeds and `y` was selected. In PowerShell, inspect it with:

```powershell
$LASTEXITCODE
```

## Code map

| Code section                                  | Purpose                                                                                    |
| --------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Imported helpers from `qemu_snapshot_test.py` | Reuse connection settings and timeouts; importing does not run the original demonstration. |
| Imported `QMP`                                | Management connection, JSON handshake, commands, and snapshot requests.                    |
| Imported `connect_ssh()`                      | Password-based SSH with host-key verification.                                             |
| Imported `run()`                              | Execute a guest command, optionally with sudo, collect output and exit code.               |
| Imported `require()`                          | Turn a failed guest check into an exception.                                               |
| `ask_package()`                               | Prompt for and validate one plain Debian package name.                                     |
| `file_state()`                                | Record whether the demonstration file is absent or fingerprint its contents.               |
| `package_state()`                             | Read the exact status of the selected package from Debian's package database.              |
| Imported `reconnect()`                        | Retry SSH after restoring the snapshot.                                                    |
| `main()`                                      | Coordinate pre-checks, snapshot, operation, validation, and recovery.                      |

## Safety limits

This is a learning demonstration, not a complete security sandbox. Snapshots cannot undo network requests, remote service changes, or writes to Windows shared folders. They are not independent backups and cannot protect against losing or corrupting the underlying disk file. Keep a separate backup and do not run untrusted agent commands solely on the assumption that rollback will always work.
