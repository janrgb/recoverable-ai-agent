'''
agent.py is where the agent lives.
It is a simple agent without any frameworks like LangGraph or CrewAI involved.
The only abilities exposed to it are being able to run commands on a standard Linux system.
'''

var1 = 3

def my_super():
    global var1
    var1 = 5
    del globals()['var1']
    var1 = 7
    print(var1)

my_super()
print(var1)
