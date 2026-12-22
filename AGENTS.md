# MDDS 2.0 Repository Workflow

## Incremental Git commits

- Create small, logically grouped local commits after each meaningful implementation task.
- Keep related implementation code and its tests together; do not accumulate an entire phase into one large commit.
- Use Conventional Commit messages that state the purpose of the change.
- Run the relevant tests before committing and review the staged diff with `git diff --cached --check`, `git diff --cached --stat`, and `git diff --cached --name-status`.
- Stage explicit files or hunks. Never use `git add .` or force-add ignored data.
- Exclude credentials, `.env` files, databases, patient records, datasets, medical images, model binaries, checkpoints, virtual environments, and other generated artifacts.
- Do not rewrite existing commit history.
- Do not push or merge into `main` without explicit user authorization.
- At the end of each task, report the commits created and the final working-tree status.
