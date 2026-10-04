'''
The Middleware class is meant to do a couple things:
    - Check command for validity
    - Determine what environment to execute in, if at all
    - Determine additional validation constraints
'''

import subprocess

class Middleware:

    def __init__(self, commandstr: str, mode: int):
        '''
        Constructor args:
            - commandstr: the command string.
            - mode: execution mode.
        '''
        self.mode = mode
        self.commandstr = commandstr

    def validate_bash_syntax(self) -> bool:
        try:
            subprocess.run(
                    ['bash', '-n'],
                    input=self.commandstr,
                    text=True,
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
            )
            return True
        except subprocess.CalledProcessError:
            return False

    def run_validation(self) -> bool:
        if not self.validate_bash_syntax():
            print("Suntax of command is incorrect.")
            return False


        # All checks passed
        return True
