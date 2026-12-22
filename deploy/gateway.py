"""Forward connections only from devices with the same Tailscale owner as this host."""
import asyncio
import ipaddress
import json
import os
import subprocess
from pathlib import Path

SOCKET = Path.home() / ".local/state/fitlog/socket/web.sock"


def tailscale(*args):
    return json.loads(subprocess.check_output(["/usr/bin/tailscale", *args], timeout=5))


def allowed(ip, owner):
    node = tailscale("whois", "--json", ip)["Node"]
    return (owner and node["User"] == owner and not node.get("Tags")
            and f"{ip}/32" in node["Addresses"])


async def pipe(src, dst):
    while data := await asyncio.wait_for(src.read(65536), 180):
        dst.write(data)
        await dst.drain()
    dst.write_eof()


async def connect(reader, writer, owner):
    upstream = None
    try:
        ip = writer.get_extra_info("peername")[0]
        if not await asyncio.to_thread(allowed, ip, owner):
            return
        backend, upstream = await asyncio.open_unix_connection(SOCKET)
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(pipe(reader, upstream))
            tasks.create_task(pipe(backend, writer))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, ExceptionGroup):
        pass
    finally:
        writer.close()
        if upstream:
            upstream.close()


async def main():
    me = tailscale("status", "--json")["Self"]
    ip = str(ipaddress.IPv4Address(os.environ["FITLOG_IP"]))
    if ip not in me["TailscaleIPs"] or not me.get("UserID") or me.get("Tags"):
        raise RuntimeError("Expected an owned Tailscale address")
    server = await asyncio.start_server(lambda r, w: connect(r, w, me["UserID"]), ip, 8091)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
