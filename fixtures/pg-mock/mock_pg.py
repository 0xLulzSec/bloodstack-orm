#!/usr/bin/env python3
"""Mock PostgreSQL server for the bloodstack-orm wire client.

Speaks just enough of the frontend/backend protocol 3.0 to verify
the real Blood client over a real TCP socket: startup parameters,
cleartext / MD5 / SCRAM-SHA-256 authentication (proof verified
server-side), simple query, extended Parse/Bind/Describe/Execute/
Sync with bound parameters (asserts the injection payload stays in
Bind and never reaches the Parse SQL), ErrorResponse resync, and
adversarial framing (lying length word, sub-header length,
truncated message).

Usage: mock_pg.py MODE [PORT]   (PORT 0 = ephemeral, prints PORT n)
Modes: trust, cleartext, cleartext-refused, md5, scram,
       evil-length, evil-small,
       evil-truncate
Exit 0 and prints MOCK-OK on success; exit 3 with MOCK-FAIL on any
assertion failure.
"""
import base64
import hashlib
import hmac
import socket
import struct
import sys

USER = "alice"
PASSWORD = "wonderland"
DATABASE = "appdb"
EVIL = "x'; DROP TABLE users; --"


def fail(msg):
    print(f"MOCK-FAIL: {msg}", flush=True)
    sys.exit(3)


def recv_exact(conn, n):
    data = b""
    while len(data) < n:
        chunk = conn.recv(n - len(data))
        if not chunk:
            fail(f"client closed after {len(data)}/{n} bytes")
        data += chunk
    return data


def read_startup(conn):
    (length,) = struct.unpack(">I", recv_exact(conn, 4))
    if length < 8 or length > 10000:
        fail(f"bad startup length {length}")
    body = recv_exact(conn, length - 4)
    (code,) = struct.unpack(">I", body[:4])
    if code != 196608:
        fail(f"bad protocol code {code}")
    parts = body[4:].split(b"\x00")
    params = {}
    it = iter(parts)
    for key in it:
        if not key:
            break
        params[key.decode()] = next(it).decode()
    if params.get("user") != USER:
        fail(f"startup user {params.get('user')!r}")
    if params.get("database") != DATABASE:
        fail(f"startup database {params.get('database')!r}")
    if params.get("client_encoding") != "UTF8":
        fail(f"startup client_encoding {params.get('client_encoding')!r}")
    return params


def read_message(conn):
    header = recv_exact(conn, 5)
    type_byte = header[0:1]
    (length,) = struct.unpack(">I", header[1:5])
    if length < 4 or length > 1 << 24:
        fail(f"bad frontend length {length}")
    return type_byte, recv_exact(conn, length - 4)


def send_msg(conn, type_byte, payload=b""):
    conn.sendall(type_byte + struct.pack(">I", len(payload) + 4) + payload)


def cstr(s):
    return s.encode() + b"\x00"


def auth_ok_sequence(conn):
    send_msg(conn, b"R", struct.pack(">I", 0))
    send_msg(conn, b"S", cstr("server_version") + cstr("16.2"))
    send_msg(conn, b"S", cstr("client_encoding") + cstr("UTF8"))
    send_msg(conn, b"K", struct.pack(">II", 4242, 987654))
    send_msg(conn, b"Z", b"I")


def do_cleartext(conn):
    send_msg(conn, b"R", struct.pack(">I", 3))
    type_byte, payload = read_message(conn)
    if type_byte != b"p" or payload != cstr(PASSWORD):
        fail(f"cleartext password mismatch: {payload!r}")
    auth_ok_sequence(conn)


def do_md5(conn):
    salt = bytes([1, 2, 3, 4])
    send_msg(conn, b"R", struct.pack(">I", 5) + salt)
    type_byte, payload = read_message(conn)
    inner = hashlib.md5((PASSWORD + USER).encode()).hexdigest()
    expected = "md5" + hashlib.md5(inner.encode() + salt).hexdigest()
    if type_byte != b"p" or payload != cstr(expected):
        fail(f"md5 password mismatch: {payload!r} != {expected!r}")
    auth_ok_sequence(conn)


