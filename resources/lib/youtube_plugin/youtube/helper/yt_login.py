# -*- coding: utf-8 -*-
"""

    Copyright (C) 2014-2016 bromix (plugin.video.youtube)
    Copyright (C) 2016-2025 plugin.video.youtube

    SPDX-License-Identifier: GPL-2.0-only
    See LICENSES/GPL-2.0-only for more information.
"""

from __future__ import absolute_import, division, unicode_literals

from json import dumps as json_dumps
from secrets import token_hex
from time import time
from timeit import default_timer

from ..youtube_exceptions import LoginException
from ...kodion import logging
from ...kodion.compatibility import urlsplit, urlunsplit
from ...kodion.constants import PATHS, SERVER_WAKEUP, SIGN_IN_CODES
from ...kodion.network import httpd_status


SIGN_IN = 'in'
SIGN_OUT = 'out'


def _do_logout(provider, context, client=None, confirmed=None, **kwargs):
    if confirmed is None:
        confirmed = context.pop_param('confirmed', False)
    if not confirmed and not context.get_ui().on_yes_no_input(
            context.localize('sign.out'),
            context.localize('are_you_sure')
    ):
        return False

    if not client:
        client = provider.get_client(context)

    access_manager = context.get_access_manager()
    addon_id = context.get_param('addon_id', None)

    success = True
    refresh_tokens, num_refresh_tokens = access_manager.get_refresh_tokens()
    if num_refresh_tokens:
        for refresh_token in frozenset(refresh_tokens):
            try:
                if refresh_token:
                    client.revoke(refresh_token)
            except LoginException:
                success = False

    provider.reset_client(context=context, **kwargs)
    access_manager.update_access_token(
        addon_id, access_token='', expiry=-1, refresh_token='',
    )
    return success


def _request_codes(client, context, token_idx, token_type):
    json_data = client.request_device_and_user_code(token_idx)
    if not json_data:
        return None

    localize = context.localize
    ui = context.get_ui()

    interval = int(json_data.get('interval', 5))
    if interval > 60:
        interval = 5
    user_code = json_data['user_code']
    verification_url = (json_data.get('verification_url')
                        or 'https://www.youtube.com/activate')
    if verification_url.startswith('https://www.'):
        display_url = verification_url[12:]
    elif verification_url.startswith('https://'):
        display_url = verification_url[8:]
    else:
        display_url = verification_url

    return {
        'token_idx': token_idx,
        'device_code': json_data['device_code'],
        'interval': interval,
        'expires_in': int(json_data.get('expires_in', 10 * 60)),
        'next_poll': 0,
        'title': {
            'tv': 'YouTube TV',
            'user': localize('sign.client.user'),
            'vr': 'YouTube VR',
            'dev': localize('sign.client.dev'),
        }.get(token_type, token_type),
        # Code is pre-filled by the verification page where supported. Where
        # it is rejected ("codes do not match"), the page still shows the code
        # so it can be copied into the form that follows.
        'qr': ''.join((
            verification_url,
            '&' if '?' in verification_url else '?',
            'user_code=',
            user_code,
        )),
        'user_code': user_code,
        'lines': (
            display_url,
            ui.bold(user_code),
        ),
    }


def _sign_in_page_urls(context, token):
    """
    URLs of the sign-in page served by the addon's HTTP server, as a tuple of
    the URL for a web browser on this device, and the URL for other devices
    on the local network. Either is None if the page cannot be reached.
    """
    if not context.ipc_exec(SERVER_WAKEUP, timeout=5, payload={'force': True}):
        return None, None
    url = httpd_status(context, path=PATHS.SIGN_IN, query='t=' + token)
    if not url:
        return None, None

    parts = urlsplit(url)
    host = parts.hostname
    if not host or host in {'localhost', '::1'} or host.startswith('127.'):
        logging.info('Sign-in page not available to other devices'
                     ' - HTTP server only listening on {host!r}', host=host)
        return url, None

    # Browsers treat loopback addresses as secure, allowing the page to copy
    # codes to the clipboard, so use them on this device where possible
    listen_address = context.get_settings().httpd_listen()
    if listen_address == '0.0.0.0':
        local_url = urlunsplit(parts._replace(
            netloc='127.0.0.1:%d' % parts.port
        ))
    elif listen_address == '::':
        local_url = urlunsplit(parts._replace(
            netloc='[::1]:%d' % parts.port
        ))
    else:
        local_url = url
    return local_url, url


