'''
recoverable-ai.py is the entrypoint to the entire system.
It will ask the user for a prompt: the first domino.
It will call the agent with this prompt, and then the cycle is
self-explanatory from there:

    agent -> proposed action -> prepare recoverable state -> execute ->
    validate -> commit or rollback.
'''

from src.agent.MockAgent import MockAgent
from src.middleware.Middleware import Middleware

class Main:

    def __init__(self): pass

    def run(self, mode: int = 0):
        '''
        run() Args:
            - mode: execution mode.
                - 0 = isolated + validation
                - 1 = isolated only
                - 2 = direct
        '''
        # Banner
        print("\n==========WELCOME TO RECOVERABLE AI AGENT v0.1==========\n")
        print("This program is a work in progress.\n")

        # Ask the user for their prompt.
        prompt = input("Tell the agent to do something: ")

        # Create the agent.
        agent = MockAgent(prompt)
        
        # Select response (this will be deleted after agent integration):
        agent.using_response = 1

        # Get the response.
        commandstr = agent.run()

        # Print the response.
        # print(commandstr)

        # Create Middleware.
        middleware = Middleware(commandstr, mode)
        
        # Middleware Command Validation
        if middleware.run_validation():
            print("Validation passed.")
        else:
            print("One or more errors occurred while validating the command.")


# Entrypoint
if __name__ == "__main__":
    main = Main()
    main.run()