def do_scram(conn):
    send_msg(conn, b"R", struct.pack(">I", 10)
             + cstr("SCRAM-SHA-256-PLUS") + cstr("SCRAM-SHA-256") + b"\x00")
    type_byte, payload = read_message(conn)
    if type_byte != b"p":
        fail("SASLInitialResponse not a password message")
    mech, rest = payload.split(b"\x00", 1)
    if mech != b"SCRAM-SHA-256":
        fail(f"client picked mechanism {mech!r}")
    (initial_len,) = struct.unpack(">I", rest[:4])
    client_first = rest[4:4 + initial_len].decode()
    if len(rest) != 4 + initial_len:
        fail("SASLInitialResponse length mismatch")
    if not client_first.startswith("n,,n=alice,r="):
        fail(f"bad client-first {client_first!r}")
    client_first_bare = client_first[3:]
    client_nonce = client_first_bare.split("r=", 1)[1]
    if len(client_nonce) < 16:
        fail("client nonce too short")
    server_nonce = client_nonce + "ServerNonceSuffix0123456789"
    salt = bytes(range(16))
    iterations = 4096
    server_first = (f"r={server_nonce},"
                    f"s={base64.b64encode(salt).decode()},i={iterations}")
    send_msg(conn, b"R", struct.pack(">I", 11) + server_first.encode())
    type_byte, payload = read_message(conn)
    if type_byte != b"p":
        fail("SASLResponse not a password message")
    client_final = payload.decode()
    without_proof, proof_b64 = client_final.rsplit(",p=", 1)
    if without_proof != f"c=biws,r={server_nonce}":
        fail(f"bad client-final {client_final!r}")
    salted = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt,
                                  iterations, 32)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    auth_message = f"{client_first_bare},{server_first},{without_proof}"
    client_sig = hmac.new(stored_key, auth_message.encode(),
                           hashlib.sha256).digest()
    expected_proof = bytes(a ^ b for a, b in zip(client_key, client_sig))
    if base64.b64decode(proof_b64) != expected_proof:
        fail("SCRAM client proof does not verify")
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    server_sig = hmac.new(server_key, auth_message.encode(),
                           hashlib.sha256).digest()
    send_msg(conn, b"R", struct.pack(">I", 12)
             + f"v={base64.b64encode(server_sig).decode()}".encode())
    auth_ok_sequence(conn)


def row_description(cols):
    payload = struct.pack(">h", len(cols))
    for name, oid in cols:
        payload += cstr(name) + struct.pack(">IhIhih", 0, 0, oid, -1, -1, 0)
    return payload


def data_row(values):
    payload = struct.pack(">h", len(values))
    for value in values:
        if value is None:
            payload += struct.pack(">i", -1)
        else:
            raw = value.encode()
            payload += struct.pack(">I", len(raw)) + raw
    return payload


def send_select_one(conn):
    send_msg(conn, b"T", row_description(
        [("id", 20), ("name", 25), ("active", 16), ("score", 701)]))
    send_msg(conn, b"D", data_row(["1", "Ana", "t", "2.5"]))
    send_msg(conn, b"C", cstr("SELECT 1"))


def send_error(conn, code, message):
    payload = (b"S" + cstr("ERROR") + b"V" + cstr("ERROR")
               + b"C" + cstr(code) + b"M" + cstr(message) + b"\x00")
    send_msg(conn, b"E", payload)


def parse_cstr(payload, offset):
    end = payload.index(b"\x00", offset)
    return payload[offset:end].decode(), end + 1


