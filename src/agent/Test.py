from MockAgent import MockAgent

# Create agent with prompt
myagent = MockAgent("Make me a sandwich")

# Testing agent
completion = myagent.run()
print(completion)

myagent.using_response = 1
completion = myagent.run()
print(completion)
