You are building the basic-instinct repo in the current directory (~/src/basic-instinct, git already initialized).

Read the file CAT.md in this directory first. It is the complete build specification (the /goal). Execute it exactly and autonomously:

- Build the entire repo in one run per CAT.md. Follow its implementation order (section 14) and its done criteria (section 0). Create every file and route; do not delete scope to finish faster.
- Do not ask questions. Make reasonable choices and continue. Do not stop until section 0 of CAT.md is true or you hit a hard external blocker (then write BLOCKED.md explaining it).
- Hard constraints: free resources only. No paid APIs, no new account signups, no purchases, no cards. Do not send emails or messages to anyone. Never print secrets. Product name is Basic Instinct; do not copy Instinct trademarks (per CAT.md).
- Environment already has: Docker 29 + docker compose v5, Node 22, Python 3.13, git. Docker Hub, npm and pip are reachable through the terminal.
- At the end, validate: `docker compose config` must pass, and run whatever build checks time allows. Write a short BUILD-REPORT.md with what works and what remains.

Start now with step 1 (Compose + db + auth + web shell) and keep going.
