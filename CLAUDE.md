# WoWForge: Brandon's Alliance war room

Dashboard, gear/profession explorer and dressing room for Brandon's nine Alliance WoW characters.
Owner agent: Wren. **Follow the house template:** `/home/brandon/projects/docker/docs/NEW_APP_TEMPLATE.md`
(shared rules: `/home/brandon/projects/CLAUDE.md`).

Repo: https://github.com/bmbell23/WoWForge · Board: **Project #33 "WoWForge"**
(https://github.com/users/bmbell23/projects/33)

## Working rules
- **GitHub Issues are the source of truth.** No local planning `.md` files.
- Every issue is tagged `STORY:` or `BUG:` (title prefix, first line of body, `story`/`bug` label).
- No work without a ticket; ONE active ticket at a time.
- Board flow: Scoping → Ready to Implement → In progress → In Review → Done.
- One ticket = one branch/worktree (`agent-bus/bin/task start`); the PR is the review, the merge is the blessing, and the merge deploys via `./deploy`.
- Gated: writes to `data/wowforge.db` outside the app (back up first), anything touching Brandon's Battle.net secrets.

## Project facts
- Port **8019** (`wowforge_app`), `http://100.69.184.113:8019`
- Stack: Python 3.11 · FastAPI · SQLAlchemy 2 · SQLite (`data/wowforge.db`) · Alembic (runs at container start) · Jinja2 + vanilla JS, no CDNs
- Tests: `pip install -e '.[dev]' && pytest`
- Battle.net credentials live only in `.env` (Brandon fills them); `.env.example` lists the keys.
- The armory is the source of truth: synced fields overwrite hand-entered ones, and the UI says so.
