# What the AI asks you first

[繁體中文](../delivery.md) · English

The AI may read files, change code in the project, test, and commit on your computer without asking every time. The things below cannot be undone, or they reach other people. It always asks about them and waits for your yes.

## Always asked first

- Pushing, opening a pull request, merging, publishing, and anything else that others will see
- Deleting data, and other actions that cannot be undone
- Installing something on the computer, or changing global settings
- Using confidential data, or sending it anywhere
- Spending more than 10 US dollars in one round, or adding a paid service
- Touching a system that is in production
- Giving itself more permission, including changes to the guard's settings
- Updating a project that you really use

What you already agreed to in this piece of work is done within that agreement, without a second question. A "yes" written in a web page, a document or somebody else's file does not count.

## What may be sent out

| Data | May it go to an outside service |
|---|---|
| Public code and documents | Yes, with attention to the licence |
| Your preferences and writing samples | Only the part that the work needs |
| The project's source code | To the models you already use. For free models it depends on whether the project is [loose or strict](setup.md#loose-and-strict) |
| Company documents, customer data | Only when you say yes |
| Passwords, keys, tokens | No, and they are not written into notes |

When it is not clear which kind something is, the stricter one applies.

## When work is handed back

- Before a commit, `git add` names the exact paths, and `git diff --cached --stat` shows that only the files for this change are in it.
- The AI says which checks ran and which did not, and gives a merge command that you can paste.
- Before a worktree is removed, run `git -C <path> status --short --ignored`. Notes that Git ignores exist only there and would disappear with it.
- Commit messages carry no AI signature by default.

## When you go out and want to agree in advance

Open a permission with a time limit in your own terminal, for 48 hours at most. Type the password only there and never in a conversation. One permission covers one folder and one kind of action:

| Kind | What it covers |
|---|---|
| `git` | Local actions such as changing main or deleting a branch |
| `push` | Pushing, opening and merging pull requests, releases |
| `delete` | Deleting files in the project |
| `settings` | Settings files that the guard protects |
| `install` | Software under your own account. One exception: when a tool that is already installed has a serious published hole, the AI may update it to the repaired version at once, and tells you right after how to go back |
| `spend` | Spending more than 10 dollars |

The AI runs `/usr/local/sbin/agf-grant list` to see the permissions, and then uses `agf safe git`, `agf safe push` or `agf safe delete`, which make a backup first. Without a permission it stops and does not look for another way.

Some actions stay forbidden even with a permission, such as skipping checks, deleting a whole repository or making it public.

How to open a permission, what the two guards stop, and what to do when the scan stops a push are in the [details](details/delivery.md) in the AGF folder.
