# Open the notebook on your own computer

For the owner. Nothing here is a hosted page or a deployment: everything runs on your computer and answers only there. No pump, window or sensor is connected. Every command below was run as written, on Linux; see "What was checked".

## 1. What you need

| | Needed | Checked with |
|---|---|---|
| System | Linux, or Windows with **WSL 2 (Ubuntu 24.04)** | Linux only |
| Python | 3.11, 3.12 or 3.13, with `venv` | 3.11.2 |
| Node.js | 22.12 or a later 22 | 22.22.3, npm 10.9.8 |
| Git, `bash` | yes | |
| Free space | about 6 GB | |

- **Windows without WSL does not work**, although `run_api.bat` and `LOCAL_SETUP_AND_RUNBOOK.md` suggest it. The farm service checks file rights in a way that only Linux and macOS have. In WSL keep the files in the Linux home folder (`~`), not under `/mnt/c`.
- macOS has what the service needs, but it was not tried.

## 2. Get it, once

```bash get
git clone --depth 1 --single-branch --branch arena/fd54290f-agrisence https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git ~/AgriSense
```

```bash install
cd ~/AgriSense
python3 -m venv .venv
. .venv/bin/activate
cd Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
pip install -r requirements.txt "python-multipart>=0.0.20,<1" "Pillow>=12,<14"
```

The last command fills about 3.5 GB. `requirements-unified.txt` adds the leaf-photo model. It is not needed: without it a photo is kept, and its result says that it is not available.

## 3a. Look around: a practice copy that disappears

One command starts all of it and prints the address, a user name and a password made for this run.

```bash preview
cd ~/AgriSense
. .venv/bin/activate
bash Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/central_integration/evidence/m4b05/ux/ux_r3/owner_preview.sh
```

1. Wait for `Open http://127.0.0.1:8198`. The first start can take a few minutes.
2. Open **http://127.0.0.1:8198**, press **Sign in**, and use `owner.preview` with the printed password. `viewer.house1` (may only look) and `manager.farm` have the same password.
3. **Ctrl+C** in the terminal stops it and removes everything it made.

Every reading in it is synthetic. Add the word `empty` to the end of the last command for an account without any farm, as on a first visit.

The script starts, in this order: the farm service (8199), the build of the pages, and the notebook (8198). The pages and the bridge between them and the farm service are one program on one address, so there is no third server.

## 3b. A farm of your own that stays

Use this to keep what you enter. **Step 1 is only for a new farm.** If you already have a farm service folder, skip it, and set `BOX` in step 2 to that folder; make a copy of the folder first.

**Step 1, once: the account.** This is the account script the repository already has. It makes the password itself, writes it to a file only you can read, and never sends it anywhere.

```bash account
cd ~/AgriSense
. .venv/bin/activate
cd Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
python engineering_gui/scripts/dev_account.py --state-dir ~/.local/state/agrisense
python -c "import json, os; a = json.load(open(os.path.expanduser('~/.local/state/agrisense/account.json'))); print('user name:', a['username'], ' password:', a['password'])"
```

**Step 2, terminal 1: the farm service.** Leave it open.

```bash farm
cd ~/AgriSense
. .venv/bin/activate
cd Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
export BOX=~/.local/state/agrisense/allocation
export AGRISENCE_G01_DB=$BOX/authority.sqlite3
export AGRISENSE_DB_PATH=$BOX/agrisense_state.sqlite3
export AGRISENSE_G02_ROOT=$BOX
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Wait for `Uvicorn running on http://127.0.0.1:8000`.

**Step 3, terminal 2: the notebook.**

```bash notebook
cd ~/AgriSense/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/user_web
npm ci
npm run build
NOTEBOOK_UPSTREAM=http://127.0.0.1:8000 node server/main.mjs
```

Open **http://127.0.0.1:5198**. The first visit takes you through adding your farm.

**Stop:** Ctrl+C in terminal 2, then in terminal 1. Your farm stays in `~/.local/state/agrisense`. Next time only steps 2 and 3 are needed, and in step 3 only the last line, as long as the code has not changed. After a restart you sign in again.

## 4. Settings

| Name | Needed | Meaning |
|---|---|---|
| `NOTEBOOK_UPSTREAM` | yes | the farm service's address; must be on this computer |
| `NOTEBOOK_PORT` | no | 5198 if not set |
| `AGRISENCE_G01_DB` | yes | accounts, farms and plots |
| `AGRISENSE_DB_PATH` | yes | readings, practice waterings, alerts |
| `AGRISENSE_G02_ROOT` | yes | the private folder that holds both files |
| `AGRISENSE_TENANT_ID` | no | `local-tenant` if not set. For an older farm folder use the name it was run with |

Some names say `AGRISENCE` and some `AGRISENSE`. That is how the program reads them. None of them is a password. Do not set the other `NOTEBOOK_` settings: they open the notebook to other computers.

## 5. If something does not work

| You see | Do this |
|---|---|
| `Port 8198 is already in use` | another copy runs. Stop it, or put `WEB_PORT=8298 FARM_PORT=8299` before `bash` |
| `address already in use` in 3b | use another number after `--port`, and the same one in `NOTEBOOK_UPSTREAM`; for the notebook add `NOTEBOOK_PORT=5298` |
| `No module named …` | `.venv` is not active, or the install did not finish. Repeat the second block of section 2 |
| `is not private`, `not in a provisioned G01 allocation` | the folder is open to other users, or is not a farm folder. Use the one from step 1, not under `/mnt/c` |
| "The notebook cannot reach the service" | the farm service is not running. Start it, then reload the page. This screen has no button |
| `NOTEBOOK_UPSTREAM is required` | the last line of step 3 must be typed as one line |
| The page is empty or an old one | run `npm run build` again and reload |
| The password is refused | in 3a it is new at every start. In 3b it is in `account.json` |

## 6. The practice farm's time, when you are in

Only for a farm that you already have, where the practice farm still shows UTC. A new one gets Egypt time by itself.

1. Sign in as the main owner and open **Simulation** (`/simulation`).
2. Open the last section and press **Check the practice plot setup**. Nothing is changed yet.
3. Press **Set it up** once.

It changes the practice farm only, and only if its zone is UTC, missing or unusable. A zone somebody chose stays. **It cannot tell a UTC you chose on purpose from the old default**: do not press it if you want UTC. Your own farms are not touched.

## 7. What was checked

`local_run.py` takes every command block out of this file and runs it as written, in a fresh copy of the branch with an empty home folder: getting and installing it, 3a with and without `empty`, 3b, a stop, a second start, Ctrl+C each time. `local_run_check.mjs` then signs in through the page, opens all eleven pages, and does section 6 on a throwaway farm. 23 of 23 steps and 72 of 72 checks in the browser passed on commit `e992f0d609d346efe21e62b0172ca8b6713b9786`. Record: `results/local-run.json`.

Not tried: Windows and WSL, macOS, Python 3.12 and 3.13, another browser than Chromium. Pointing 3b at a farm folder made by somebody else was not tried either; hence the copy first.
