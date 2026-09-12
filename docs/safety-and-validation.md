# Safety and Validation Action and Classification Matrix

## Overview

### Action Classes

The actions described in the next section will fall under one of two categories:

- Configuration + File Changes

    - Backup, CoW, or filesystem snapshot + validation.

- Irreversible external effects

    - Require approval (**HITL**) before final action rather than rely on rollback

## Actions

### Copy-On-Write

**Category**: Configuration / File Changes

**Article**: https://www.trail-ml.com/blog/agent-cow



## Summary Table

--------------------------------------------------------------
| Risk Level | Administrative Operations | Primary Mechanism |
|------------|---------------------------|-------------------|
| Low (Reversible) | | | |
| Medium (Scoped) | | | |
| High (Irreversible) | | | |