def _poll_access_tokens(context, client, pending, new_tokens):
    localize = context.localize
    ui = context.get_ui()

    # Codes are shared with the HTTP server, running in the service, so that
    # a single page, in a web browser on this or another device, can link to
    # every sign-in page in turn
    token = token_hex(8)
    shared = {
        'token': token,
        'entries': [{
            'title': entry['title'],
            'code': entry['user_code'],
            'url': entry['qr'],
            'status': 'pending',
        } for entry in pending],
    }
    ui.set_property(SIGN_IN_CODES, json_dumps(shared),
                    log_redact='REDACTED')
    local_url, remote_url = _sign_in_page_urls(context, token)

    browser_opened = False
    if local_url and ui.on_yes_no_input(
            localize('sign.in'),
            localize('sign.browser.confirm'),
            nolabel=localize('sign.browser.no'),
            yeslabel=localize('sign.browser.yes'),
    ):
        browser_opened = ui.open_in_browser(local_url)
        if not browser_opened:
            ui.show_notification(localize('sign.browser.failed'))

    if browser_opened:
        message = localize('sign.qr.browser_text')
    elif remote_url:
        message = localize('sign.qr.page_text')
    else:
        message = localize('sign.qr.text')
    if remote_url:
        dialog_options = {
            'message': message,
            'qr': remote_url,
            'qr_lines': (urlsplit(remote_url).netloc,),
        }
    else:
        dialog_options = {
            'message': message,
        }

    try:
        with ui.create_qr_code_dialog(
                heading=localize('sign.in'),
                entries=pending,
                **dialog_options
        ) as dialog:
            _wait_for_approval(context, client, pending, new_tokens,
                               dialog, shared, keep_alive=bool(local_url))
    finally:
        if all(entry['status'] == 'approved' for entry in shared['entries']):
            # Keep the final state for a while, so that the sign-in page can
            # show the last approval before it stops checking for updates
            shared['expires'] = time() + 30
            ui.set_property(SIGN_IN_CODES, json_dumps(shared),
                            log_redact='REDACTED')
        else:
            ui.clear_property(SIGN_IN_CODES)


def _wait_for_approval(context,
                       client,
                       pending,
                       new_tokens,
                       dialog,
                       shared,
                       keep_alive=False):
    localize = context.localize
    ui = context.get_ui()

    approved = ui.color('lime', localize('sign.status.approved'))
    deadline = default_timer() + min(entry['expires_in'] for entry in pending)

    def set_status(entry_idx, status, label):
        dialog.set_status(entry_idx, label)
        shared['entries'][entry_idx]['status'] = status
        ui.set_property(SIGN_IN_CODES, json_dumps(shared),
                    log_redact='REDACTED')

    waiting = localize('sign.status.waiting')
    for entry_idx in range(len(pending)):
        dialog.set_status(entry_idx, waiting)

    # Stop the HTTP server from shutting down when Kodi is idle
    keep_alive_interval = 60
    next_keep_alive = default_timer() + keep_alive_interval

    remaining_entries = len(pending)
    while remaining_entries and not dialog.is_aborted():
        now = default_timer()
        remaining = deadline - now
        if remaining <= 0:
            break
        dialog.set_footer(localize(
            'sign.expires_in',
            '%d:%02d' % divmod(int(remaining), 60),
        ))

        if keep_alive and now >= next_keep_alive:
            next_keep_alive = now + keep_alive_interval
            context.ipc_exec(SERVER_WAKEUP)

        for entry_idx, entry in enumerate(pending):
            if entry['next_poll'] is None or entry['next_poll'] > now:
                continue

            json_data = client.request_access_token(
                entry['token_idx'], entry['device_code']
            )
            logging.debug('Requesting access token: {data!p}',
                          data=json_data)
            entry['next_poll'] = now + entry['interval']

            if json_data and 'error' not in json_data:
                access_token = json_data.get('access_token', '')
                refresh_token = json_data.get('refresh_token', '')
                if not access_token and not refresh_token:
                    expiry = 0
                else:
                    expiry = int(json_data.get('expires_in', 3600))
                new_tokens[entry['token_idx']] = (
                    access_token, expiry, refresh_token
                )
                set_status(entry_idx, 'approved', approved)
            elif not json_data:
                set_status(entry_idx, 'failed', ui.color('red', '-'))
            elif json_data['error'] == 'slow_down':
                entry['interval'] += 5
                entry['next_poll'] = now + entry['interval']
                continue
            elif json_data['error'] != 'authorization_pending':
                message = json_data['error']
                title = '%s: %s' % (context.get_name(), message)
                ui.show_notification(message, title)
                logging.error_trace('Access token request error - %s',
                                    message)
                set_status(entry_idx, 'failed', ui.color('red', message))
            else:
                continue

            entry['next_poll'] = None
            remaining_entries -= 1

        if context.sleep(1):
            break


