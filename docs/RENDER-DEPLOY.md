# Deploying Trace X on Render

> **This describes the trail app, an earlier and separate product in this repo.** It is not the
> ring radar entered for Defy27. For that, see the [top-level README](../README.md).

Written for the repository `aswinudhayasivam-create/traceguard`. Everything below is a field value
to paste, in the order Render asks for it.

## Before the service exists

1. Push the repository so `main` exists on GitHub. Render cannot deploy an empty repository.
2. Sign in at render.com with **GitHub** (the free plan needs no card). Authorising GitHub is what
   lets Render see a private repository; without it, only public repositories are offered.

## Create the service

New -> **Web Service** -> pick the `traceguard` repository -> **Connect**.

| Field | Value |
| --- | --- |
| Name | `traceguard` |
| Region | Singapore (nearest to India; any region works) |
| Branch | `main` |
| Language / Runtime | `Python 3` |
| Root Directory | leave empty |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT` |
| Instance Type | **Free** |
| Health Check Path | `/api/health` |
| Auto-Deploy | On Commit |

Do not add a disk. The app does not need one: it rebuilds its data on boot.

## Environment variables

Add these three under **Environment** before the first deploy:

| Key | Value |
| --- | --- |
| `PYTHON_VERSION` | `3.11.11` |
| `TRACEGUARD_DATA_DIR` | `/tmp/traceguard-data` |
| `TRACEGUARD_JWT_SECRET` | click **Generate** (any long random string) |

`PYTHON_VERSION` matters: Render's current default is 3.14, and the pinned wheels for xgboost and
scikit-learn are the ones tested on 3.11. `TRACEGUARD_DATA_DIR` points the SQLite file at `/tmp` so
the app never needs a writable application directory. `TRACEGUARD_JWT_SECRET` signs the session
tokens; without it the app falls back to a development secret.

The repository also carries `render.yaml`, so **New -> Blueprint** with the same repository creates
the service with all of the above already filled in.

## After the first deploy

The first build takes three to five minutes because it installs pandas, scikit-learn and xgboost.
When the deploy goes live, the service prints `Trace X Demo running` in the logs and the health
check turns green.

Checks to run on the published URL, in this order:

1. `/api/health` returns a healthy status.
2. `/` shows the landing page, and **Open the demo** lands on `/app`.
3. Sign in as `analyst@traceguard.demo` with the password shown on the sign-in screen.
4. Open case **MR-2026-0001**: 13 accounts, 16 edges, entry account around 81, and the shop
   ACC-6001 showing rules 50 / model 0 with the blue likely-false-positive panel.

## What the free instance does

* It sleeps after 15 minutes without traffic. The next visit shows a Render loading page for about
  a minute while it wakes, then the app.
* Its filesystem is wiped on every restart and every deploy. That is expected: the first request
  after a wake rebuilds the database, the 431 accounts, the 3,108 transfers and the planted ring
  from the fixed seed, so the demo comes back identical, including MR-2026-0001.
* Sessions survive a restart because the token secret is fixed in the environment.
