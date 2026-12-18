"""Exercise the offline HTML through a dedicated Firefox Marionette session."""

import argparse
import base64
import json
import socket
import time
from pathlib import Path


class Browser:
    def __init__(self, port):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=120)
        self.reader = self.socket.makefile("rb")
        self.read()
        self.request("NewSession")

    def read(self):
        size = b""
        while (byte := self.reader.read(1)) != b":":
            if not byte:
                raise EOFError
            size += byte
        return json.loads(self.reader.read(int(size)))

    def request(self, method, **args):
        msg = json.dumps([0, 1, "WebDriver:" + method, args]).encode()
        self.socket.sendall(str(len(msg)).encode() + b":" + msg)
        _, _, error, result = self.read()
        if error:
            raise RuntimeError(str(error)[:800])
        return result

    def js(self, code):
        return self.request("ExecuteScript", script=code, args=[], newSandbox=False)["value"]

    def shot(self, file):
        Path(file + ".png").write_bytes(
            base64.b64decode(self.request("TakeScreenshot", full=True)["value"])
        )

    def ready(self, key):
        start = time.monotonic()
        while self.js("return document.body.dataset.ready") != "1":
            if time.monotonic() - start > 45:
                raise RuntimeError(self.js("return document.getElementById('cover').textContent"))
            time.sleep(0.1)
        assert self.js("return document.body.dataset.scene") == key
        assert self.js("return document.documentElement.scrollWidth<=innerWidth+1")
        print(key, round(time.monotonic() - start, 2), self.text("frame"), self.text("mode"), flush=True)

    def click(self, id):
        self.js(f'document.getElementById("{id}").click()')

    def select(self, attr, value):
        self.js(f'document.querySelector("[data-{attr}={value}]").click()')

    def text(self, id):
        return self.js(f'return document.getElementById("{id}").textContent')

    def set(self, id, value, event="input"):
        self.js(
            f'const e=document.getElementById("{id}");e.value="{value}";e.dispatchEvent(new Event("{event}"))'
        )

    def upload(self, preset):
        self.js(
            """
        const transfer=new DataTransfer();
        transfer.items.add(new File([JSON.stringify("""
            + json.dumps(preset)
            + """)],"settings.json",{type:"application/json"}));
        const el=document.getElementById("file");el.files=transfer.files;el.dispatchEvent(new Event("change"))
        """
        )
        time.sleep(0.3)

    def save(self):
        # Intercept only this test page's temporary JSON blob.
        return self.js("""
        const w=document.defaultView;
        const original=w.URL.createObjectURL,click=w.HTMLAnchorElement.prototype.click;
        try{
           let value;
           w.URL.createObjectURL=b=>{value=b;return 'blob:test'};
           w.HTMLAnchorElement.prototype.click=()=>{};
           document.getElementById('save').click();
           return value.text().then(JSON.parse)
        }finally{w.URL.createObjectURL=original;w.HTMLAnchorElement.prototype.click=click}
        """)


def exercise(browser, options):
    b = browser
    b.request("SetWindowRect", width=1440, height=980)
    b.request("Navigate", url=options.file.resolve().as_uri())
    b.ready("S-tee")
    for item, frame in (("tee", 150), ("skirt", 204)):
        if item == "skirt":
            b.select("body", "S")
            b.ready("S-tee")
            b.select("item", item)
            b.ready("S-skirt")
        b.click("rewind")
        assert b.text("frame").startswith("Кадр 0 ")
        b.set("seek", frame)
        current = b.save()
        for key in options.bodies:
            if key != "S":
                b.select("body", key)
                b.ready(key + "-" + item)
            assert b.text("frame").startswith("Кадр " + str(frame) + " ")
            assert b.js('return document.getElementById("fabricPanel").hidden') is False
            stats = json.loads((options.pack / (key + "-" + item + ".json")).read_text())["stats"]
            assert b.text("skinHits").split()[0] == str(stats["contact"][frame])
            assert b.text("folds").split()[0] == str(stats["cloth_self"][frame])
            assert current["pattern"] == stats["pattern"]
            b.shot(key + "-" + item)
        if item == "tee":
            b.click("uvHeat")
            assert b.save()["view"]["uvHeat"]
            b.shot("overUV")
            b.click("uvHeat")
        b.click("showCloth")
        assert "скрыта" in b.text("activity")
        b.click("showCloth")
        b.click("clothHeat")
        b.click("split")
        b.click("cap")
        assert b.text("mode") == "Предпросмотр"
        b.click("reset")
        b.click("split")
        b.set("param-0", 0.5)
        assert b.text("mode") == "Предпросмотр"
        if options.quick:
            break
    b.select("item", "free")
    b.ready(options.bodies[-1] + "-free")
    b.upload(current)
    b.ready("S-" + current["garment"])
    assert b.save() == current
    b.upload(json.loads(options.legacy.read_text()))
    b.ready("S-free")
    assert b.text("frame").startswith("Кадр 347 ")
    # S 347 selects the left chest. Check each side against StudioPlayback/skin_mm.f32.
    assert b.text("now") == "27,8 мм"
    b.js(
        'const side=document.getElementById("side");side.selectedIndex=1;side.dispatchEvent(new Event("change"))'
    )
    assert b.text("now") == "31,2 мм"
    for key in "BT":
        b.select("body", key)
        b.ready(key + "-free")
        b.set("seek", 235)
    b.click("play")
    time.sleep(0.65)
    b.click("play")
    assert not b.text("frame").startswith("Кадр 235 ")
    b.request("SetWindowRect", width=1280, height=820)
    b.select("item", "tee" if not options.quick else "free")
    b.ready("T-tee" if not options.quick else "T-free")
    b.shot("compact")
    print("PASS", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("--pack", type=Path, default=Path("pack"))
    parser.add_argument("--port", type=int, default=29763)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    args.bodies = "SB" if args.quick else "SBT"
    instance = Browser(args.port)
    try:
        exercise(instance, args)
    finally:
        instance.request("DeleteSession")
