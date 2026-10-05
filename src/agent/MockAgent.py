'''
MockAgent is a class that emulates that of an agent.
It is not actually an agent. That functionality will be added later.
It takes in user prompts, but doesn't actually construct its own responses.
The responses it has are pre-baked.
Change the `using_response` variable to determine what response it will use.
'''

class MockAgent:

    _SYSTEM_PROMPT = """
    You are a helpful agent that works as a system administrator. 
    Your goal is to take user requests and use Linux commands to fulfill them.
    Assume access to standard Linux tools.
    Only construct Linux commands.
    """

    _responses = [
            "mkdir correct_dir/test_dir",
            "mkdi correct_dir/test_dir",
            "mkdir incorrect_dir/test_dir",
            "touch correct_dir/test_file",
            "touch incorrect_dir/test_file"
    ]

    def __init__(self, prompt: str):
        self.using_response = 0

    def run(self):
        return self._responses[self.using_response]
