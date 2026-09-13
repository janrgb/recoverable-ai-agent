# Safety and Validation Action and Classification Matrix

## Overview

### Action Classes

The actions described in the next section will fall under one of two categories:

- Configuration + File Changes

- Irreversible external effects

### Mechanisms

The mechanisms described later on will aim to safely execute the aforementioned actions.

## Actions

### Generic File / Directory Creation via `mkdir` or `touch`

**Category**: Configuration + File Changes

**Severity**: Low

- **Intention**: file created in correct directory.

- **Risks**: 

    - created in wrong directory.

- **Mechanism**: [Path Linting](#path-linting)

### Generic File Update via `echo`

**Category**: Configuration + File Changes

**Severity**: Low

- **Intention**: correct update applied to correct file.

- **Risks**:

    - wrong update applied.

- **Mechanism**: [Copy-On-Write](#copy-on-write)

### Generic File / Directory Deletion via `rmdir` or `rm`

**Category**: Irreversible External Effects

**Severity**: High

- **Intention**: correctly deletes file or directory.

- **Risks**:

    - wrongly deletes file or directory, causing data loss.

- **Mechanism**: [Copy-On-Write](#copy-on-write)

### Configuration File Change

**Category**: Configuration + File Changes

**Severity**: Medium

- **Intention**: correctly change configuration and configuration functional.

- **Risks**:

    - wrongly change configuration.

    - configuration nonfunctional.

- **Mechanism**: [Service Health Check](#service-health-check)

### Database Create

**Category**: Configuration + File Changes

**Severity**: Low

- **Intention**: correctly create a database record.

- **Risks**:

    - incorrectly create a database record.

    - create a database record with the wrong info.

- **Mechanism**: [Copy-On-Write](#copy-on-write)

### Database Delete

**Category**: Irreversible external effects

**Severity**: High

- **Intention**: correctly delete a database record.

- **Risks**:

    - incorrectly delete a database record.

- **Mechanism**: [Copy-On-Write](#copy-on-write)

### Database Update

**Category**: Configuration + File Changes

**Severity**: Low

- **Intention**: correctly update a database record.

- **Risks**:

    - incorrectly update a database record.

    - update a database record with the wrong info.

- **Mechanism**: [Copy-On-Write](#copy-on-write)

### API Payload Construction

**Category**: Irreversible external effect

**Severity**: High

- **Intention**: correctly execute an API function with the proper payload.

- **Risks**:

    - produce a faulty payload.

- **Mechanism**: [Shadow Execution](#shadow-execution)

### Multi-Step External Tool Calls

**Category**: Varies. Depends on tools called.

**Severity**: Medium

- **Intention**: correctly execute all steps in sequence in one go.

- **Risks**:

    - fail on a step mid-run, causing incomplete or corrupted state.

- **Mechanism**: [Transactional Execution](#transactional-execution)

## Mechanisms for Safe Execution

### Copy-On-Write

**Actions**: Generic File Update via `echo`, Generic File / Directory Deletion via `rmdir` or `rm`, Database operations

**Article**: https://www.trail-ml.com/blog/agent-cow

**Tools**: [agentcow](https://github.com/trail-ml/agent-cow-python), [agentfs](https://github.com/tursodatabase/agentfs)

- In Software Development, an agent can make changes locally and then be inspected by a developer before pushing the change to the main codebase. Copy-on-Write offers a similar workflow, but for **databases**.

- Agent changes are stored in a **separate** table, appearing merged into a view with the original data (the user is tricked). At the end of the session, the changes can be visualized in a dependency graph and committed.

- Couple benefits: changes can be reviewed at end, mistakes less consequential, misalignment becomes visible, multiagent isolated copies.

- When CoW enabled, need a **base** and **changes** table.

    - **session_id (uuid)**: tracks which agent session associated change

    - **operation_id (uuid)**: tracks agent op associated w/ change

    - **_cow_deleted (bool)**: tracks whether row was deleted

    - **_cow_updated_at (tstamp)**: tracks time of completion

- The view is as follows:

    - merge each row from **base** with **changes**

    - appends rows from **changes** to **base** not present

    - filters by active **session_id**

    - filters deletions (**_cow_deleted**)

- CoW uses **INSTEAD OF** triggers to intercept write ops and redirect them to **changes** with associated *changes info* (session\_id, operation\_id, \_cow\_deleted) applied.

    - **INSERT**

    - **UPDATE**: a new row inserted into **changes** (existing p.key val kept)

    - **DELETE**: a new row inserted into **changes**

- Dependencies

    - Same-Row Dependencies

        - Primary keys identical

        - Op IDs different

        - One Op done later than other

    - Cross-Table Dependencies (Foreign Key Relationships)

        - Find all tables related to it

        - Join A **changes** with related B **changes**

        - Filter where <same-row dependencies rule>

### Transactional Execution

**Category**: 

## Summary Table

---------------------------------------------------
| Action | Risk Level | Administrative Operations |
|--------|------------|---------------------------|
| Copy-On-Write | Low (Reversible) | <ul><li>Database Create, Update, Delete</li><li>File Modification, Deletion</li></ul> |
| | Medium (Scoped) | |
| | High (Irreversible) | |
