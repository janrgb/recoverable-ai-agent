# QEMU Package Test: Quick Steps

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
