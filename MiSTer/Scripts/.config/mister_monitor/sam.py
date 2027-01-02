#!/usr/bin/env python3
# MiSTer Monitor — MiSTer-side server
# Copyright (C) 2025-2026 chipster6502
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public
# License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.

"""
Super Attract Mode (SAM): what it is doing, and commands for it.

Talks to samd, SAM's daemon, over its local socket: one line of JSON each way.
The 'sam' block of /status/snapshot and the POST /control/sam route follow the
contract of MiSTer Monitor for Echo Show by mrchrisster, SAM's author, so that
client and the displays read the same fields.

Nothing here runs a shell. Actions come from a fixed list, and a game path is
only ever compared, never executed or sent to SAM.
"""
import ipaddress
import json
import os
import re
import socket
import threading
import time

SOCKET = '/tmp/.SAM_tmp/samd.sock'
STATE_FILE = '/tmp/SAM_state'
M82_LIST = '/media/fat/Scripts/.MiSTer_SAM/SAM_Gamelists/m82_list.txt'
VIDEO_DIRS = ('/media/fat/video/', '/tmp/.SAM_tmp/SAMvideos/')

MAX_REQUEST = 4096
_STATUS_TIMEOUT = 1.5   # the status is asked on every snapshot
_STATUS_TTL = 1.0
_COMMAND_TIMEOUT = 5.0

# Action -> samd command. pause and resume both map to samd's toggle, sent only
# when its state differs from the one asked for.
_COMMANDS = {'next': 'next', 'prev': 'prev', 'play': 'play', 'ignore': 'ignore',
             'favorite': 'favorite', 'mute': 'mute', 'unmute': 'unmute',
             'pause': 'pause', 'resume': 'pause'}
_VOLUME = {'volume_down': 'down', 'volume_up': 'up'}
ACTIONS = tuple(_COMMANDS) + tuple(_VOLUME)

_MODES = {'m82': 'm82', 'roulette': 'roulette'}
_M82_KIOSK = 'm82 game selectable'

_lock = threading.Lock()          # guards the caches below
_cached = (0.0, None)             # (monotonic time, status)
_deadline = None                  # last next_game_at published
_done = {}                        # request_id -> (fingerprint, code, body)
_command_lock = threading.Lock()  # one command at a time


def _ask(cmd, timeout, **fields):
    """One request to samd. Raises OSError or ValueError when it is not there."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(SOCKET)
        s.sendall((json.dumps(dict(cmd=cmd, **fields)) + '\n').encode())
        buf = b''
        while not buf.endswith(b'\n'):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
            if len(buf) > 262144:
                raise ValueError('samd reply too large')
    finally:
        s.close()
    reply = json.loads(buf.decode('utf-8', 'replace'))
    if not isinstance(reply, dict):
        raise ValueError('samd reply is not an object')
    return reply


def _status(fresh=False):
    """samd's state, or None when samd is not running or does not answer."""
    global _cached
    now = time.monotonic()
    with _lock:
        if not fresh and now - _cached[0] < _STATUS_TTL:
            return _cached[1]
    data = None
    if os.path.exists(SOCKET):
        try:
            reply = _ask('status', _STATUS_TIMEOUT)
            if reply.get('ok') and isinstance(reply.get('data'), dict):
                data = reply['data']
        except (OSError, ValueError):
            data = None
    with _lock:
        _cached = (time.monotonic(), data)
    return data


def _target(data):
    """What a command must name to prove it is about the game on screen: its
    file, or its start time for the games SAM launches without one."""
    path = str(data.get('path') or '')
    if path:
        return path
    started = data.get('started')
    if isinstance(started, int) and started > 0:
        return 'samd:%d' % started
    return ''


def _is_commercial(data):
    return (data.get('playing') == 'commercial'
            or str(data.get('path') or '').startswith(VIDEO_DIRS)
            or str(data.get('system') or '').endswith(' commercial'))


def sam_commercial_system():
    """The system a TV commercial on screen advertises, as its core key
    ('SNES'), or '' when SAM is not playing one. SAM names its videos
    '<system>-<title>'."""
    data = _status()
    if not data or not data.get('active') or not _is_commercial(data):
        return ''
    name = os.path.basename(str(data.get('path') or ''))
    key, dash, _ = name.partition('-')
    if dash and re.match(r'^[A-Za-z0-9_]{1,24}$', key.strip()):
        return key.strip()
    system = str(data.get('system') or '')
    if system.endswith(' commercial'):
        system = system[:-len(' commercial')]
    return system


