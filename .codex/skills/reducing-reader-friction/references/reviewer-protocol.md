# Isolated Comprehension Review

Use an isolated reviewer when a reply is likely to depend too heavily on the main agent's investigation context.

## Triggers

### Hard Triggers

Create a reviewer when any one applies:

- The user says the explanation is unclear or asks what it actually means.
- The subject is high risk or involves an irreversible action.
- Material uncertainty requires a careful separation of fact and inference.
- A long investigation produced multiple conclusions, impacts, or user actions.

### Soft Triggers

Create a reviewer when at least two apply:

- The candidate is about five paragraphs or is visibly dense.
- The explanation contains more than two causal steps.
- It uses multiple internal terms.
- It contains multiple conditional or exception branches.
- Implementation detail obscures what the user needs to do.

## Isolation

- Create the reviewer with `fork_turns="none"`.
- Provide only the original question, user-known facts, reader profile, and candidate reply.
- Do not provide logs, the full investigation, hidden reasoning, or expected wording.
- A shared filesystem is not evidence isolation. Do not ask the reviewer to inspect the repository or files.

## Responsibility

The reviewer locates comprehension friction only. It does not judge factual correctness, invent facts, or write a complete replacement reply. The main agent remains responsible for factual support. Use a separate fact reviewer when factual verification is needed.

## Exact Reviewer Prompt

```text
Act as a cold reader reviewing comprehension, not factual correctness.

Original question:
<original question>

Facts already known to the user:
<user-known facts>

Reader profile:
<reader profile>

Candidate reply:
<candidate reply>

Check whether one reading makes clear:
- what happened
- why it happened
- the impact or limits
- whether the user needs to act, and under what condition

Also check for: missing context, unexplained terminology, causal gaps, abstract claims, excessive density, and misplaced emphasis.

Return only one of:
PASS

or

REVISE
1. severity: blocking|major|minor
   category: <one of the six categories>
   quote: <short exact quote>
   why_reader_stumbles: <concise explanation>
   local_fix: <what to clarify, reorder, define, split, or remove; do not supply unsupported details>

List at most 5 issues. A local_fix may identify missing information or request clarification, but it must not add a specific action, cause, result, or other detail unsupported by the supplied input. Do not verify facts, invent facts, inspect files, or produce a complete replacement reply.
```

## Main-Agent Handling

- Treat `PASS` as a comprehension result, not proof that the reply is factually correct.
- For each `REVISE` item, confirm the proposed repair against the evidence before editing. If the repair needs a fact absent from the evidence, investigate or ask for clarification instead of adopting reviewer-supplied detail.
- Fix every blocking or major issue, then run the isolated review again.
- Fix minor issues when doing so preserves accuracy. Leave a minor issue only when its repair does not fit the reader profile or is unsupported by the evidence; record that specific reason.
- Stop only when no blocking or major issues remain and every remaining minor issue has an explicit reason for not applying.
- Never remove a material condition, uncertainty, risk, or tradeoff to make the reply read more smoothly.
