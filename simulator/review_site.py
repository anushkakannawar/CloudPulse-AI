"""Local storefront, crash drill and evidence page. Run with the Compose review profile."""

import asyncio
import json
import logging
import os
import random
import sys
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from simulator.demo import ingest, minute, readings, wait_stored
from simulator.generator import generate_batch
from simulator.review_store import ORDER_CENTS

API = os.getenv("REVIEW_API", "http://backend:8000/api/v1")
DATA = Path(os.getenv("REVIEW_DATA", "/data"))
PRIVATE_STORE = "http://127.0.0.1:8081"
PUBLIC_STORE = "http://127.0.0.1:8080"
FINISHED = {"Verified", "Interrupted", "Failed"}
PAGES = Path(__file__).with_name("review_pages")


def seed_history(service):
    """Only the warm-up history and workload metrics are synthetic."""
    end = minute()
    rng = random.Random(41)
    samples = []
    for i in range(65):
        samples.extend(readings("normal", service, end - timedelta(minutes=64 - i), i, rng))
    ingest(API, samples)
    wait_stored(API, service, end)


class ReviewSite:
    def __init__(self, http):
        self.http = http
        self.worker = None
        self.task = None
        self.counter = 0
        self.wake = asyncio.Event()
        DATA.mkdir(parents=True, exist_ok=True)
        self.path = DATA / "last-review.json"
        self.review = json.loads(self.path.read_text()) if self.path.exists() else None
        if self.review and self.review["phase"] not in FINISHED | {"Verifying"}:
            self.note("The demo controller restarted during this drill.", "Interrupted")

    def note(self, message, phase=None):
        if phase:
            self.review["phase"] = phase
        self.review["events"].append({
            "at": datetime.now(timezone.utc).isoformat(), "message": message,
        })
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.review), encoding="utf-8")
        temporary.replace(self.path)

    async def spawn(self, *flags):
        return await asyncio.create_subprocess_exec(
            sys.executable, "-m", "simulator.review_store",
            "--ledger", str(DATA / "receipts.sqlite"), *flags,
        )

    async def start_worker(self):
        self.worker = await self.spawn()
        for _ in range(100):
            if self.worker.returncode is not None:
                raise RuntimeError("The checkout worker exited during startup")
            try:
                ready = await self.http.get(PRIVATE_STORE + "/", timeout=1)
                if ready.is_success and ready.json()["worker_pid"] == self.worker.pid:
                    return
            except httpx.TransportError:
                pass
            await asyncio.sleep(0.1)
        await self.stop_worker()
        raise RuntimeError("The checkout worker did not become ready")

    async def stop_worker(self):
        if self.worker and self.worker.returncode is None:
            with suppress(ProcessLookupError):
                self.worker.kill()
            await self.worker.wait()
        self.worker = None

    async def failed_restart(self):
        attempt = await self.spawn("--startup-fault")
        if await attempt.wait() == 0:
            raise RuntimeError("Expected the injected startup fault")
        self.counter += 1

    def new_run(self):
        if self.task and not self.task.done():
            raise HTTPException(409, "A drill is already running")
        key = str(uuid4())
        self.counter = 0
        self.wake.clear()
        self.review = {
            "id": key,
            "service": "cloudcart-store-" + datetime.now(timezone.utc).strftime("%H%M"),
            "events": [],
            "order_cents": ORDER_CENTS, "receipt": None, "outage_seconds": None,
        }
        self.note("Preparing a fresh metric history for this store.", "Preparing")
        self.task = asyncio.create_task(self.run())
        return self.review

    async def sample(self, started, rng):
        now = datetime.now(timezone.utc)
        service = self.review["service"]
        payload = generate_batch("normal", monotonic() - started + 3900, now, rng, service)
        measured = {"source": "local-store-supervisor"}
        counter = next(s for s in payload["metrics"] if s["metric_name"] == "pod_restarts")
        counter.update(value=self.counter, tags=measured)
        probe = await self.http.get(PUBLIC_STORE + "/")
        payload["metrics"].append({
            **counter, "metric_name": "site_http_status", "value": probe.status_code,
            "tags": {"source": "local-http-probe"},
        })
        (await self.http.post(API + "/metrics", json=payload)).raise_for_status()

    async def find_proposal(self):
        source = {"service": self.review["service"], "instance_id": "sim-01"}
        scan = await self.http.post(API + "/alerts/scan", json=source)
        if scan.status_code == 409:
            return
        scan.raise_for_status()
        for alert in scan.json():
            if (alert["metric"] == "pod_restarts" and alert["severity"] == "HIGH"
                    and alert["status"] in {"ACTIVE", "ACKNOWLEDGED"}):
                response = await self.http.post(API + "/agents/trigger", json={
                    "alert_id": alert["id"], "target": "kubernetes",
                })
                response.raise_for_status()
                run = response.json()
                proposal = run["proposal"]
                if (run["status"] != "LOCAL_REVIEW" or proposal["action"] != "restart"
                        or proposal["service"] != source["service"] or run["pr_url"]):
                    raise RuntimeError("CloudPulse did not return a local restart for this store")
                self.review.update(agent_run=run["id"], alert_id=alert["id"],
                                   explanation=proposal["reason"], manifest=proposal["code"])
                self.note("CloudPulse proposed a Deployment restart for this store.",
                          "Awaiting approval")
                return

    async def recover(self, failed_at):
        await self.start_worker()
        self.counter += 1
        probe = await self.http.get(PUBLIC_STORE + "/")
        probe.raise_for_status()
        self.review["outage_seconds"] = round(monotonic() - failed_at, 1)
        self.note(f"The replacement worker (PID {self.worker.pid}) served HTTP 200.")
        response = await self.http.post(PUBLIC_STORE + "/orders/" + self.review["id"])
        response.raise_for_status()
        receipt = response.json()
        if (receipt["order_id"] != self.review["id"] or receipt["receipts"] != 1
                or receipt["fulfilled_cents"] != ORDER_CENTS):
            raise RuntimeError("The checkout receipt did not reconcile")
        self.review["receipt"] = receipt
        self.note("The test client retried the same order. The ledger contains one $10.00 receipt.")
        deployment = await self.http.post(API + "/agents/runs/" + self.review["agent_run"] + "/deployment")
        deployment.raise_for_status()
        self.note("Local rollout recorded. CloudPulse is checking post-rollout telemetry.", "Verifying")

    async def check_recovery(self, started):
        path = API + "/agents/runs/" + self.review["agent_run"] + "/verify"
        result = await self.http.post(path)
        if result.status_code == 409:
            # A sleeping laptop can leave gaps. Wait for real observations again.
            reason = result.json()["detail"]
            if self.review.get("waiting_for") != reason:
                self.review["waiting_for"] = reason
                self.note(reason)
            return False
        result.raise_for_status()
        run = result.json()
        self.review.pop("waiting_for", None)
        if run["status"] == "VERIFIED":
            self.review["verification"] = run["verification"]
            self.note("CloudPulse verified zero recent restarts and healthy CPU and memory predictions.",
                      "Verified")
            return True
        if run["status"] == "NEEDS_REVIEW" and monotonic() - started > 15 * 60:
            raise RuntimeError("CloudPulse still sees unhealthy post-rollout measurements")
        return False

    async def crash_and_recover(self):
        await asyncio.to_thread(seed_history, self.review["service"])
        (await self.http.get(PUBLIC_STORE + "/")).raise_for_status()
        self.note(f"Storefront probe returned HTTP 200 from worker PID {self.worker.pid}.")
        started = monotonic()
        rng = random.Random(41)
        await self.sample(started, rng)
        await self.stop_worker()
        if (await self.http.get(PUBLIC_STORE + "/")).status_code != 503:
            raise RuntimeError("Could not confirm the storefront outage")
        failed_at = monotonic()
        self.note("The demo stopped its checkout worker. The storefront returned HTTP 503.", "Detecting")
        if (await self.http.post(PUBLIC_STORE + "/orders/" + self.review["id"])).status_code != 503:
            raise RuntimeError("Expected checkout to be unavailable")
        self.note("A $10.00 test checkout returned HTTP 503. The client retained its order ID.")
        for _ in range(2):
            await self.failed_restart()
        self.note("Two local restart attempts exited with the injected startup fault.")
        counter_minute = minute()
        next_attempt = monotonic() + 60
        while self.review["phase"] != "Applying":
            if monotonic() >= next_attempt:
                await self.failed_restart()
                next_attempt = monotonic() + 60
            await self.sample(started, rng)
            if self.review["phase"] == "Detecting" and minute() > counter_minute:
                await self.find_proposal()
                if self.review["phase"] == "Detecting" and monotonic() - failed_at > 180:
                    raise RuntimeError("No matching restart proposal arrived within three minutes")
            if self.review["phase"] == "Awaiting approval" and self.review.get("agent_run"):
                try:
                    run_res = await self.http.get(API + "/agents/runs/" + self.review["agent_run"])
                    if run_res.is_success and run_res.json().get("deployed_at"):
                        self.note("CloudPulse rollout approved — restarting local checkout worker.", "Applying")
                        break
                except httpx.HTTPError:
                    pass
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.wake.wait(), timeout=5)
            self.wake.clear()
        await self.recover(failed_at)

    async def resume_monitoring(self):
        response = await self.http.get(API + "/agents/runs/" + self.review["agent_run"])
        response.raise_for_status()
        run = response.json()
        if not run["deployed_at"]:
            raise RuntimeError("CloudPulse has no recorded rollout for this checkout")
        if run["status"] == "VERIFIED":
            await self.check_recovery(monotonic())
            return
        # Starting the controller also replaced its worker. Count that restart
        # and probe the replacement before checking for a stable counter again.
        latest = await self.http.get(API + "/metrics/" + self.review["service"],
                                     params={"instance_id": "sim-01"})
        latest.raise_for_status()
        previous = next(m for m in latest.json() if m["metric_name"] == "pod_restarts")
        self.counter = int(previous["value"]) + 1
        self.note(f"Monitoring resumed with replacement worker PID {self.worker.pid}. Collecting fresh observations.",
                  "Verifying")

    async def run(self, resume=False):
        try:
            if resume:
                await self.resume_monitoring()
            else:
                await self.crash_and_recover()
            started = monotonic()
            rng = random.Random(41)
            last_verified_minute = None
            while self.review["phase"] == "Verifying":
                await self.sample(started, rng)
                completed = minute()
                if completed != last_verified_minute:
                    last_verified_minute = completed
                    if await self.check_recovery(started):
                        return
                await asyncio.sleep(5)
        except Exception as exc:
            logging.exception("Local crash drill failed")
            self.note(f"Drill stopped: {exc}", "Failed")
            if self.worker is None or self.worker.returncode is not None:
                await self.start_worker()
                self.note("The demo restored its worker during cleanup.")


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(timeout=45, trust_env=False) as http:
        site = ReviewSite(http)
        app.state.site = site
        try:
            await site.start_worker()
            saved = site.review
            if (saved and saved["phase"] in {"Verifying", "Interrupted", "Failed"}
                    and saved.get("receipt") and saved.get("agent_run")):
                site.task = asyncio.create_task(site.run(resume=True))
            yield
        finally:
            if site.task and not site.task.done():
                site.task.cancel()
                with suppress(asyncio.CancelledError):
                    await site.task
            await site.stop_worker()


