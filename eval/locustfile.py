"""Locust load test for the LossHunter API.

Start the API with demo data and demo accounts (python -m losshunter.cli seed-demo --password ...), set
the rate limits high for the test run (see docs/setup.md), then:

    set LOCUST_PASSWORD=<demo password>
    locust -f eval/locustfile.py --host http://localhost:8001 --users 100 --spawn-rate 10 --run-time 2m ^
        --headless --csv eval/results/locust

The chatbot is left out by default so the test does not spend API credit. Set LOCUST_CHAT=1 to include it.
"""

import json
import os
import platform
import random
from pathlib import Path

from locust import HttpUser, between, events, task

PASSWORD = os.environ.get("LOCUST_PASSWORD", "")
ACCOUNTS = ["manager@serimaju.example.com", "supervisor.l2@serimaju.example.com",
            "supervisor.l1@serimaju.example.com", "admin@serimaju.example.com"]
INCLUDE_CHAT = os.environ.get("LOCUST_CHAT") == "1"


class SupervisorUser(HttpUser):
    # Each simulated user logs in once, then browses the dashboard like a supervisor between shifts
    wait_time = between(1, 3)

    def on_start(self):
        email = random.choice(ACCOUNTS)
        response = self.client.post("/api/auth/login", json={"email": email, "password": PASSWORD},
                                    name="/api/auth/login")
        token = response.json().get("access_token") if response.ok else None
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.loss_ids: list[int] = []

    @task(5)
    def dashboard(self):
        self.client.get("/api/dashboard/summary", headers=self.headers, name="/api/dashboard/summary")

    @task(3)
    def live(self):
        self.client.get("/api/dashboard/live", headers=self.headers, name="/api/dashboard/live")

    @task(3)
    def losses(self):
        response = self.client.get("/api/losses?page_size=25&sort=rm", headers=self.headers, name="/api/losses")
        if response.ok:
            self.loss_ids = [item["id"] for item in response.json()["items"]]

    @task(2)
    def loss_detail(self):
        if self.loss_ids:
            loss_id = random.choice(self.loss_ids)
            self.client.get(f"/api/losses/{loss_id}", headers=self.headers, name="/api/losses/[id]")

    @task(2)
    def machines(self):
        self.client.get("/api/dashboard/machines", headers=self.headers, name="/api/dashboard/machines")

    @task(1)
    def reports(self):
        self.client.get("/api/reports", headers=self.headers, name="/api/reports")

    @task(1)
    def health(self):
        self.client.get("/api/health", name="/api/health")

    @task(1)
    def chat(self):
        if INCLUDE_CHAT:
            self.client.post("/api/chat", json={"message": "What was the OEE of my lines in November 2026?"},
                             headers=self.headers, name="/api/chat")


@events.test_stop.add_listener
def save_meta(environment, **kwargs):
    # Records the test settings next to Locust's CSV so the evaluation report can describe the run
    options = environment.parsed_options
    if options is None or not options.csv_prefix:
        return
    meta = {"users": options.num_users, "run_time": options.run_time, "host": environment.host,
            "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPU"}
    Path(options.csv_prefix).parent.mkdir(parents=True, exist_ok=True)
    Path(f"{options.csv_prefix}_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
