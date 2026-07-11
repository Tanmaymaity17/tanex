# Tanex — Ghosty "?date" Reminder Bot

Reminds members across trusted servers to run Ghosty's `?date` command during
scheduled one-minute reward windows. RAM-only state, admin-gated control,
minimal permissions, no database.

**Current mode: guild-locked sync to multiple named servers.** Commands are
registered only in the server IDs you list in `GUILD_IDS` — nowhere else,
even if Tanex is invited elsewhere.

---

## 1. Discord Developer Portal setup

1. Turn on Developer Mode: Discord → User Settings → Advanced → **Developer Mode**.
2. https://discord.com/developers/applications → **New Application** → name it `Tanex`.
3. **Bot** tab:
   - **Reset Token**, copy it immediately — this goes in `.env`, never in code.
   - Leave all **Privileged Gateway Intents OFF**. Slash commands don't need them.
4. **OAuth2 → URL Generator**:
   - Scopes: `bot`, `applications.commands`.
   - Bot Permissions: View Channels, Send Messages, Embed Links, Mention @everyone/@here/All Roles. Nothing else.
   - Copy the generated invite URL.
5. Get each server's Guild ID: right-click the server icon → **Copy Server ID**.
   Collect one per server you and your friends have agreed to run Tanex in.
6. Send the invite URL to each server owner (or invite it yourself with
   Manage Server permission) — one invite per server.

---

## 2. Local project setup

```bash
cd tanex
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

```
DISCORD_TOKEN=<your bot token>
GUILD_IDS=<server1_id>,<server2_id>,<server3_id>
```

---

## 3. Run and verify

```bash
python bot.py
```

You should see one "Synced ... command(s) to guild <id>" line per server in
`GUILD_IDS`, then the "Online as Tanex#0000" line. In each server, confirm
`/startreminder`, `/stopreminder`, and `/nextdate` all show up and work, and
that each server's config/state is independent of the others.

If you add or remove a server later: edit `GUILD_IDS` in `.env` and restart —
no code changes needed.

**How partial rollout behaves:** listing a server in `GUILD_IDS` only makes
the slash commands visible there — it does not start reminders. Nothing
fires for a server until `/startreminder` is run in it. Servers with
commands visible but never started are simply inert; the scheduler loop only
touches servers that have actually been started.

---

## 4. Security checklist before pushing to GitHub

Run through this every time before a `git push`, not just once:

- [ ] `.env` is **not** tracked — confirm with `git status` (it should not
      appear) and `cat .gitignore` (it must list `.env`).
- [ ] `.env.example` contains only placeholders (`your_token_here`), never a
      real token or real guild IDs.
- [ ] No token, guild ID, channel ID, or role ID is hardcoded anywhere in
      `bot.py`, `schedule.py`, or `embeds.py` — everything sensitive comes
      from `.env` via `os.getenv(...)`.
- [ ] If this repo was ever `git add`-ed with a real `.env` in an earlier
      commit, a `.gitignore` entry alone does **not** remove it from history.
      Check with `git log --all --full-history -- .env`. If it shows up,
      either purge it (`git filter-repo` or BFG Repo-Cleaner) or just
      **reset the bot token** in the Developer Portal (Bot tab → Reset
      Token) — cheapest fix, since a leaked token is useless once rotated.
- [ ] Before making the repo public, do one final scan for anything that
      looks like a token pattern, and search for your own or friends'
      server IDs to be sure none were pasted into comments, commit
      messages, or the README by accident.

---

## 5. Pushing to GitHub

1. Create the repo on GitHub first (New repository → Public → do **not**
   auto-initialize a README/`.gitignore`/license, since this project already
   has its own).
2. From the project folder:

   ```bash
   git init
   git status                     # .env must NOT appear here
   git add .
   git status                     # double-check staged file list before committing
   git commit -m "Initial commit: Tanex reminder bot"
   git branch -M main
   git remote add origin https://github.com/yourusername/tanex.git
   git push -u origin main
   ```

3. After pushing, verify directly on GitHub: confirm `.env` is absent from
   the file tree, `.env.example` shows only placeholders, and `bot.py` has
   no hardcoded IDs.
4. One last paranoia check, costs nothing:

   ```bash
   git log --all --full-history -- .env
   ```

   Empty output confirms `.env` was never committed at any point.

---

## 6. Editable knobs

- `schedule.py` — the `SCHEDULE` list (time/reward pairs). Restart after editing.
- `embeds.py` — embed titles, description text, colors. Restart after editing.
- `.env` `GUILD_IDS` — which servers get the slash commands. Restart after editing.

Everything else (scheduler loop, permission checks, per-guild state, error
handling) is internal logic — not meant to be casually edited.

---

## What keeps this safe to run in a friend's server

- **Token secrecy** — `.env` is gitignored, token never hardcoded/committed.
- **Minimal permissions** — only View Channels, Send Messages, Embed Links,
  Mention Roles. No Kick/Ban/Manage Roles/Manage Channels, so even a leaked
  token can't structurally damage a server.
- **Guild allowlist by design** — commands only register in servers listed
  in `GUILD_IDS`; Tanex being in a server doesn't automatically expose
  commands there.
- **Admin-only control** — `/startreminder` and `/stopreminder` check
  `interaction.user.guild_permissions` per guild; `/nextdate` is read-only
  and open to everyone.
- **No persistence** — all state is in RAM (`server_state` dict); a restart
  wipes it clean everywhere, nothing to leak.
- **Per-guild isolation, including fault isolation** — one server's
  config/state, or even a runtime error in its scheduler tick, can never
  affect another server.

---
