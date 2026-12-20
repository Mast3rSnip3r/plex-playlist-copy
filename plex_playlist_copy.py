#!/usr/bin/env python3
"""Copy Plex playlists from one home user to another via the Plex API.

Self-contained (Python 3 stdlib only). Run on a Mac terminal:

    python3 plex_playlist_copy.py

It prompts for:
  - Plex server URL        e.g. http://127.0.0.1:32400
  - Admin API token        X-Plex-Token of the Plex Home admin account
                           (or set the PLEX_TOKEN environment variable)
  - Source user name       playlists are copied FROM this home user
  - Destination user name  playlists are created ON this home user

Rules:
  - Playlists already existing on the destination are skipped (default),
    or deleted and recreated from the source with --replace.
  - A playlist is only created if EVERY item is visible to the destination
    user (rating restrictions). Partial playlists are skipped unless
    --allow-partial is passed.

Options:
  --allow-partial   create playlists even if some items are blocked
                    (items the destination can't see are omitted)
  --replace         delete destination playlists that share a title with a
                    source playlist, then recreate them from the source
  --dry-run         show what would be created, create nothing
  --server/--token/--source/--dest   skip the prompts
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

PLEX_TV = 'https://plex.tv'
CID = 'plex-playlist-copy-script'


def die(msg):
    print(f'ERROR: {msg}', file=sys.stderr)
    sys.exit(1)


def api(base, path, token, method='GET', params=None, want_json=True):
    url = base.rstrip('/') + path
    if params:
        url += '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, method=method, headers={
        'X-Plex-Token': token,
        'X-Plex-Client-Identifier': CID,
        'X-Plex-Product': 'PlexPlaylistCopy',
        'Accept': 'application/json' if want_json else 'application/xml',
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode()
            return resp.status, (json.loads(body) if want_json else body)
    except urllib.error.HTTPError as e:
        die(f'HTTP {e.code} from {url}: {e.read()[:300].decode(errors="replace")}')


def ask(prompt, default=None):
    suffix = f' [{default}]' if default else ''
    val = input(f'{prompt}{suffix}: ').strip()
    return val or default or die(f'{prompt} is required')


def home_users(admin_token):
    _, xml = api(PLEX_TV, '/api/home/users', admin_token, want_json=False)
    import xml.etree.ElementTree as ET
    users = {}
    for u in ET.fromstring(xml):
        users[u.attrib['title'].lower()] = u.attrib['id']
    return users


def server_token_for(admin_token, machine_id, user_id):
    _, xml = api(PLEX_TV, f'/api/servers/{machine_id}/shared_servers', admin_token, want_json=False)
    import xml.etree.ElementTree as ET
    for inv in ET.fromstring(xml):
        if inv.attrib.get('userID') == str(user_id):
            return inv.attrib['accessToken']
    return None


def paged(base, path, token):
    start, out = 0, []
    while True:
        st, d = api(base, path, token, params={
            'X-Plex-Container-Start': start, 'X-Plex-Container-Size': 200})
        items = d['MediaContainer'].get('Metadata', [])
        out.extend(items)
        start += len(items)
        total = int(d['MediaContainer'].get('totalSize', d['MediaContainer'].get('size', 0)))
        if not items or start >= total:
            return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--server')
    ap.add_argument('--token')
    ap.add_argument('--source')
    ap.add_argument('--dest')
    ap.add_argument('--allow-partial', action='store_true')
    ap.add_argument('--replace', action='store_true',
                    help='delete same-titled destination playlists and recreate from source')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    server = args.server or ask('Plex server URL', 'http://127.0.0.1:32400')
    admin_token = args.token or os.environ.get('PLEX_TOKEN') or ask('Admin X-Plex-Token')
    source_name = (args.source or ask('Source user name')).lower()
    dest_name = (args.dest or ask('Destination user name')).lower()

    # server machine identifier
    _, root = api(server, '/', admin_token)
    mid = root['MediaContainer']['machineIdentifier']
    print(f'server: {root["MediaContainer"].get("friendlyName")} ({mid})')

    users = home_users(admin_token)
    for name in (source_name, dest_name):
        if name not in users:
            die(f'home user "{name}" not found. Available: {sorted(users)}')
    src_tok = server_token_for(admin_token, mid, users[source_name]) or admin_token
    dst_tok = server_token_for(admin_token, mid, users[dest_name])
    if not dst_tok:
        die(f'could not get server access token for "{dest_name}" (is that home user shared on this server?)')
    print(f'source={source_name} dest={dest_name}')

    # source playlists with ordered items
    playlists = []
    for m in paged(server, '/playlists', src_tok):
        items = paged(server, m['key'], src_tok)
        playlists.append({'title': m['title'], 'type': m.get('playlistType', 'video'),
                          'ratingKeys': [it['ratingKey'] for it in items]})
    print(f'source has {len(playlists)} playlists')

    # what the destination can see (movie sections)
    secs = api(server, '/library/sections', dst_tok)[1]['MediaContainer']['Directory']
    visible = set()
    for s in secs:
        if s['type'] == 'movie':
            for it in paged(server, f'/library/sections/{s["key"]}/all', dst_tok):
                visible.add(it['ratingKey'])
    print(f'destination sees {len(visible)} movies')

    existing = {m['title']: m for m in paged(server, '/playlists', dst_tok)}

    created = skipped_exist = skipped_blocked = replaced = 0
    for p in playlists:
        if p['title'] in existing:
            if not args.replace:
                skipped_exist += 1
                print(f'  skip (exists): {p["title"]}')
                continue
            # delete the destination's same-titled playlist, then recreate below
            old = existing[p['title']]
            if args.dry_run:
                print(f'  would replace: {p["title"]} (delete ratingKey {old["ratingKey"]}, recreate {len(p["ratingKeys"])} items)')
                replaced += 1
                continue
            api(server, f'/playlists/{old["ratingKey"]}', dst_tok, method='DELETE', want_json=False)
            replaced += 1
            print(f'  deleted old: {p["title"]} (ratingKey {old["ratingKey"]})')
        rks = p['ratingKeys']
        blocked = [rk for rk in rks if rk not in visible]
        if blocked and not args.allow_partial:
            skipped_blocked += 1
            print(f'  skip (blocked {len(blocked)}/{len(rks)}): {p["title"]}')
            continue
        use = [rk for rk in rks if rk in visible]
        uri = f'server://{mid}/com.plexapp.plugins.library/library/metadata/{",".join(use)}'
        params = {'uri': uri, 'type': p['type'], 'title': p['title'], 'smart': 0}
        if args.dry_run:
            print(f'  would create: {p["title"]} ({len(use)} items)')
            continue
        st, body = api(server, '/playlists', dst_tok, method='POST', params=params)
        md = body['MediaContainer'].get('Metadata', [{}])[0]
        created += 1
        print(f'  created: {p["title"]} -> ratingKey {md.get("ratingKey")} ({md.get("leafCount")} items)')

    print(f'\nDONE: {created} created, {replaced} replaced, {skipped_exist} already existed, '
          f'{skipped_blocked} skipped (blocked items)' + (' [DRY RUN]' if args.dry_run else ''))


if __name__ == '__main__':
    main()
