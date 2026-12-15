import re
from pathlib import Path

from .. import dredkit
base_dir = Path(__file__).parent.parent

ID = r"[a-zA-Z0-9_$]+"

# The game's ClientSocket wraps a wasm NetClient, which picks WebSocket or WebTransport internally.
# Every transport funnels through handleEvent(), so these hooks work for both.

# receive(): the only call site that passes a plain identifier (attach/detach/snapshot pass object literals).
regex_handle_message = re.compile(rf"this\.handleMessage\(({ID})\)", re.MULTILINE)
function_handle_message = lambda match: (
    f"let result = interstellar.patcher.handleMessage({match[1]});"
    f"if (result === false) return;this.handleMessage(result)"
)

# handleEvent(): case "open"
regex_socket_open = re.compile(r'case "open":\s*this\.handleConnect\(\);')
function_socket_open = lambda match: 'case "open": interstellar.patcher.socketopen(this);this.handleConnect();'

# handleEvent(): case "close" -> there is no event object, only a code, so synthesize one.
regex_socket_close = re.compile(rf'case "close":\s*this\.closed\(({ID}), ({ID})\.code\);')
function_socket_close = lambda match: (
    'case "close": interstellar.patcher.socketclose('
    f'{{code: {match[2]}.code, reason: "", wasClean: true}});this.closed({match[1]}, {match[2]}.code);'
)

regex_socket_send = re.compile(rf"send\(({ID})\) {{", re.MULTILINE)
function_socket_send = lambda match: f"send({match[1]})" + "{" + f"{match[1]} = interstellar.patcher.handleMessageSend({match[1]}); if ({match[1]} == null)" + "{ return; }; "


def _sub(regex, fn, js, name):
    js, count = regex.subn(fn, js)
    if count != 1:
        raise RuntimeError(f"patch_clientsocket: hook '{name}' matched {count} times (expected 1)")
    return js


def patch(path):
    file = base_dir / path / f"js/{dredkit.client_socket}.js"
    with open(file, "r", encoding="utf-8") as js_file:
        js = js_file.read()

    js = _sub(regex_handle_message, function_handle_message, js, "handleMessage")
    js = _sub(regex_socket_open, function_socket_open, js, "open")
    js = _sub(regex_socket_close, function_socket_close, js, "close")
    js = _sub(regex_socket_send, function_socket_send, js, "send")

    with open(file, "w", encoding="utf-8") as js_file:
        js_file.write(dredkit.prettify_js(js))
