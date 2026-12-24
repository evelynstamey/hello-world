# LangGraph for the Publisher, plain Python for Suppliers

The Publisher coordinates slow, unreliable work and must resume after a crash or an overnight wait, which is what LangGraph provides. Supplier loops are short, so they are written by hand in plain Python. Using two approaches is deliberate: the Contract is the shared standard, not the framework.

This makes the Publisher a [Process Manager](https://www.enterpriseintegrationpatterns.com/patterns/messaging/ProcessManager.html). It saves the progress of each Order and chooses the next step from the last result: collect the delivery, ask QA, start another Order Attempt or finish. The saved progress, not the pattern itself, is what lets an Order continue after a crash.

## Considered Options

- **LangGraph everywhere:** more consistent, but it ties every Supplier to one framework and hides loops the Owner wants to learn.
- **No framework:** fewer dependencies, but means rebuilding saved state and resumption by hand.