app = FastAPI(title="CloudPulse classroom store", lifespan=lifespan, docs_url=None, redoc_url=None)


def check_origin(request):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Open the controls on the review site")


@app.get("/")
async def storefront(request: Request):
    site = request.app.state.site
    worker_pid = None
    try:
        worker = await site.http.get(PRIVATE_STORE + "/", timeout=2)
        worker.raise_for_status()
        worker_pid = worker.json().get("worker_pid")
        status = 200
    except httpx.HTTPError:
        status = 503
    if status == 200:
        body = f"""
        <header class="shop-nav">
          <div class="shop-brand">CloudCart <span>Store</span></div>
          <div class="shop-meta">
            <span class="pill-ok status s200">Online · HTTP 200</span>
            <a href="/review" target="_top">Incident Console</a>
          </div>
        </header>
        <main class="shop-main">
          <section class="shop-hero">
            <p class="eyebrow">Production Storefront · Worker PID {worker_pid}</p>
            <h1>Cloud Hardware &amp; Workspace Gear</h1>
            <p class="intro">Live e-commerce storefront backed by a local checkout worker and SQLite order ledger.</p>
          </section>
          <section class="shop-grid">
            <article class="shop-card">
              <span class="tag">Best Seller</span>
              <h3>Developer Starter Kit</h3>
              <p>Ergonomic desk mat, USB-C hub, and hardware key.</p>
              <div class="shop-buy">
                <strong>$10.00</strong>
                <button type="button" onclick="placeOrder()">Buy Now</button>
              </div>
            </article>
            <article class="shop-card">
              <span class="tag">Popular</span>
              <h3>Mechanical Keycap Set</h3>
              <p>Double-shot PBT tactile keycaps for daily coding.</p>
              <div class="shop-buy">
                <strong>$10.00</strong>
                <button type="button" onclick="placeOrder()">Buy Now</button>
              </div>
            </article>
            <article class="shop-card">
              <span class="tag">In Stock</span>
              <h3>Cloud Pulse Mug</h3>
              <p>Insulated matte ceramic mug for on-call shifts.</p>
              <div class="shop-buy">
                <strong>$10.00</strong>
                <button type="button" onclick="placeOrder()">Buy Now</button>
              </div>
            </article>
          </section>
          <p id="order-result" class="shop-receipt" hidden></p>
        </main>
        <script>
          async function placeOrder() {{
            const box = document.getElementById("order-result");
            box.hidden = false;
            box.textContent = "Processing $10.00 checkout…";
            try {{
              const res = await fetch("/checkout", {{ method: "POST" }});
              const data = await res.json();
              if (!res.ok) throw new Error(data.detail || "Checkout failed");
              box.className = "shop-receipt ok";
              box.textContent = "Order confirmed! Receipt #" + data.order_id.slice(0, 8) + " · $10.00 recorded in ledger.";
            }} catch (e) {{
              box.className = "shop-receipt err";
              box.textContent = "Checkout error: " + e.message;
            }}
          }}
        </script>
        """
        title = "CloudCart Store · Online"
    else:
        body = """
        <header class="shop-nav">
          <div class="shop-brand">CloudCart <span>Store</span></div>
          <div class="shop-meta">
            <span class="pill-err status s503">Offline · HTTP 503</span>
            <a href="/review" target="_top">Incident Console</a>
          </div>
        </header>
        <main class="shop-main">
          <section class="shop-outage">
            <p class="status s503">HTTP 503 · SERVICE UNAVAILABLE</p>
            <h1>Checkout is temporarily down</h1>
            <p>Our checkout worker process crashed and cannot accept customer orders right now.</p>
            <p class="hint">CloudPulse AI has detected the outage and prepared a restart fix. Approve the fix in <strong>CloudPulse Auto-Fixes (port 3010)</strong> or the <strong>Incident Console</strong>—this page auto-refreshes every 3 seconds.</p>
            <div class="controls">
              <a class="btn-outline" href="/review" target="_top">Open Incident Console</a>
            </div>
          </section>
        </main>
        """
        title = "Store Unavailable (503) · CloudCart"
    return HTMLResponse(
        f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
        f'content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="3">'
        f'<title>{title}</title><link rel="stylesheet" href="/review/style.css">'
        f'<body>{body}</body></html>',
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/checkout")
async def public_checkout(request: Request):
    site = request.app.state.site
    check_origin(request)
    try:
        receipt = await site.http.post(PRIVATE_STORE + "/orders/" + str(uuid4()), timeout=3)
        receipt.raise_for_status()
        return receipt.json()
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Checkout worker is offline (HTTP 503)") from exc


@app.post("/orders/{key}")
async def submit_order(key: UUID, request: Request):
    site = request.app.state.site
    check_origin(request)
    if not site.review or str(key) != site.review["id"]:
        raise HTTPException(404, "Unknown test order")
    try:
        receipt = await site.http.post(PRIVATE_STORE + "/orders/" + str(key), timeout=3)
        receipt.raise_for_status()
        return receipt.json()
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Checkout unavailable") from exc


@app.get("/review")
async def review_page():
    return FileResponse(PAGES / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/review/style.css")
async def stylesheet():
    return FileResponse(PAGES / "style.css")


@app.get("/review/state")
async def state(request: Request):
    return JSONResponse({"review": request.app.state.site.review}, headers={"Cache-Control": "no-store"})


@app.post("/review/runs", status_code=202)
async def new_run(request: Request):
    check_origin(request)
    return request.app.state.site.new_run()


@app.post("/review/runs/{key}/approve", status_code=202)
async def approve(key: UUID, request: Request):
    check_origin(request)
    site = request.app.state.site
    review = site.review
    if not review or str(key) != review["id"]:
        raise HTTPException(404, "Unknown drill")
    if review["phase"] in {"Applying", "Verifying", "Verified"}:
        return review
    if review["phase"] != "Awaiting approval":
        raise HTTPException(409, "Wait for a local restart proposal")
    site.note("Operator approved the restart of the local checkout worker.", "Applying")
    site.wake.set()
    return review
