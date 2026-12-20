# Round 6: five ways of writing the same kind of teaching text

2026-12-20. Material: a question bank about a storage interface specification, 45 to 70 old questions per round, for readers who look things up at work. The four sections of every question stayed the same; only the inside of the explanation changed. The user judges the result on the finished pages, so nothing here says which method teaches best.

| Round | Method | Questions | Explanation, median Chinese characters | With a figure | With a table |
|---|---|---|---|---|---|
| before | no set method | 33 | 317 | 28 | 22 |
| 1 | starts from a situation at work | 19 | 252 | 15 | 9 |
| 2 | one numbered main figure, the text follows its numbers | 17 | 228 | 17 | 2 |
| 3 | one question, one point | 23 | 72 | 7 | 7 |
| 4 | method 1, drafted by a smaller model from a written brief, checked by the larger one | 24 | 242 | 9 | 20 |
| 5 | situation, numbered figure and short text together | 21 | 129 | 20 | 1 |

## Cost

Fifteen volumes took 46 minutes, about 203,000 output tokens for the main session and 312,000 tokens for the drafting agent. What saved the most, in the author's view (not measured separately): reading one section at a time from the bookmarks instead of whole pages, three volumes per pass through the checks, and a script that listed every wrong figure page at once.

## Review by a model of another family

One volume per round, chosen as the one most likely to hold mistakes. Every quotation was checked against the source and every point judged in the specification.

| Volume | Points raised | Confirmed | Kind |
|---|---|---|---|
| health (1) | 4 | 4 | a condition left out |
| memory (2) | 5 | 5 | two conditions left out, two "should" written as a must, one word too narrow |
| capacity (3) | 7 | 6 in full or in part | conditions left out; one point misread the source |
| data (5) | 5 | 5 | a condition, two page references, two claims of the author's own |

No statement was the opposite of the specification. The habit to work on is clear: a short sentence drops its condition.

The volume of round 4 was still under review when this was written.

## What the smaller model did well and not so well

- Facts and page references held up in the spot checks, and it marked by itself what the specification leaves open.
- It said "the specification says" three to eight times as often as the author, and opened many explanations with a colleague asking a question. About thirty sentences were reworded by hand.
- It used tables where the method asked for a situation and a figure.

## For the framework

- A count of habits on the source text missed the one complaint the user had: too much bold. It came from the style sheet. Counting on the rendered page found it (about 30% of the characters).
- A rule that can be checked belongs in the build. The limit of one bold sentence per question caught the author within the hour.
- The source check should report all wrong pages in one run, with the right ones.
- The guard refused a long here-document because of the fence marks in its text.