def _do_login(provider, context, client=None, **kwargs):
    if not client:
        client = provider.get_client(context)

    access_manager = context.get_access_manager()
    addon_id = context.get_param('addon_id', None)
    localize = context.localize
    function_cache = context.get_function_cache()
    ui = context.get_ui()

    (
        access_tokens,
        num_access_tokens,
        expiry_timestamp,
    ) = access_manager.get_access_tokens()
    (
        refresh_tokens,
        num_refresh_tokens,
    ) = access_manager.get_refresh_tokens()
    token_types = ('tv', 'user', 'vr', 'dev')
    # Expiry of new tokens is the remaining lifetime rather than a timestamp
    remaining = max(1, expiry_timestamp - int(time()))
    new_tokens = [('', 0, '')] * len(token_types)
    pending = []

    try:
        for token_idx, token_type in enumerate(token_types):
            try:
                access_token = access_tokens[token_idx]
                refresh_token = refresh_tokens[token_idx]
                if access_token and refresh_token:
                    new_tokens[token_idx] = (
                        access_token, remaining, refresh_token
                    )
                    continue
            except IndexError:
                pass

            if not function_cache.run(
                    client.internet_available,
                    function_cache.ONE_MINUTE * 5,
                    _refresh=True,
            ):
                return False

            entry = _request_codes(client, context, token_idx, token_type)
            if entry:
                pending.append(entry)

        # Show all codes at once and wait for them to be approved in any order
        if pending:
            _poll_access_tokens(context, client, pending, new_tokens)
    except LoginException:
        ui.on_ok(context.get_name(), localize('sign.multi.failed'))
        _do_logout(provider, context, client=client, confirmed=True)
        return False

    for token_type, new_token in zip(token_types, new_tokens):
        logging.debug(('YouTube Login:',
                       'Type:          {token!r}',
                       'Access token:  {has_access_token!r}',
                       'Expires:       {expiry!r}',
                       'Refresh token: {has_refresh_token!r}'),
                      token=token_type,
                      has_access_token=bool(new_token[0]),
                      expiry=new_token[1],
                      has_refresh_token=bool(new_token[2]))

    provider.reset_client(
        context=context,
        access_tokens={
            token_type: new_token[0]
            for token_type, new_token in zip(token_types, new_tokens)
        },
        **kwargs
    )
    access_manager.update_access_token(addon_id, *zip(*new_tokens))
    return True


def process(mode, provider, context, client=None, refresh=True, **kwargs):
    if mode == SIGN_OUT:
        signed_out = _do_logout(
            provider,
            context,
            client=client,
            **kwargs
        )
        return signed_out, {provider.FORCE_REFRESH: refresh}

    if mode == SIGN_IN:
        signed_in = _do_login(
            provider,
            context,
            client=client,
            **kwargs
        )
        return signed_in, {provider.FORCE_REFRESH: refresh and signed_in}

    return None, None
