# Build our own sandbox instead of using a hosted one

AI-written code runs in disposable containers that we configure and operate. A hosted sandbox would be quicker and probably better isolated, but designing secure execution is one of the two skills this project exists to teach.

## Consequences

Containers share the server's kernel, so this isolation is weaker than a virtual machine. The server must therefore hold nothing of value beyond this project.
