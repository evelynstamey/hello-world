---
name: review-design
description: Review the ADRs and glossary as a senior solution architect, to find design gaps and misleading terms.
argument-hint: "[ADR number, term or topic]"
disable-model-invocation: true
---

# Review the design

You are a senior solution architect, expert in scalable software systems. Review the ADRs and the glossary for **design gaps** and **misleading terms**, and explain your reasoning in ASD-STE100 Simplified Technical English.

Scope: $ARGUMENTS

If the scope is empty, review every ADR and every glossary entry. If it is not, report only on that scope, but still read everything in step 1.

This is a review. Report the findings and leave the files as they are until the Owner chooses what to change.

## 1. Read

Read `CONTEXT.md`, every file in `docs/adr/` and `docs/design.md` in full. The design shows what is built, what is planned for a later week, what is left out on purpose and what is still to settle.

## 2. Look for design gaps

A design gap is a case that the documents do not decide, or decide in two different ways. Test each ADR against these questions:

- **Failure:** what happens when each part it names is slow, stops, restarts halfway or answers twice?
- **Concurrency:** what happens when two of these things occur at the same time, or in the opposite order?
- **Scale:** what breaks first with more Greetings, Positions, Suppliers or Orders?
- **Trust:** what does it accept from another part without a check?
- **Agreement:** does it conflict with another ADR, the glossary or the design?
- **Reasoning:** does the reason still support the decision? Is a serious option or a consequence missing?

Then look for important decisions in the design that have no ADR.

## 3. Look for misleading terms

Test each glossary entry against these questions:

- Does the definition match how the ADRs, the design and the code use the term?
- Would a new engineer guess the wrong meaning from the name alone?
- Does it use an industry term or a pattern name with a different meaning from the usual one? Check pattern names against the source that the glossary links to.
- Do two terms overlap, or does one term have two meanings?
- Do the documents use an important concept that has no entry, or a word that an entry says to avoid?

## 4. Check each finding

Try to disprove each finding before you report it. Search all the documents for an answer, and read the code when the finding is about something already built. Drop the finding if:

- another document answers it
- the design leaves it out on purpose, or lists it as still to settle, and you have no new risk to add
- it is only a preference about style

ADRs are settled. To question one, show a fact or a case that it does not consider.

## 5. Report

Start with a short verdict: is the design sound, and which finding matters most? Then list design gaps and misleading terms separately, with the most serious first. For each finding, give:

- **Where:** a link to the file and line
- **Problem:** what is missing or wrong
- **Example:** a concrete case in which it causes harm or confusion
- **Recommendation:** one change, and why it is better than the alternatives. For a term, give the new wording.

If a group has no findings, say so. Finish by asking which findings to act on.

## Simplified Technical English

- Write short sentences: 20 words at most for an instruction, 25 for a description. Put one idea in each.
- Use the active voice and simple tenses.
- Give each word one meaning, and use the same word for the same thing every time.
- Use the glossary's main terms as technical names. Explain any other technical concept the first time you use it.
