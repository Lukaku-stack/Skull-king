"""Mete bots que juegan solos en un servidor ya arrancado en el puerto 3011 (para pruebas visuales).
Uso:  py tests/bots.py [numero_de_bots]
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_e2e as t  # noqa: E402


async def main(n):
    bots = []
    for i in range(n):
        b = t.Client(["Barbarroja", "Anne Bonny", "Calico Jack"][i % 3] + ("" if i < 3 else str(i)))
        await b.connect()
        await b.join()
        b.autoplay = True
        bots.append(b)
    print(f"{n} bots unidos y esperando partida", flush=True)
    await asyncio.sleep(3600)


asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 2))