def sam_is_m82_menu(game):
    """True for the M82 menu ROM, which SAM shows between two games of the
    lineup: it is a screen of the kiosk, not a game."""
    return _M82_KIOSK in (game or '').lower()


def _game_timer():
    """Seconds SAM gives each game, from its state file; 0 when unknown."""
    try:
        with open(STATE_FILE, 'rb') as f:
            for line in f.read(4096).decode('utf-8', 'replace').split('\n'):
                key, _, value = line.strip().partition('=')
                if key == 'timer' and value.isdigit() and len(value) < 8:
                    return int(value)
    except OSError:
        pass
    return 0


def _m82_key(name):
    """'Legend of Zelda, The (USA) (Rev 1)' -> 'legendofzeldathe'."""
    return re.sub(r'[^a-z0-9]', '', re.sub(r'\s*[(\[].*$', '', name).lower())


def _m82_slot(slots, game):
    """The slot a game belongs to: the longest slot name its own name contains."""
    key, best, length = _m82_key(game), -1, 0
    for index, slot in enumerate(slots):
        wanted = _m82_key(slot)
        if wanted and wanted in key and len(wanted) > length:
            best, length = index, len(wanted)
    return best


def _m82(data):
    """The twelve-game lineup of M82 mode, and the slot playing or coming up."""
    try:
        with open(M82_LIST, 'r', encoding='utf-8', errors='replace') as f:
            slots = [l.strip() for l in f
                     if l.strip() and not l.lstrip().startswith('#')][:12]
    except OSError:
        slots = []
    game = str(data.get('game') or '')
    kiosk = sam_is_m82_menu(game)
    if kiosk:
        previous = _m82_slot(slots, str(data.get('prev_game') or ''))
        slot = (previous + 1) % len(slots) if slots and previous >= 0 else -1
    else:
        slot = _m82_slot(slots, game)
    return {'slots': slots, 'slot': slot, 'kiosk': kiosk}


def _steady(deadline):
    """Keeps the published deadline while the new one is within two seconds of
    it, so a countdown does not jump back and forth between polls."""
    global _deadline
    with _lock:
        if _deadline is not None and abs(_deadline - deadline) <= 2:
            return _deadline
        _deadline = deadline
        return deadline


def sam_block(fallback_active=False):
    """The 'sam' object of /status/snapshot. fallback_active is what the server
    itself believes, used when samd cannot be asked: SAM is then shown as
    running, with no countdown and no controls."""
    block = {'active': False, 'mode': 'off', 'gametimer': 0,
             'next_game_at': None, 'controls': [], 'paused': False}
    data = _status()
    if data is None:
        if fallback_active:
            block.update(active=True, mode='attract')
        return block
    if not data.get('active'):
        if isinstance(data.get('idle_in'), int) and data['idle_in'] >= 0:
            block['starts_in'] = data['idle_in']
        return block

    paused = bool(data.get('paused'))
    muted = bool(data.get('muted'))
    try:
        remaining = max(0, int(data.get('remaining') or 0))
    except (TypeError, ValueError):
        remaining = 0
    target = _target(data)
    mode = str(data.get('mode') or 'normal')
    block.update(active=True, mode=_MODES.get(mode, 'attract'), mode_name=mode,
                 paused=paused, muted=muted, target=target,
                 gametimer=_game_timer() or remaining)
    if target:
        # A commercial or the M82 menu is not a game to keep, ignore or save.
        screen = _is_commercial(data) or (mode == 'm82' and sam_is_m82_menu(
            str(data.get('game') or '')))
        block['controls'] = (['next', 'prev']
                             + ([] if screen else ['play', 'ignore', 'favorite'])
                             + ['resume' if paused else 'pause',
                                'unmute' if muted else 'mute'])
        volume = data.get('volume')
        if type(volume) is int and 0 <= volume <= 7:
            block['controls'] += ['volume_down', 'volume_up']
            block['volume'] = volume
    if mode == 'm82':
        block['m82'] = _m82(data)

    if _is_commercial(data):
        system = str(data.get('system') or '')
        if system.endswith(' commercial'):
            system = system[:-len(' commercial')]
        block['mode'] = 'video'
        block['commercial'] = {'title': str(data.get('game') or ''),
                               'system': system,
                               'path': str(data.get('path') or '')}
        length, started = data.get('length'), data.get('started')
        if (isinstance(length, (int, float)) and length > 0
                and isinstance(started, (int, float)) and started > 0):
            block['gametimer'] = int(length)
            block['next_game_at'] = int(started) + int(length)
            block['remaining_seconds'] = max(
                0, block['next_game_at'] - int(time.time()))
        else:
            block['gametimer'] = 0
        return block

    block['remaining_seconds'] = remaining
    if not paused:
        block['next_game_at'] = _steady(int(time.time()) + remaining)
    return block


