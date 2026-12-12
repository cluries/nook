# Agent collaboration

Do not start agents. Use Rex or Herdr Core to locate an already-running target agent, then use `send` for all communication. Include your reply address in each task. The worker sends its result to that address when finished. Never read or capture another agent's terminal output.

## Rex

```sh
# Coordinator
rex block ls --json
# Set worker_block to the target agent's block ID.
rex send --submit -b "$worker_block" "$task Reply to Rex block $REX_BLOCK."

# Worker
rex send --submit -b "$coordinator_block" "$result"
```

## Herdr Core

```sh
# Coordinator
hc ls
# Set worker_terminal to the target agent's terminal ID.
hc send "$worker_terminal" "$task Reply to Herdr terminal $HC_TERMINAL_ID."

# Worker
hc send "$coordinator_terminal" "$result"
```
