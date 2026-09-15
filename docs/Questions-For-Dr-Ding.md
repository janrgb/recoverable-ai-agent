## Questions for Dr. Ding

1. Are we allowed to use external python packages when developing the solution layer? I am not sure how it works in the research world. For example:

	- AgentCow is a preexisting repository that implements a DB Copy on Write layer between the agent and the database.

	- AgentFS is a preexisting repository that implements copy-on-write by turning the file system into a database view.

		- It does not have support for syncing the view back to the *real* filesystem... BUT we can just do that with
		  normal Linux commands like `cp` and `rsync`.

2. Does it make sense for the prototype to use some kind of deterministic command parsing to determine what kind of solution layer to set up?

	- Depending on what the AI's proposed actions are, the goal is to create a recoverable state that is restored when needed. What that recoverable state entails and what path "rollback" 
      takes depends on what action the agent is trying to do. How do we determine the action the agent is trying to do at runtime?

	- We can't use LLMs or tool calls because they'd be ironic to the stated thesis of the project. The only choice then is to do some parsing to figure out what command the agent is trying      to run (`rm`, `CREATE TABLE`, `shred`) and then decide the solution layer (CoW? Transactional Execution? Rollback? HITL?) accordingly.
