# plex-playlist-copy

Copy all playlists from one Plex home user to another via the Plex API, preserving the exact item order in each playlist.

## About

Built for Plex Home setups where the admin has curated playlists and managed users (kids, guests) need their own copies. Plex has no native "copy playlist to another user" API, so this script does it directly: it reads the source user's playlists and their items in order, checks which items the destination user is allowed to see under their content-rating restrictions, and recreates each playlist on the destination — skipping any playlist that would be incomplete, and skipping playlists that already exist, so it's safe to run repeatedly.

## Requirements

- Python 3.8+ (standard library only — nothing to pip install)
- Network access to both your Plex server and `plex.tv`
- The **Plex Home admin** account's API token (see below)
- Both users must be members of the same Plex Home, and the destination user must have the server shared with them

## Getting your Plex API token (X-Plex-Token)

1. Sign in to Plex Web at **https://app.plex.tv**
2. Open any page on your server, e.g. `http://<server-ip>:32400/web`
3. Open the browser's developer tools (**View → Developer → Developer Tools**, or F12) and go to the **Network** tab
4. Click around in Plex Web (e.g. open a library) and click any request to your server in the Network list
5. In the request **Headers**, find `X-Plex-Token: ...` — that value is your token

Alternative: run this in the browser console on any `app.plex.tv` page and copy the result:

```js
JSON.parse(localStorage.getItem('plex.tv')).user.authToken
```

Or grab it from an existing client config (e.g. `~/Library/Application Support/Plex Media Server/Preferences.xml` on the server, look for `PlexOnlineToken`).

**Treat the token like a password** — it grants full access to your Plex account. Never commit it, never paste it into chat, and prefer the `PLEX_TOKEN` environment variable over the `--token` flag (a flag value can end up in your shell history):

```bash
export PLEX_TOKEN="x-plex-token-here"   # add to ~/.zshrc if you use it often
```

## Usage

Interactive (prompts for everything):

```bash
python3 plex_playlist_copy.py
```

Non-interactive:

```bash
python3 plex_playlist_copy.py \
  --server http://192.168.1.10:32400 \
  --source "MyName" \
  --dest "KidsAccount"
```

(`--token` is optional if `PLEX_TOKEN` is set.)

### Finding your server URL

- Local: `http://<your-server-machine-ip>:32400` (check **Settings → Server → Remote Access** in Plex Web, or `ifconfig`/`ipconfig` on the server)
- If you only have remote access: the script works with the public address too, but local is faster

### Finding home user names

The script matches users by their Plex Home **display title** (the name shown in the user-switcher menu at the top-left of Plex Web), case-insensitive. Run once with a wrong name and it will list the available names.

## Options

| Flag | Meaning |
|---|---|
| `--dry-run` | Print what would be created/skipped/replaced; change nothing. **Always run this first.** |
| `--allow-partial` | Also create playlists where some items are blocked by the destination's content-rating restrictions (blocked items are omitted). Off by default: playlists with any blocked item are skipped entirely. |
| `--replace` | **Destructive on the destination:** any playlist there that shares a title with a source playlist is deleted and recreated from the source (new item order/content). Default is to skip existing playlists untouched. |
| `--server URL` | Plex server base URL |
| `--token TOKEN` | Admin X-Plex-Token (prefer `PLEX_TOKEN` env var) |
| `--source NAME` | Source home user display title |
| `--dest NAME` | Destination home user display title |

## Behavior

1. Resolves both home users on `plex.tv` and fetches each user's per-server access token (as admin, via `/api/servers/<machineId>/shared_servers`).
2. Reads every playlist of the **source** user, including exact item order.
3. Scans which movie-library items the **destination** user can actually see (their rating restrictions apply).
4. Creates each playlist on the destination via `POST /playlists`, **only when every item is visible** — otherwise skipped (unless `--allow-partial`).
5. Playlists that already exist on the destination (same title) are skipped by default, so the script is safe to re-run. With `--replace`, they are deleted and recreated from the source instead.

## Safety notes

- Read-only on the source; creates playlists only on the destination (and only deletes there with `--replace`)
- Tokens are held in memory only and never written to disk by this script
- Re-running without `--replace` is idempotent (existing playlists are skipped)
- Use `--dry-run` first to preview — especially before `--replace`

## Troubleshooting

| Symptom | Fix |
|---|---|
| `home user "x" not found` | Use the display title from the Plex Web user switcher; the script lists valid names |
| `could not get server access token for "..."` | The destination user must be a member of your Plex Home with this server shared (Settings → Manage → Users) |
| `HTTP 401` | Token invalid/expired — grab a fresh one (see above) |
| Playlists skipped as "blocked" | The destination's rating profile hides some items; raise their allowed ratings in Plex Home settings, or use `--allow-partial` |
