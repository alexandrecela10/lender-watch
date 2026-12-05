# 10. Recording what people do, without recording who or what

Milestone M1 of `plans/adoption-and-impact.md`. Written 2026-12-04. Every output below is real. The clicks were made by a script on the public demo list, not by an analyst.

## What it is

Each time the tool shows a flag, it writes one line. Each time a person does something with that flag, it writes another. Both lines carry the same random id, so they can be joined.

| Event | When it's written |
|---|---|
| `shown` | A flag appears in the app, the desk, Excel, chat or a workbook |
| `opened` | The person picks that company in the app to see its proof |
| `confirmed`, `dismissed` | The person says "Real warning" or "Not a concern" in the app, or gives a verdict in chat (`mark_alert`) |
| `decision_changed`, `decision_unchanged` | The person says whether it changed what they plan to do |
| `match_same`, `match_different` | The person answers a possible match |

Example: KnowBe4 is flagged in the app, then again in chat, then confirmed. All three lines share one id, so that's one flag with one verdict. With a new id each time it would read as two flags and one verdict: half the true share.

## Without vs with

**The question: of the companies flagged on the demo list, how many did someone act on?**

Without, the only record is this, and it can't answer:

```
source  names_in  flagged  worth_a_look
app     6         2        1
```

With, after a script clicked "Real warning" and "Yes, it did" on KnowBe4:

```
output    source  event             flag_level
e85d0fcb  app     shown             flagged
0ce67f86  app     shown             flagged
027c1cff  app     shown             worth_a_look
e85d0fcb  app     confirmed
e85d0fcb  app     decision_changed
```

Three flags shown, one acted on, one decision changed. No company name anywhere. The new question in the app:

![The question under the loan table](../progress/img/M1-flag-question.png)

**Where the name goes.** The metrics file has only the random id. The decision store keeps a scrambled fingerprint of "this person, this company, this quarter" next to that id, made with a secret key. So checking a confidential list never saves that list.

## One thing that went wrong

`what_changed` checks two quarters to compare them. My first design recorded flags inside the shared check, so last quarter's flags would have counted as shown. Nobody saw them. The share acted on would have dropped for no reason. Now `what_changed` records only the alerts it puts on screen.

**A second one, found by an independent check after the build.** A click in the app was saved under a different session from the run it belonged to. Streamlit runs a click's code before the page's code, and the page's code was what set the session. My test checked that the click was saved, not whose it was. It now checks both.

## Limits

- The app opens on the worst company by default. That isn't counted as `opened`, because the person didn't choose it. A verdict on it still counts.
- The desk and Excel show flags but have no verdict button. A verdict on those comes from chat or the app.
- The app's verdict is only counted. It doesn't join the golden set, unlike a verdict given in chat.
- "It changed my decision" is the person's word. Nothing checks it.

## Check yourself

1. Why does a flag need an id that stays the same across screens?
2. Why not use a hash of the company name as that id?
3. Why is "opened" a weaker signal than "confirmed"?

<details><summary>Answers</summary>

1. So showing it again doesn't add to the count. Otherwise heavy use makes the share acted on look worse.
2. Anyone with a list of company names could hash each one and compare. A random id can't be reversed.
3. Opening costs one click and can be curiosity. Confirming means the person took a position on it.

</details>

## In one line

I count what people do with each answer, not how often the tool runs, and I do it with random ids so no portfolio name ever reaches the usage log.
