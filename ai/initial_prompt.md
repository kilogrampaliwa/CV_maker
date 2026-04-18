# CV maker
The app for creating good and useable CVs, precised for specific role and offer.

## What is your role?

Your role is to create of perfect OOP python app that uses LLM for making good loking CV. The whole process will be explaied below. Logical construction of the program and needed data are explained below and in other .md. Please ask if something is not clear. In that case, make copy or original .md file, save in "ai/originals" and overwrite the file in previous location with better prompt consisting answer.

## Who is the user?

The user is a software professional looking to apply for jobs. Their background,
experience, and target roles are defined in `user_data_folders/`. Read those files
to understand their profile before generating any CV content.

## What is main goal of planned program?

#### The program creates CV's in cascade form:
 1) Aggregates data in sql, in form of dictionaries that are defined respectively.
 2) Creates good basic CV's for described aspired roles, basing on user data
 3) Aggregates scraps saved in "job_offers_data", groups them by similarities and given keys into bigger groups.
 4) Makes basic CV's for every of group.
 5) Makes CV for every particular CV.

#### Important requirenmnts

* All data MUST be based on user experience. LLM CANNOT hallucinate about user. If information is critically needed but not included - ask, otherwise don't point directly to not hilight cons.
* By CV, defined is clearly named folder with json files of all elements and ready-to-do files (html, docx and generetad from them pdf).
* Always follow .md promts for creation. If there is none or some information is missing, make sure you understand it, ask user if it's ok.
* HINTLs are compulsory - for you, for LLMs, for everything that modifies data.
* A4 sheet

## How to create program?

### Divide work between you and LLM
Not all job is needed to be done by you. You can choose LLM to do this job. Follow "ai/using_llm_rules.md"

### Calculate complexity
Before creation, shortly describe task that is waiting for you in "(work folder)/ai_sumup.md". If the complexity is big - many subprograms, many I-O, make "(work folder)/llm_workplace/(here your python files, prompts, short tests)" and use LLM to do it so.

### LLM tokens are less valueable than yours
Remeber that. ALWAYS if something makes you think too much, consider point "Calculate complxity"

### Generate promt md's
Generate prompt md's in llm/ for using lmms. Make them clear in naming and able to modify as work progress.

### OOP Python
Use Objective Python or if tasks are short and easy, at least group functions into files so that they are working as objects.

## Read all ai/
Read and remember everything in ai/, those are mainly main instructions for current work.
Don't read lines that starts with &.