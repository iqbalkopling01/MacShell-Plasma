"""Bounded canonical DBusMenu client. Uses the existing bridge's GLib loop."""
import re
import secrets
import time
from bridge_core import ProtocolError

INTERFACE = 'com.canonical.dbusmenu'
PROPERTIES = ['label', 'enabled', 'visible', 'type', 'children-display', 'toggle-type', 'toggle-state', 'shortcut']

def decode_layout(layout):
    budget = [256]
    seen = set()
    def visit(node, depth):
        budget[0] -= 1
        if budget[0] < 0 or depth > 2 or len(node) != 3:
            raise ProtocolError('Application menu exceeds its layout budget')
        ident, props, children = node
        ident = int(ident)
        if ident in seen:
            raise ProtocolError('Duplicate application menu item')
        seen.add(ident)
        label = str(props.get('label', ''))[:512]
        # DBusMenu uses underscore mnemonics; doubled underscores are literal.
        label = re.sub(r'_(.)', r'\1', label.replace('__', '\x00')).replace('\x00', '_')
        shortcut = props.get('shortcut', [])
        shortcut = '+'.join(str(key)[:24] for key in shortcut[0][:5]) if shortcut and isinstance(shortcut[0], (list, tuple)) else ''
        return {'id': ident, 'label': label, 'enabled': bool(props.get('enabled', True)),
                'visible': bool(props.get('visible', True)), 'separator': props.get('type') == 'separator',
                'submenu': props.get('children-display') == 'submenu' or bool(children),
                'checked': int(props.get('toggle-state', 0)) == 1, 'shortcut': shortcut,
                'children': [visit(child, depth + 1) for child in children]}
    return visit(layout, 0)

class AppMenu:
    def __init__(self, app):
        self.app = app
        self.session = None
        self.matches = []
        self.revision = 0

    def invalidate(self, *args):
        self.revision += 1
        with self.app.condition:
            self.app.state = {**self.app.state, 'appMenuRevision': self.revision,
                              'sequence': self.app.state['sequence'] + 1}
            self.app.condition.notify_all()

    def owner(self, name):
        return str(self.app.bus.call_blocking("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner", "s", (name,), timeout=1))

    def current(self, session):
        state = self.app.state
        if self.app.screen_locked or not state.get('ready') or state.get('activeWindowId') != session['windowId']:
            raise ProtocolError('Application menu window is no longer active')
        if self.owner(session['service']) != session['owner']:
            raise ProtocolError('Application menu owner changed')

    def request(self, pending):
        cmd = pending.command
        deadline = time.monotonic() + 6
        def fail(error):
            pending.finish({'ok': False, 'error': str(error)[:512]})
        try:
            if set(cmd) - {'action', 'windowId', 'service', 'path', 'token', 'id'}:
                raise ProtocolError('Unexpected application menu field')
            action = cmd.get('action')
            if action == 'bind':
                service, path = cmd.get('service', ''), cmd.get('path', '')
                if not isinstance(service, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,255}', service) or not isinstance(path, str) or not re.fullmatch(r'/(?:[A-Za-z0-9_]+/?)*', path) or len(path) > 1024:
                    raise ProtocolError('Application does not export a supported menu')
                session = {'windowId': cmd.get('windowId'), 'service': service, 'path': path,
                           'owner': self.owner(service), 'token': secrets.token_hex(16), 'items': {}}
                self.current(session)
                for match in self.matches: match.remove()
                self.matches = [self.app.bus.add_signal_receiver(self.invalidate, signal_name=name,
                                dbus_interface=INTERFACE, bus_name=session['owner'], path=path)
                                for name in ('LayoutUpdated', 'ItemsPropertiesUpdated')]
                self.matches.append(self.app.bus.add_signal_receiver(self.invalidate, signal_name='NameOwnerChanged',
                                    dbus_interface='org.freedesktop.DBus', arg0=service))
                self.session = session
                ident = 0
            else:
                session = self.session
                if not session or cmd.get('token') != session['token']:
                    raise ProtocolError('Application menu session expired')
                self.current(session)
                ident = cmd.get('id')
                if type(ident) is not int or ident not in session['items']:
                    raise ProtocolError('Unknown application menu item')
                item = session['items'][ident]
                if not item['enabled'] or not item['visible'] or item['separator']:
                    raise ProtocolError('Application menu item is disabled')
            def call(method, signature, args, reply):
                if self.session is not session: raise ProtocolError("Application menu session expired")
                self.current(session)
                if time.monotonic() >= deadline: raise ProtocolError("Application menu request expired")
                self.app.bus.call_async(session['owner'], session['path'], INTERFACE, method, signature, args,
                                        reply_handler=reply, error_handler=fail, timeout=2)
            def result(revision, layout):
                try:
                    self.current(session)
                    if self.session is not session: raise ProtocolError('Application menu session expired')
                    tree = decode_layout(layout)
                    def cache(node):
                        if len(session['items']) >= 2048 and node['id'] not in session['items']: raise ProtocolError('Application menu session item budget exceeded')
                        session['items'][node['id']] = node
                        for child in node['children']: cache(child)
                    cache(tree)
                    pending.finish({'ok': True, 'token': session['token'], 'windowId': session['windowId'], 'menu': tree})
                except Exception as error: fail(error)
            def layout(*unused):
                try: call('GetLayout', 'iias', (ident, 1, PROPERTIES), result)
                except Exception as error: fail(error)
            if action in ('bind', 'open'):
                call('AboutToShow', 'i', (ident,), layout)
            elif action == 'refresh':
                layout()
            elif action == 'click':
                if session['items'][ident]['submenu']: raise ProtocolError('Open submenus before choosing an action')
                # Refresh enabled/visible state immediately before Event, not only at menu-open time.
                def verify(props):
                    try:
                        self.current(session)
                        if not bool(props.get('enabled', True)) or not bool(props.get('visible', True)):
                            raise ProtocolError('Application menu item is no longer enabled')
                        call('Event', 'isvu', (ident, 'clicked', self.app.dbus.Int32(0), self.app.dbus.UInt32(0)),
                             lambda: pending.finish({'ok': True}))
                    except Exception as error: fail(error)
                call('GetGroupProperties', 'aias', ([ident], ['enabled', 'visible']),
                     lambda rows: verify(rows[0][1]) if len(rows) == 1 and int(rows[0][0]) == ident else fail('Menu item disappeared'))
            else: raise ProtocolError('Unknown application menu operation')
        except Exception as error: fail(error)
        return False
