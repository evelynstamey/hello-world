# LangGraph for the Publisher, plain Python for Suppliers

The Publisher coordinates slow, unreliable work and must resume after a crash or an overnight wait, which is what LangGraph provides. Supplier loops are short, so they are written by hand in plain Python. Using two approaches is deliberate: the Contract is the shared standard, not the framework.

## Considered Options

- **LangGraph everywhere:** more consistent, but it ties every Supplier to one framework and hides loops the Owner wants to learn.
- **No framework:** fewer dependencies, but means rebuilding saved state and resumption by hand.