def sam_owner():
    """The game SAM is showing: {'core', 'game', 'path'}, or None."""
    data = _status()
    if not data or not data.get('active'):
        return None
    return {'core': str(data.get('core') or ''),
            'game': str(data.get('game') or ''),
            'path': str(data.get('path') or '')}


def sam_allowed(address, origin):
    """Commands are taken from the local network only, and never from a web
    page: a browser sends an Origin header, the displays do not."""
    if origin:
        return False
    try:
        ip = ipaddress.ip_address(address.split('%')[0])
    except ValueError:
        return False
    if getattr(ip, 'ipv4_mapped', None):
        ip = ip.ipv4_mapped
    return ip.is_private or ip.is_loopback or ip.is_link_local


def _validate(request):
    if not isinstance(request, dict):
        raise ValueError('Expected a JSON object')
    action = request.get('action')
    if not isinstance(action, str) or action not in ACTIONS:
        raise ValueError('Unknown action')
    seq = request.get('expected_seq')
    if type(seq) is not int or seq < 0:
        raise ValueError('Invalid expected_seq')
    path = request.get('game_path')
    if (not isinstance(path, str) or not path or len(path.encode('utf-8')) > 2048
            or any(c in path for c in '\n\r\0')):
        raise ValueError('Invalid game_path')
    rid = request.get('request_id', '')
    if not isinstance(rid, str) or len(rid) > 64:
        raise ValueError('Invalid request_id')
    return action, seq, path, rid


def sam_command(request, seq):
    """Carries out one command. seq is the server's current generation.
    Returns (HTTP code, body)."""
    try:
        action, expected_seq, path, rid = _validate(request)
    except ValueError as e:
        return 400, {'ok': False, 'error': str(e)}
    mark = (action, expected_seq, path)

    with _command_lock:
        # A repeated request must not skip two games.
        if rid and rid in _done:
            old_mark, code, body = _done[rid]
            if old_mark != mark:
                return 409, {'ok': False,
                             'error': 'request_id already used for another command'}
            return code, body

        code, body = _run(action, expected_seq, path, seq)
        if rid and code != 503:
            if len(_done) >= 64:
                _done.pop(next(iter(_done)))
            _done[rid] = (mark, code, body)
        return code, body


def _run(action, expected_seq, path, seq):
    global _cached
    if expected_seq != seq:
        return 409, {'ok': False, 'error': 'The game on screen has changed'}
    data = _status(fresh=True)
    if data is None:
        return 503, {'ok': False, 'error': 'SAM is not reachable'}
    if not data.get('active'):
        return 409, {'ok': False, 'error': 'SAM is not active'}
    if _target(data) != path:
        return 409, {'ok': False, 'error': 'SAM has moved to another game'}

    fields = {}
    if action in _VOLUME:
        cmd, fields = 'volume', {'core': _VOLUME[action]}
    else:
        cmd = _COMMANDS[action]
        if action in ('pause', 'resume') and \
                (action == 'pause') == bool(data.get('paused')):
            return 200, {'ok': True}
        if action in ('mute', 'unmute') and \
                (action == 'mute') == bool(data.get('muted')):
            return 200, {'ok': True}
    try:
        reply = _ask(cmd, _COMMAND_TIMEOUT, **fields)
    except (OSError, ValueError):
        return 503, {'ok': False, 'error': 'SAM did not answer'}
    with _lock:
        _cached = (0.0, None)
    if not reply.get('ok'):
        return 409, {'ok': False,
                     'error': str(reply.get('error') or 'SAM refused the command')[:200]}
    body = {'ok': True}
    if isinstance(reply.get('data'), dict) and type(reply['data'].get('volume')) is int:
        body['volume'] = reply['data']['volume']
    return 200, body
