# Using LLMs rules

## 1. LOG everything
Create logs for programs using LLM's and changeing database. Log everything, divide logs as follows:
- main log
- llm log
- database log

## 2. HITL
Human In The Loop - anytime you connect an API agent, changes data, saves data - human must accept that.
Exclusions:
- using free or cheap models for few tokens
- generic extensions that follows already known and tested rules

## 3. Cascade
Before new module from given list in "llm/list.json" 4 most fitted, optimal models.
1) Aggregate them from the chapest to most expensive.
2) Type them prompt that if they have difficulty, they can ask for better model.
3) Check if output fulfills expectations (pytest warmly welcomed).
4) If 2. or 3. gives wrong result, ask beter model.

In case all 4 models fail, select another, stronger one. If it fails, ask HITL new recommendations.

## 4. Anonymous
Don't use data information (name, age etc) for searchin unless prompted different. Then, always ask hitl. Don't save it to database until hitl let's you to proceed.