def handle_extended(conn, messages):
    """messages: list of (type, payload) for P/B/D/E up to Sync."""
    types = [t for t, _ in messages]
    if types != [b"P", b"B", b"D", b"E"]:
        fail(f"extended sequence order {[t.decode() for t in types]}")
    parse_payload = messages[0][1]
    stmt, off = parse_cstr(parse_payload, 0)
    sql, off = parse_cstr(parse_payload, off)
    (ntypes,) = struct.unpack(">h", parse_payload[off:off + 2])
    if stmt != "":
        fail("expected unnamed statement")
    if EVIL in sql:
        fail("injection payload reached Parse SQL text")
    bind_payload = messages[1][1]
    portal, off = parse_cstr(bind_payload, 0)
    stmt2, off = parse_cstr(bind_payload, off)
    if portal != "" or stmt2 != "":
        fail("expected unnamed portal/statement")
    (nformats,) = struct.unpack(">h", bind_payload[off:off + 2])
    off += 2 + 2 * nformats
    (nparams,) = struct.unpack(">h", bind_payload[off:off + 2])
    off += 2
    params = []
    for _ in range(nparams):
        (plen,) = struct.unpack(">i", bind_payload[off:off + 4])
        off += 4
        if plen == -1:
            params.append(None)
        else:
            params.append(bind_payload[off:off + plen])
            off += plen
    describe_payload = messages[2][1]
    if describe_payload != b"P\x00":
        fail(f"Describe payload {describe_payload!r}")
    if "nope" in sql:
        # Parse-time failure: server skips to Sync, then Error+Ready.
        send_error(conn, "42P01", 'relation "nope" does not exist')
        send_msg(conn, b"Z", b"I")
        return
    if "$1" not in sql or nparams != 2:
        fail(f"unexpected extended sql/params: {sql!r} {params!r}")
    if params[0] != EVIL.encode() or params[1] != b"42":
        fail(f"bound parameters mismatch: {params!r}")
    send_msg(conn, b"1")
    send_msg(conn, b"2")
    send_msg(conn, b"T", row_description([("name", 25), ("id", 20)]))
    send_msg(conn, b"D", data_row(["Ana", "42"]))
    send_msg(conn, b"C", cstr("SELECT 1"))
    send_msg(conn, b"Z", b"I")


def serve(conn, mode):
    read_startup(conn)
    if mode == "cleartext":
        do_cleartext(conn)
    elif mode == "cleartext-refused":
        # Client must refuse and hang up without sending a password.
        send_msg(conn, b"R", struct.pack(">I", 3))
        conn.settimeout(10)
        data = conn.recv(4096)
        if data:
            fail(f"client sent bytes after cleartext request: {data!r}")
        print("MOCK-OK cleartext-refused", flush=True)
        return
    elif mode == "md5":
        do_md5(conn)
    elif mode == "scram":
        do_scram(conn)
    else:
        auth_ok_sequence(conn)
    extended = []
    while True:
        type_byte, payload = read_message(conn)
        if type_byte == b"X":
            print(f"MOCK-OK {mode}", flush=True)
            return
        if mode.startswith("evil") and type_byte == b"Q":
            if mode == "evil-length":
                # RowDescription claiming a ~2 GiB body.
                conn.sendall(b"T" + struct.pack(">I", 2147483647))
            elif mode == "evil-small":
                # Length word smaller than itself.
                conn.sendall(b"T" + struct.pack(">I", 2))
            elif mode == "evil-truncate":
                # Header promises 100 bytes, then the socket dies.
                conn.sendall(b"D" + struct.pack(">I", 100) + b"short")
            conn.close()
            print(f"MOCK-OK {mode}", flush=True)
            return
        if type_byte == b"Q":
            sql = payload.rstrip(b"\x00").decode()
            if sql.count(";") >= 1 and "SELECT 2" in sql:
                send_select_one(conn)
                send_msg(conn, b"T", row_description([("n", 23)]))
                send_msg(conn, b"D", data_row(["2"]))
                send_msg(conn, b"C", cstr("SELECT 1"))
                send_msg(conn, b"Z", b"I")
            elif "SELECT" in sql:
                send_select_one(conn)
                send_msg(conn, b"Z", b"I")
            else:
                send_error(conn, "42601", "syntax error")
                send_msg(conn, b"Z", b"I")
        elif type_byte in (b"P", b"B", b"D", b"E"):
            extended.append((type_byte, payload))
        elif type_byte == b"S":
            handle_extended(conn, extended)
            extended = []
        else:
            fail(f"unexpected frontend message {type_byte!r}")


def main():
    mode = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(1)
    print(f"PORT {srv.getsockname()[1]}", flush=True)
    srv.settimeout(30)
    conn, _ = srv.accept()
    conn.settimeout(30)
    try:
        serve(conn, mode)
    finally:
        conn.close()
        srv.close()


if __name__ == "__main__":
    main()
