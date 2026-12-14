"""Pilote Chrome headless (protocole DevTools) : captures d'écran de l'app et export PDF de la présentation."""
import asyncio, base64, json, subprocess, sys, time, urllib.request
import websockets

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PORT = 9333


class Tab:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def call(self, method, **params):
        self.n += 1
        mid = self.n
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})

    async def goto(self, url, wait=2.5):
        await self.call("Page.navigate", url=url)
        await asyncio.sleep(wait)


async def ouvrir(width, height, scale):
    proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}", "--no-first-run",
                             "--user-data-dir=/tmp/sigu-cdp-profile", "--hide-scrollbars", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            pages = json.load(urllib.request.urlopen(f"http://localhost:{PORT}/json"))
            ws_url = next(p["webSocketDebuggerUrl"] for p in pages if p["type"] == "page")
            break
        except Exception:
            time.sleep(0.2)
    ws = await websockets.connect(ws_url, max_size=200_000_000)
    tab = Tab(ws)
    await tab.call("Page.enable")
    await tab.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=scale, mobile=False)
    await tab.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "light"}])
    return proc, ws, tab


async def captures(base, token_json, dossier, pages):
    proc, ws, tab = await ouvrir(1440, 900, 2)
    try:
        await tab.goto(base + "/login", 1.5)
        await tab.call("Runtime.evaluate", expression=f"localStorage.setItem('sigu_session', {json.dumps(token_json)})")
        for nom, chemin, js in pages:
            await tab.goto(base + chemin, 3)
            if js:
                await tab.call("Runtime.evaluate", expression=js, awaitPromise=True)
                await asyncio.sleep(1.5)
            r = await tab.call("Page.captureScreenshot", format="png")
            open(f"{dossier}/{nom}.png", "wb").write(base64.b64decode(r["data"]))
            print("capture", nom)
    finally:
        await ws.close(); proc.terminate()


async def pdf(html, sortie):
    proc, ws, tab = await ouvrir(1280, 720, 1)
    try:
        await tab.goto("file://" + html, 3)
        r = await tab.call("Page.printToPDF", printBackground=True, preferCSSPageSize=True,
                           marginTop=0, marginBottom=0, marginLeft=0, marginRight=0)
        open(sortie, "wb").write(base64.b64decode(r["data"]))
        print("PDF écrit", sortie)
    finally:
        await ws.close(); proc.terminate()


if __name__ == "__main__":
    if sys.argv[1] == "pdf":
        asyncio.run(pdf(sys.argv[2], sys.argv[3]))
