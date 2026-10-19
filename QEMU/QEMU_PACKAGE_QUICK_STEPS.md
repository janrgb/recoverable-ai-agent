# QEMU Package Test: Quick Steps

## Which script should I use?

- **`qemu_package_test.py`:** asks which Debian package to install, rather than using a fixed package. Choose an available, uninstalled, noncritical package. Its simulated failure happens after installation.
- **`qemu_snapshot_test.py`:** uses only `tree` as its successful installation test. Its simulated failure attempts to install a nonexistent package instead.

**Keep both Python files in the same directory.** `qemu_package_test.py` imports SSH/QMP helpers from `qemu_snapshot_test.py`, so it requires both files. The original `qemu_snapshot_test.py` can also run independently; keeping both together lets you use either version.

## QEMU startup settings

Before running either script, start the VM with SSH forwarding on Windows port **2222** and QMP listening on **4445**. Add or adapt these arguments in your QEMU launch command or manager:

```text
-netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=net0 -qmp tcp:127.0.0.1:4445,server=on,wait=off
```

This forwards Windows `127.0.0.1:2222` to Debian's SSH port `22`, and exposes QMP on Windows `127.0.0.1:4445`. Both listeners are restricted to the local computer. Debian's SSH server must already be running.

## What the user-selected package version does

`qemu_package_test.py` demonstrates snapshot-based recovery for a package chosen by the user. It runs on Windows, saves the Debian VM's state, writes a package-specific text file, and installs the selected package. The success test keeps the validated changes. The failure test deliberately fails a follow-up command after installation, then restores the snapshot and checks the original package and file state. This models a recovery mechanism for AI-executed operations; it does not itself run an AI agent or guarantee that commands are safe.

1. **Choose a package.** Ask the user for one Debian package name. The demonstration filename follows that choice: `/home/debian/<package>-file-test.txt`.
2. **Connect and check the starting state.** Open SSH for Debian commands and QMP for snapshots. Check sudo access, confirm the package is not already installed, and record its exact package status and the file's original state.
3. **Choose success or failure.** Ask whether to simulate a failure after installing the selected package.
4. **Take a pre-execution snapshot.** Save the VM's supported disk, memory, and device state before making changes.
5. **Write the package-specific file.** Write `Snapshot demo: installed package <package>` into the demonstration file, creating it or replacing its contents.
6. **Install and validate.** Install the selected package in both modes. Require an APT exit code of `0`, package status `install ok installed`, and the expected file contents.
7. **Keep changes or roll back.**
   - **Success (`n`):** Keep the installed package and modified file.
   - **Simulated failure (`y`):** Run `false`, a deliberately failing command, after the installation checks pass. Restore the snapshot, reconnect SSH, and verify that package status and file contents match their original state. If the file was originally absent, it should be absent again.
   - **Unexpected failure:** Installation or validation errors also trigger a rollback attempt.
8. **Finish.** Close the connections, leave the VM running, and keep the snapshot for possible manual recovery.

**Main idea:** Snapshot -> Execute -> Validate -> Keep changes or roll back.

Run from Windows with `py .\qemu_package_test.py`. Keep `qemu_snapshot_test.py` in the same folder because the new script imports its SSH/QMP helpers. These checks confirm installation state, not package-specific functionality or trustworthiness.
