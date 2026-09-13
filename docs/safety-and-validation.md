# Safety and Validation Action and Classification Matrix

## Overview

### Action Classes

The actions described in the next section will fall under one of two categories:

- Configuration + File Changes

- Irreversible external effects

### Mechanisms

The mechanisms described later on will aim to safely execute the aforementioned actions.

## Actions

### File Creation

**Category**: Configuration + File Changes

- **Intention**: file created.

- **Risks**: 

    - created in wrong directory.

- **Mechanism**: [Copy-On-Write](#copy-on-write)

## Mechanisms for Safe Execution

### Copy-On-Write

**Category**: Configuration / File Changes

**Article**: https://www.trail-ml.com/blog/agent-cow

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

## Summary Table

---------------------------------------------------
| Action | Risk Level | Administrative Operations |
|--------|------------|---------------------------|
| Copy-On-Write | Low (Reversible) | <ul><li>Database Create, Update, Delete</li><li>File Modification, Deletion</li></ul> |
| | Medium (Scoped) | |
| | High (Irreversible) | |
