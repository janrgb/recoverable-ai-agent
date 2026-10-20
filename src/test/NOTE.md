## Purpose
---

This folder is for tests regarding the architecture of an SLM analyzing the command output of the LLM and determining approval of actions based on system state.

## Requirements
---

Currently, it consists of one file: `agent_verifier.py`. To run it, you will need various dependencies, contained within requirements.txt.

You will also need an ollama instance running on your machine with the `qwen2.5:3b` model installed. You must also have an OPENROUTER_API_KEY environment variable in your shell environment (linux).
