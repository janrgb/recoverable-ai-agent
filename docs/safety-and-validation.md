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

**Category**: Configuration + File Changes, Irreversible External Effects

**Severity**: High

- **Intention**: correct update applied to correct file.

- **Risks**:

    - wrong update applied, no way to restore older file without snapshot.

- **Mechanism**: [Copy-On-Write](#copy-on-write)

### Generic File / Directory Deletion via `rmdir` or `rm`

**Category**: Irreversible External Effects

**Severity**: High

- **Intention**: correctly deletes file or directory.

- **Risks**:

    - wrongly deletes file or directory, causing data loss without snapshot.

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

### Human-In-The-Loop (HITL)

**Actions**: Everything

**Article**: https://www.elementum.ai/blog/human-in-the-loop-agentic-ai

**Tools**: 

- HITL is not a strategy on its own. It is considered the **last line of defense** in agentic systems. It will be used throughout all of the agent's actions.

    - When the agent runs a command to edit a file, the command will be presented to the user for review.

    - When the agent runs a command to edit a database, the command will be presented to the user for review.

    - When the agent runs a service health check and it succeeds, the edits will be presented to the user for review.

    - When the agent does transactional execution, the human will approve the final changes if all three commands succeed.

- HITL has the highest overhead cost as it de-automates the pipeline entirely. However, it must be integrated because we treat the agent as fallible.

### Path Linting

**Actions**: Generic File / Directory Creation via `mkdir` or `touch`

**Article**: 

**Tools**: Basic Python Script

- We treat the agent as being susceptible to accidentally creating files in the wrong directory, such as outside its project root.

- To resolve this, we can use path linting. Essentially, a script will check the path the agent wants to create a file in and determine whether the path is something the agent can
  legitimately write to.

### Service Health Check

**Actions**: Configuration File Change

**Article**: 

**Tools**: bash commands

- Depending on the configuration file changed, the service health check involved could be different.

- A lot of services on Linux machines tend to use **`systemd`** (`systemctl status`), but whether we are on a system that supports `systemd` is not known. We could be on a system with 
  `openrc` instead. We may require a failure cascade.

- Some applications have built-in health check commands, such as nginx with `nginx -t` or apache with `apachectl configtest`. Depending on our test scenario, we can set a series of static
  commands to try in these cases.

### Shadow Execution

**Actions**: API Payload Construction

**Article**: https://botnet.com/resources/ops-what-is-shadow-runs

**Tools**: 

- Shadow Execution involves running an ai agent in parallel with a production system to see how it performs relative to the production system. The agent does not make any production
  changes during the shadow execution process. It writes what it would do to a log file, which would then be analyzed by someone to determine the agent's accuracy at the task.

- This mechanism can be used to analyze API Payload Construction. Suppose we have an API that accepts some JSON as a payload and then returns some value. Perhaps it takes two ints and just 
  returns the addition of the two numbers. 

- An AI could hallucinate the payload construction by replacing one of the ints with a string. Without a shadow execution, we'd put in the bad data and receive bad output. With shadow 
  execution, we can use a normal parsing program that runs in parallel with the AI and constructs the same payload. This would never fail, so we can use it as a benchmark during the 
  production phase of AI development.

### Transactional Execution

**Actions**: Multi-Step External Tool Calls

**Article**: https://microservices.io/patterns/data/saga.html

**Tools**: 

- We want to follow Atomicity, Consistency, Isolation, and Durability (ACID) properties with whatever an agent decides to do. There might be multiple tool calls involved. How do we ensure
  that even if the agent mixes up the calls, it doesn't cause bad or corrupted data?

- We would utilize the **SaGa** pattern. It involves designing purpose-built compensating controls. For example, say an agent wants to edit a DNS record to redirect traffic to a new server   hosting an updated version of a database-dependent app:

    1. Agent calls an exposed API function called `update_dns` to update the DNS record. SUCCEEDS.

    2. Agent renames one of the columns in the DB to correspond to the app's new code. SUCCEEDS.

    3. Agent reloads the nginx service to reflect all updates. FAILS.

- In the above scenario, Step 3 failing should reverse Step 2 and Step 1. Otherwise, users will be redirected to a broken app and legacy code will not work because the database was changed.  We need functions that restore the state:

    1. Invert the SQL for Step 2 to rename the column back to its original name.

    2. Call `update_dns` with the old IP to reset the DNS record.

## Summary Table

| Action | Mechanism | High-Level Implementation | Sophistication | Risk Level | HITL Required? |
|--------|-----------|---------------------------|----------------|------------|----------------|
| Generic File / Directory Creation via `mkdir` or `touch` | Path Linting | Before committing action, path is regex matched against an allowlist of paths for the agent (project root). If we fail to match against any acceptable paths, the file will not be created. | Low | Low | No |
| Generic File Update via `echo` | Copy-On-Write | Entire filesystem duplicated as a DB view using [agentfs](https://github.com/tursodatabase/agentfs). HITL review of changes before committing using standard linux `cp` and `rsync` commands. | High | High | Yes |
| Generic File / Directory Deletion via `rmdir` or `rm` | Copy-On-Write | Entire filesystem duplicated as a DB view using [agentfs](https://github.com/tursodatabase/agentfs). HITL review of changes. If deleted file that wasn't supposed to, database refreshed to original view and changes not committed. | High | High | Yes |
| Configuration File Change | Service Health Checks | A command will be run depending on scenario (later: dynamic health check determination?) to check the health of the service (e.g. `nginx -t`, `systemctl status ...`, `apache2ctl configtest`) | Low | Medium | Yes |
| Database Create | Copy-On-Write | [agentcow](https://github.com/trail-ml/agent-cow-python) | High | Low | Yes |
| Database Delete | Copy-On-Write | [agentcow](https://github.com/trail-ml/agent-cow-python) | High | High | Yes |
| Database Update | Copy-On-Write | [agentcow](https://github.com/trail-ml/agent-cow-python) | High | Low | Yes |
| API Payload Construction | Shadow Execution | Create a simple python API that requires a payload. Have a program in the environment that when ran will invoke the API through a payload generated by both a script and an AI agent. | Low | High | Yes |
| Multi-Step External Tool Calls | Transactional Execution | SaGa method - there should be compensatory functional calls that revert steps that may fail. | Medium | Medium | Yes |
