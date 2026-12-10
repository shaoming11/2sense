# Working with the GPU box

Status: **Proposed**, except where a line says it was observed. The first box was launched and given its base setup on 1 Dec 2026; what was actually built is in section 10. Figures observed on that box are tagged **[bench]**.

How the rented NVIDIA machines fit the pipeline: which box runs which stage, what to save where, how Claude Code signs in on a box, and how alerts reach you. For why stages 1 to 4 and stage 8 training need NVIDIA at all, see [xray-rebuild-project.md](xray-rebuild-project.md), sections "Stages 1 to 4: which need NVIDIA" and "Stage 8: which simulators need NVIDIA".

Tags: **[src]** read from a source, with the date. **[calc]** worked out from tagged figures. **[est]** a guess or a remembered figure, not checked. Lambda prices appear only where they decide a choice. The budget itself is U4 in the project doc.

**Lambda facts, checked 1 Dec 2026** [src: lambda.com/pricing; docs.lambda.com/public-cloud/on-demand/, /filesystems/, /billing/]:
- **Billing.** Instances bill for as long as they run, used or not.
- **Filesystems.**
  - Billing: per GiB used per month, in one-hour increments, with no minimum period. They bill while they exist, mounted or not. The docs' only rate, $0.20 per GiB per month, is labelled an example; the real rate shows when you create one. Ingress and egress for filesystems are not charged.
  - Region: a filesystem must be in the same region as the instance, and can't move between regions.
  - Attaching: only when the instance is created, not afterwards.
- **Single-GPU cards with at least 32 GB, prices per hour plus tax:**
  - A6000 48 GB, $1.09
  - A100 40 GB (PCIe or SXM), $1.99
  - GH200 96 GB, $2.59
  - H100 PCIe 80 GB, $3.79
  - H100 SXM 80 GB, $4.89
- **Not offered as single GPUs:** A100 80GB (only in 8-GPU boxes) and RTX 6000 Ada.
- **Root disks:** 512 GiB on the A6000 and A100, 1 TiB on the H100 PCIe.
- **Dates:** the docs' instance table is dated December 2025; the pricing page has no date.

**Still not checked [est]:**
- **Stop or pause.** The docs list only create, restart and terminate, so assume there is none.
- **Shared filesystems.** Whether one filesystem can be attached to several running instances at once. (The dashboard calls it a "Shared filesystem" [bench: instance page, 1 Dec 2026], which suggests it can, but it has not been tried.)
- **Instance traffic.** Whether instance (as opposed to filesystem) traffic is charged.
- **The GH200's CPU.** It is ARM (Grace), so the x86 wheels would not carry over.

## 1. Short version

- No box stays on for the project. Rent one for a job, save the results off it, and terminate it.
- Three kinds of job, three kinds of box: perception (stages 0b to 4), training the stage 5 prior (only if we train one), and stage 8 per-clip training.
- Stages 6 and 7, and stage 8's trajectory-optimization branch, run on the Mac.
- The box's own disk is erased when it is terminated. Weights, built environments (as saved Docker images, Proposed in section 10; this doc's earlier "built wheels"), outputs and checkpoints go on a small persistent filesystem; datasets are downloaded to each box (Proposed, section 5). Code goes to git. Results come back to the Mac.
- Claude Code can run on the box in `tmux`, so the Mac can be off. Alerts come as Discord pings. One file on the Mac holds every secret a box needs and is copied to each new box, so there is no sign-in per box.

## 2. What happens, in order

Your sketch, corrected in three places: the eval harness is built first, not last, because it is what picks each stage's candidate (loop 1). Stage 5's no-training fills run before the decision on training. The robustness loop only runs if the results table shows stage 2 is the weak spot.

| # | Phase | Claude does | Where | You do, before it can go on |
|---|---|---|---|---|
| 0 | Accounts and first clips | Setup script (I1), `notify`, hooks | Box | Accounts and licences (U3), Lambda and budget (U4), SSH key, Claude sign-in, the alert `.env` (section 7). Record **a few easy clips** first (loop 4, U1, U2) |
| 1 | Eval harness | Loaders for ARCTIC, OakInk2, DexYCB; reproduce one published number (I3); count fully hidden frames (I11c) | Box | Nothing. It passes or fails on its own check |
| 2 | Stages 0b to 4 | Run every candidate on the benchmarks and your easy clips. A results row per candidate, plus overlay videos | Box | **Review 1:** read the table, watch the overlays (U22), pick one candidate per stage |
| 3 | Stage 5, no training | ACE, HaWoR with its fill on, grasp lock, track-anchored lock, scored on hidden frames including the fully-hidden bin | Box, then Mac | **Review 2:** train a prior or not (U8, U9). If yes, a training box is rented for it |
| 3b | Stage 5 prior training (only if chosen) | Train, checkpoint, score against the locks | Training box | Check it beats the locks on the fully-hidden bin, not just looks better |
| 4 | Stages 6 and 7 | Global solve, retarget, scene build | Mac | **Review 3:** tune solve weights, contact thresholds, observed/inferred cutoff (U14 to U17). Overlay by eye. **Deliverable A is done here** |
| 5 | Record the rest | Per-clip report on the easy clips, so the recording rules can be fixed | — | Fix the task list (U1, U13), shoot the rest of the 100 |
| 6 | All 100 through stages 0b to 7 | Batch runner (I20), report of which stage failed on which clip | Box, then Mac | Drop or reshoot failed clips |
| 7 | Stage 8 physics | Trajectory optimization on the Mac first, RL on boxes for clips that need it | Mac, then boxes | **Review 4:** sim parameters, which clips to retry (U18, U19), whether the humans look like people (U23). **Deliverable B is done here** |
| 8 | Robustness (only if stage 2 is the weak spot) | Synthetic renders and pseudo-labels, fine-tune stage 2, add it as a new candidate | Box | Hand-label a small hard set (gloves, steam). Judge render realism (U20, U21) |
| 9 | Post | Assemble clips (I21) | Mac | What it claims and which clips go in (U6, U24) |
| Later | HOT3D | The stereo comparison, the hand-scan check, direct comparison with HaWoR | Box | Get access |

**Parts worth your review beyond the four review points:**
- **The task list for the 100 clips (U1, U13).** The proposed recording rules exclude drawers, cloth and liquids. That makes stages 4 and 8 tractable, but it also means your own clips won't contain the bag-and-cloth occlusion Markov shows. Fully hidden hands are then tested only on ARCTIC and OakInk2. That is a choice, so it should be yours.
- **The camera and mount (U2).** Stage 3 needs it on the head.
- **Stage 8 is the riskiest part (U10 to U12).** Expect a real share of clips to fail at first. Decide how many failures you'll accept before starting it.

## 3. Which box for which stage

| Job | Stages | How often | What limits it | Box |
|---|---|---|---|---|
| Perception | 0b, 1, 2, 3, 4, and the eval on ARCTIC, OakInk2, DexYCB (I3) | Once per clip, again when a candidate changes | VRAM: 32 GB for SAM 3D Objects, 24 GB for MINT, 11 GB for DROID-SLAM [src: repos' own figures, checked 29 Nov 2026] | One GPU with at least 32 GB. **Proposed:** A6000 48 GB for the first box, A100 40 GB if a timed clip shows it's worth the price (below) |
| Prior training | 5, only if no ready-made fill is good enough | Once for the project | Compute over hours or days | One fast box: H100 or A100, maybe several GPUs |
| Prior inference (the fill itself) | 5 | Once per clip | Small [est] | Same box as perception |
| Global solve, scene build | 6, 7 | Per clip | — | Mac |
| Per-clip physics training | 8 (route 3, RL) | 100 independent jobs | How many jobs run at once | Several cheaper GPUs, or one box with many |
| Trajectory optimization | 8 (alternative branch) | Per clip | CPU | Mac |

The same model of card could serve every row. What differs is how long each box stays up and how many run at once.

**Which card for perception (Proposed).**
- **The price per hour isn't the whole story.** What counts is the price per clip: rate × hours. The A100 40 GB costs about 1.8× the A6000 per hour [calc], so it's cheaper per clip only if it runs a clip more than 1.8× faster. Nothing has been timed.
- **Setup and debugging don't speed up on a faster card**, which favours the cheaper card while things are still being made to run.
- **Plan:** start on an A6000. Time one clip on each card before the 100-clip run (phase 6), and keep whichever costs less per clip.

**The first box, concretely (Proposed).**

| | Launch 1: phases 0 to 2 | Review 1 | Launch 2: phase 3 | Review 2 |
|---|---|---|---|---|
| GPU | A6000 48 GB, $1.09/h [src] | None | A6000, or an H100 80 GB ($3.79/h) if ACE doesn't fit in 48 GB (its VRAM isn't checked) | None |
| Box up | 25 to 62 h, about 1 to 3 days back to back [calc on est: setup 2 to 4 + phase 1 3 to 8 + phase 2 20 to 50] | Terminated | 6 to 16 h [calc on est] | Terminated |
| Box cost | $27 to $68 [calc] | $0 | $6 to $17 on an A6000 [calc] | $0 |
| Filesystem in use | Budget 120 GiB [est]: weights 75, outputs waiting to be pulled 30, wheels 10, body models and spare 5 | Same | Same | Copy it to the Mac and delete it if phase 6 is weeks away |
| Filesystem cost | About $0.80 a day at the example rate [calc: 120 GiB × $0.20 ÷ 30] | Same | Same | — |
| Root disk (512 GiB) | Datasets for the job, 80 to 290 GiB [est]. Won't fit if ARCTIC can only be downloaded whole (649 GB) | — | — | — |

- **Do before the first launch, at no cost:** write the setup script and loaders on the Mac.
- **Create the filesystem just before Launch 1.** Billing is per hour, and it has to be in the same region as the box, so make it in a region where the A6000 is offered.

**One box or several (Proposed).**
- **Same compute bill either way.** Splitting the work over N boxes uses the same GPU hours. It adds one setup per extra box and saves only wall-clock time.
- **Phases 1 to 3: one box.** Each ends at a review point, and the first run of each is mostly debugging. Parallel boxes would hit the same bugs N times.
- **Phase 6 (all 100 clips) and phase 7 (stage 8 RL): several boxes**, once the stage runs cleanly. Split the work by clip, not by stage: every box runs the whole chain on its own share of clips.
- **Unchecked:** whether parallel boxes can share one filesystem. If they can't, each box writes locally and you pull from each.

### Hours per box

**Every number here is a guess [est].** Nothing has been run, and no repo states its runtime per clip. They are ranges, so you can see the scale before any budget talk (U4). Each phase's real hours get written over these after its first run. Hours are billed box hours, including setup, debugging and reruns, not just compute.

| Phase (section 2) | Box | Hours [est] | What the guess rests on |
|---|---|---|---|
| Setup, first box | Perception | 2 to 4 | CUDA compiles (DROID-SLAM, PyTorch3D, nvdiffrast), model weights, dataset downloads |
| Setup, each later box | Any | 0.5 to 1 | Built environments (saved images, section 10) and weights already on persistent storage. Add the dataset download, not yet timed |
| 1. Eval harness | Perception | 3 to 8 | Writing loaders is Mac work; the box only converts data and runs the check |
| 2. Stages 0b to 4, every candidate | Perception | 20 to 50 | About 30 benchmark sequences plus 5 easy clips, at 15 to 45 min per clip for all candidates together, then doubled for failures and reruns |
| 3. Stage 5 without training | Perception | 5 to 15 | ACE is a video diffusion model and is the slow one; point tracking for the track lock |
| 3b. Prior training, only if chosen | Training | 35 to 100 | 10 to 30 h computing point tracks on ARCTIC and OakInk2 egocentric video, then 1 to 3 days of training for a model the size of WHOLE's |
| 4. Stages 6 and 7 | Mac | 0 | — |
| 6. All 100 clips, chosen candidates only | Perception | 17 to 35 | 10 to 20 min per clip |
| 7. Stage 8 RL | Physics boxes | 200 to 800 | 2 to 8 GPU hours per clip for 100 clips. Clips that trajectory optimization on the Mac already solves don't need it, which could cut this a lot. RL on the Mac is possible with CPU MuJoCo but runs far fewer environments in parallel than a GPU simulator [est]. Measure one clip on the Mac first; that decides whether this row needs a box at all |
| 8. Robustness, only if needed | Perception | 20 to 60 | Rendering synthetic images, a pseudo-label run, fine-tuning stage 2 |
| Later: HOT3D items | Perception | 5 to 15 | Running the chosen pipeline on HOT3D clips |
| **Total** | | **about 300 to 1,100** | Stage 8 is most of it. Without it, and without a trained prior, it is about 70 to 190 |

### Hours the Mac must stay on

Also all guesses [est]. This counts only unattended compute on the Mac, when it has to stay awake and plugged in. It doesn't count your review time, or time when you're using the Mac anyway.

**Box phases need the Mac off or on, your choice.** If Claude runs on the box in `tmux` (section 6), the Mac can be off for the whole box run. If Claude drives the box over SSH from the Mac, the Mac has to stay awake for as long as the box runs (the box hours above).

| Phase (section 2) | Mac work | Mac hours [est] | What the guess rests on |
|---|---|---|---|
| 1 to 3 | Pull results back from the box | Under 1 per batch | Download only |
| 3. Stage 5 locks | Grasp lock and track-anchored lock on the stage 4 outputs | 1 to 3 | Simple geometry per frame. The point tracking itself runs on the box |
| 4. Stages 6 and 7, benchmark and easy clips | Global solve, retarget, scene build, about 35 clips | 5 to 25 | Global solve 5 to 30 min per clip. The SMPL-H to SMPL-X fit is per frame and slow (not measured) |
| 6. Stages 6 and 7, all 100 clips | Same, after tuning | 10 to 60 | Same per-clip times, times 100 |
| 7. Trajectory optimization | MuJoCo MPC per clip, a few tries each | 15 to 125 | A 159-joint human with finger contact probably plans much slower than real time: a 15 s clip taking 3 to 25 min per try |
| 7. CPU RL, one-clip test | Time one clip to decide whether physics boxes are needed | 5 to 24 | CPU MuJoCo, dozens of environments in parallel instead of thousands |
| 7. CPU RL for the rest, only if the test is fast enough | Clips trajectory optimization couldn't track | 5 to 24 per clip | Same |
| 7. Playback and rendering | Kinematic playback, the 100-human render | 1 to 5 | Rendering only |
| **Total, without CPU RL for the rest** | | **about 40 to 250** | Mostly trajectory optimization. Spread over weeks, mostly overnight runs |

For long runs: keep the Mac on the charger, keep the lid open (or use an external display), and start the job under `caffeinate -i` so it doesn't sleep mid-run.

## 4. Life of a box

1. **Before launching:** your Mac's SSH public key (`~/.ssh/id_ed25519.pub`) is added in the Lambda dashboard. A persistent filesystem exists in the region you launch in [src: Lambda docs, 1 Dec 2026].
   - The key must be picked on the launch screen. A key added to the dashboard afterwards does not reach a running instance [bench: three launches, 1 Dec 2026].
   - `id_ed25519` has a passphrase. Run `ssh-add --apple-use-keychain ~/.ssh/id_ed25519` once on the Mac so SSH, `scp` and Claude can use it without a prompt. Until then every login fails with `Permission denied (publickey)` even though the box accepts the key [bench].
2. **Launch** in that region, with the filesystem attached. Image: **GPU Base 22.04** (Proposed). It has the NVIDIA driver, CUDA toolkit, cuDNN and Docker, with no Python frameworks preinstalled. The Lambda Stack images add a system-wide PyTorch, TensorFlow and JAX that the per-component environments don't use [src: docs.lambda.com/public-cloud/on-demand/, 1 Dec 2026]. 22.04 over 24.04 because Lambda's docs report an apt upgrade error on the 24.04 images (as of December 2025) [src], and because older research repos' CUDA builds tend to expect Ubuntu 22.04's GCC 11 and Python 3.10 [est]. It can only be attached at launch, not afterwards [src: Lambda docs, 1 Dec 2026]. Connect with `ssh ubuntu@<ip>` [bench: the user is `ubuntu`, with passwordless `sudo`]. The filesystem is mounted at `/lambda/nfs/<filesystem name>` and linked from the home folder [bench].
3. **Set up** (I1, first part written, section 10). From the Mac, `vision-pipeline/box/push.sh ubuntu@<ip>` copies the scripts; on the box, `~/xray/box/setup.sh` does the base layer; then each component has its own `box/components/<name>/build.sh`, which loads a saved image from the filesystem if an earlier box built it. You copy in the `.env` (section 7).
4. **Sign Claude Code in** (section 6) and start it in `tmux`.
5. **Run.** Outputs go straight to persistent storage, clip by clip. Training saves checkpoints every few minutes and can resume.
6. **Before terminating, check that:**
   - the code is committed and pushed
   - the results are pulled back to the Mac in the section 3.1 data format
   - the latest checkpoint is on persistent storage
7. **Terminate.** The box bills until it is terminated, idle or not [src: Lambda billing docs, 1 Dec 2026]. There is no pause [est: the docs list only create, restart and terminate].

## 5. What to save where

| Where | Survives terminating? | Put here |
|---|---|---|
| The box's own disk | No | Scratch: extracted frames, temporary files, build leftovers |
| Persistent filesystem (network storage, tied to one region) [src: Lambda docs, 1 Dec 2026] | Yes | Proposed: kept small (see "How much storage" below). Gated model weights (the Hugging Face cache); MANO, SMPL-H and SMPL-X files (licensed, never in git); built wheels from the slow CUDA compiles (DROID-SLAM, PyTorch3D, nvdiffrast); per-clip outputs until pulled to the Mac; training checkpoints. Datasets go here only if re-downloading them turns out slow |
| Git | Yes | Code, configs, the setup script. No secrets, no licensed model files |
| The Mac | Yes | Results in the section 3.1 format, pulled after each batch. Stages 6 and 7 start from here |

Not on persistent storage: Claude login credentials and the `.env`. Copy the `.env` to each box from the Mac (section 7).

### How much storage

Most rows are guesses. Dataset sizes come from [research/occlusion-datasets.md](research/occlusion-datasets.md).

| What | Size | Basis |
|---|---|---|
| ARCTIC, about 30 benchmark sequences, egocentric view only | 10 to 80 GiB | Full images are 649 GB for 339 sequences × 9 views [src]. The egocentric view alone is about 72 GB if the views are the same size [calc]. Not checked: whether the download can be split by view. If it can't, the full download won't fit on a 512 GiB root disk |
| OakInk2 sample, about 20 sequences | 50 to 150 GiB | 2.13 TB in total [src]. Size per sequence not checked [est] |
| DexYCB subset | 20 to 60 GiB | Size not checked [est] |
| Model weights (SAM 3D Objects, MINT, HaWoR, ACE, DROID-SLAM) | 50 to 100 GiB | ACE's 5B-parameter backbone alone is about 10 GB in 16-bit [calc], plus encoders [est] |
| Built wheels | 5 to 20 GiB | [est] |
| Per-clip outputs, 100 clips | 50 to 300 GiB | 0.5 to 3 GiB per clip, depending on whether per-frame depth and masks are kept [est] |
| Checkpoints | Under 10 GiB | Phase 3b excluded [est] |
| **Total, everything kept** | **about 200 to 700 GiB** | [calc on est]. Phase 3b adds 0.2 to 1 TiB of training video and point tracks [est] |

**Is a filesystem worth paying for?**
- **Cost with a filesystem.** At the docs' example rate ($0.20 per GiB per month), 700 GiB is about $140 a month [calc]. It bills in the gaps between phases too, while you review.
- **Cost without one.** Each box redoes the slow setup: about 1.5 to 3 extra hours (2 to 4 for a first box against 0.5 to 1 for a later one). Over about 6 launches at $1.09 to $1.99 an hour, that's roughly $10 to $36 [calc on est].
- **So on money alone, no filesystem is cheaper.** A filesystem pays for itself on safety and time instead: checkpoints that survive a crash, outputs that survive a mistaken terminate, and setup in under an hour.

**Proposed: a small filesystem, about 100 to 150 GiB, roughly $20 to $30 a month at the example rate [calc].**
- **On the filesystem:** built environments (saved Docker images, section 10, in place of built wheels), model weights, the MANO, SMPL-H and SMPL-X files, checkpoints, and outputs until they're pulled to the Mac. Outputs are deleted from the filesystem once they're on the Mac.
- **Not on it:** datasets. They're downloaded to the root disk at the start of each box, and only the sequences that job needs. How long a re-download takes hasn't been measured. If it turns out slow, keep the datasets on the filesystem too and pay for the extra GiB.
- **Long gaps:** in a gap of several weeks between phases, copy the filesystem's contents to the Mac and delete it.

## 6. Claude Code on the box

### Two ways to run it

| Claude runs on | Mac must stay on? | Good for |
|---|---|---|
| The Mac, using SSH to reach the box | Jobs started in `tmux` keep running when the Mac sleeps. Claude can't react to anything until the Mac is awake | Work you watch: tuning, choosing candidates |
| The box, inside `tmux` | No | The autonomous loop on integration tasks (I1 to I21), which have unattended pass/fail checks |

### Signing in

All three ways need you to do the sign-in yourself, because it is your account. [src: code.claude.com/docs/en/authentication, read 1 Dec 2026]

| Way | How | Bills to | Phone push | Catch |
|---|---|---|---|---|
| `/login` | Run `claude auth login` on the box. It prints a URL. Open it on the Mac or phone, sign in, and paste the code back (all of it, including the `#` in the middle). | Subscription | Yes, through Remote Control | Expires. Renewing needs you and a browser. `claude auth status --text` shows the end date |
| `claude setup-token` | Run it on the Mac. It prints a one-year token. Put it in the box's `.env` as `CLAUDE_CODE_OAUTH_TOKEN` | Subscription | **No**: the token can't start Remote Control | A year of account access sitting on a rented machine. The docs read didn't say how to revoke one early |
| API key | `ANTHROPIC_API_KEY` from the Claude Console | Console (API billing) | No | If set, it overrides the subscription login |

**Proposed (changed 1 Dec 2026: the user doesn't want to sign in on every box):**
- **Default: `setup-token`.** Run it once on the Mac and put the token in `~/xray-rebuild.env` (section 7). Every box gets it with the same `scp`, so there is no sign-in per box. Alerts come through Discord, which replaces the phone push Remote Control would give.
- **The cost:** no Remote Control, so steering a running box means SSH from the Mac. The token is a year of account access copied onto every rented box, and the docs read didn't say how to revoke one early. Terminate boxes promptly.
- **`/login` only when you want to steer from the phone.** It enables Remote Control (`claude remote-control`, or `/rc` in a session) [src: code.claude.com/docs/en/remote-control, read 1 Dec 2026]. That login lives in `~/.claude/.credentials.json` on the box's own disk, so it is per box.
- **No API key** unless the subscription's limits get in the way.

### Permissions when unattended

[src: code.claude.com/docs/en/permission-modes and /headless, read 1 Dec 2026]

- **The no-prompt mode** (`bypassPermissions`):
  - It refuses to start as root, so run Claude as the normal user.
  - The docs reserve it for isolated machines without internet access. This box needs the internet for downloads and datasets.
- **`auto` mode instead (Proposed).** A reviewer model checks each action, and blocked actions don't run. This is the docs' choice for long tasks.
- **For one-shot runs,** `claude -p "..." --permission-mode auto --max-budget-usd <cap>` caps the spend per run.
- **Keep the box's secrets to what it needs:**
  - Hugging Face token
  - the Discord webhook URL
  - Claude login

## 7. Alerts

**Decided 1 Dec 2026 (replaces email, decided earlier the same day):** alerts go to a Discord channel and mention the user, so the Discord phone app pushes them.

**A webhook, not a bot.** Alerts only go one way, so a channel webhook does the job: an HTTPS POST to a secret URL. There is no bot account, no bot token and no process to keep running. A bot would only add replying from Discord, and Remote Control already covers steering. [est: Discord behaviour from memory, not checked against Discord's docs]

Everything on the box sends through [`box/notify.sh`](box/notify.sh). Each message starts with your mention and `[xray box]`, then the title and the box's hostname, then the last 20 lines of the log in a code block. It was tested on the Mac in dry-run mode only (1 Dec 2026), not against a real webhook.

```
box/notify.sh "Stage 2 HaWoR crashed" /path/to/job.log
some_command 2>&1 | box/notify.sh "Claude finished"
```

| What goes wrong | How it's caught |
|---|---|
| A job crashes | Each job runs through a wrapper that calls `notify` when it exits with an error. Works with or without Claude |
| Claude is stuck waiting, or has finished | Claude Code hooks: `Notification` (waiting on you) and `Stop` (finished or gave up) run `notify` |
| The box dies or freezes | Can't be reported from the box. It pings an outside monitoring service every few minutes, and that service alerts when the pings stop. Healthchecks.io can post to Discord [est, not checked] |
| The box sits idle and keeps billing | A check that calls `notify` when the GPU has shown 0% use for 30 minutes |

**One-time setup, by you** (menu names from memory [est]):
1. In Discord, use a server you own (create one if needed). Server Settings → Integrations → Webhooks → New Webhook, pick a channel, then Copy Webhook URL.
2. Get your user ID so the alert pings you: User Settings → Advanced → turn on Developer Mode, then right-click your name → Copy User ID.
3. On the Mac, one file outside the repo, locked with `chmod 600`, holds every secret a box needs. **Which file is Proposed, not agreed.** This doc first named a new file, `~/.xray-box.env`. It was never created. `~/xray-rebuild.env` already exists, so the doc now uses it, but it holds more than a box needs: the ARCTIC, SMPL-X and MANO account passwords and a Mac-only path, as well as the Hugging Face token. Section 6 says to keep a box's secrets to the Hugging Face token, the webhook and the Claude login. One file is simpler; a separate box-only file keeps three account passwords off rented machines. As of 1 Dec 2026 the file lacks the two Discord lines and the Claude token. Add:
   ```
   DISCORD_WEBHOOK_URL=...
   DISCORD_USER_ID=...
   CLAUDE_CODE_OAUTH_TOKEN=...    # from claude setup-token (section 6)
   HF_TOKEN=...
   ```
4. For each new box: `scp ~/xray-rebuild.env ubuntu@<ip>:~/xray/.env`. Test it with `~/xray/box/notify.sh "test"`.

Never paste these values into chat or commit them. Anything on the box, Claude included, can read the `.env`. If the webhook URL leaks, anyone can post to that one channel: delete the webhook and make a new one.

## 8. Who does what

| You | Claude |
|---|---|
| Lambda account, budget, choosing and launching boxes (U4) | The setup script, environments, run scripts, the `notify` script and its wrappers |
| Adding your SSH key | SSH into the box and set it up once the key works |
| `claude setup-token` once, into `~/xray-rebuild.env` | Running in `tmux`, checkpointing, pulling results back |
| The Discord webhook and your user ID in `~/xray-rebuild.env`, copied to each box with `scp` (section 7); the heartbeat service sign-up | Wiring hooks, heartbeat pings and the idle check to `notify` |
| Terminating the box | The pre-termination checklist (section 4, step 6) |

## 9. Open

- Which GPUs Lambda offers, and in which regions.
- Confirm the Lambda details marked [est] above.
- Heartbeat service: not chosen.
- Whether stage 5 needs training at all. That decides whether the prior-training box exists.

## 10. First box, as built (1 Dec 2026)

What was actually done, as opposed to what sections 1 to 9 propose. Figures tagged **[bench]** were read off this box.

**The box.**

| | Observed [bench] | The proposal said |
|---|---|---|
| Card | A100-SXM4 40 GB (`gpu_1x_a100_sxm4`), us-east-1 | A6000 48 GB for the first box (section 3). The A100 costs about 1.8× as much per hour [calc] |
| Image | GPU Base 22.04: Ubuntu 22.04.5, driver 580.196.07, CUDA 13.0 toolkit in `/usr/local/cuda` (not on `PATH`), GCC 11.4, Python 3.10.12, Docker 29.9 with the NVIDIA container toolkit | GPU Base 22.04 |
| Machine | 30 CPU cores, 216 GiB RAM, 497 GiB root disk | 512 GiB root disk |
| User | `ubuntu`, passwordless `sudo`, not in the `docker` group (the scripts call `sudo docker`) | `ubuntu` [est] |
| Filesystem | `shao`, mounted at `/lambda/nfs/shao`, attached at launch | A small filesystem |
| Account | The instance page says it was created by another person's Lambda login, not the user's. The box's `authorized_keys` holds only the user's key [bench]. Not checked, and assumed: that anyone on that Lambda account can attach the filesystem to another instance, or relaunch with their own key | — |

**What is on it.**

| Piece | State | How it was checked |
|---|---|---|
| Base layer ([`box/setup.sh`](box/setup.sh)) | Done | Run again after it had finished: exits 0, still one cron line and one `.bashrc` line |
| Job wrapper ([`box/run_job.sh`](box/run_job.sh)) | Done | A command made to exit 7: the wrapper kept the log, tried to alert, and exited 7 |
| Idle-GPU check ([`box/idle_check.sh`](box/idle_check.sh), cron every 5 minutes) | Done | It fired at 30 and 60 idle minutes during the build |
| Alerts | **Not working yet.** No webhook URL or user ID on the box, so every alert above was attempted and not sent. Only the dry-run payload was checked | `NOTIFY_DRY_RUN=1` |
| Claude Code | Installed (2.1.334). **Not signed in** | `claude --version` |
| Env file `~/xray/.env` | Not on the box at the end of 1 Dec. The user copied it on 2 Dec (section 11) | — |
| HaWoR environment ([`box/components/hawor/`](box/components/hawor/)) | Built, as the first candidate. Building it does not choose it | `check.sh`: torch 1.13.0+cu117 sees the A100; `droid_backends` imports; lietorch, torch-scatter and PyTorch3D each ran an operation on the GPU. Separately: the hand detector loaded and ran on the GPU, and `hawor.ckpt` loaded (671 tensors), through the same mounts `demo.py` uses. Rerun and passed on the final image |
| HaWoR weights | On the filesystem, 5.1 GiB, six files | File sizes listed after download |
| MANO files | On the filesystem at `licensed/mano/` (`MANO_RIGHT.pkl`, `MANO_LEFT.pkl`), copied from the Mac's `mano_v1_2.zip` after the user agreed | File sizes match the zip's |
| HaWoR on its own demo video | **Runs end to end**: detection and tracking, hand estimation, masked DROID-SLAM, Metric3D scale, infiller, overlay video. 135 s for a 4 s clip (121 frames, 1920×1080) from a cold start | Exit code 0. Four frames of the overlay viewed: both hand meshes sit on the hands. The saved arrays are finite and shaped 2 hands × 121 frames. No error was measured: the demo clip has no ground truth |
| I2 | **Passes as written** ("runs on its own demo video and writes our data format"), with limits. [`demo_headless.py`](box/components/hawor/demo_headless.py) wraps HaWoR's unchanged `demo.py`; [`to_clip.py`](box/components/hawor/to_clip.py) converts its files to the per-clip format in [`pipeline/clipdata.py`](pipeline/clipdata.py) (Proposed, version 0). The limits: the format is a first draft the user has not reviewed; the clip is still in the SLAM frame, not the gravity frame section 3.1 asks for (I7); the focal length is HaWoR's default of 600 px, not an estimate; observed/inferred is per hand, not per joint | The validator passes the clip and rejects a deliberately broken copy. The reprojection check passes: on frames where the detector saw a hand, the projected 3D joints sit inside the detector's box on 100% of them (112 left, 73 right), median overlap 0.46 and 0.53. With left and right swapped the same check gives 0%. This shows the files agree with HaWoR's own detector, not that the hands are accurate |
| Every other candidate, the datasets, the heartbeat | Not started | — |

**Layout.**

| Where | Path | Holds |
|---|---|---|
| Root disk (erased at terminate) | `~/xray/box` | These scripts, copied from the Mac with `box/push.sh` |
| | `~/xray/.env` | Secrets. Never on the filesystem |
| | `~/xray/logs`, `scratch`, `datasets`, `src` | Job logs, temporary files, datasets, source checkouts |
| | Docker's own storage | Built images (HaWoR's is 21.9 GiB unpacked) |
| Filesystem (kept) | `/lambda/nfs/shao/xray/weights` | Model weights; `weights/hf` is the Hugging Face download cache |
| | `…/images` | Built Docker images, saved compressed, so a later box loads instead of rebuilding |
| | `…/licensed` | MANO, SMPL-H, SMPL-X files |
| | `…/outputs`, `checkpoints`, `wheels` | Per-clip outputs, training checkpoints, built wheels |

**Containers, not shared wheels (Proposed).** This was Claude's choice during setup, not something the user agreed. Each component gets its own Docker image built from the CUDA version its repo was tested with (HaWoR: CUDA 11.7, on a host whose toolkit is 13.0). The saved image on the filesystem does the job section 5 gave to "built wheels". The cost: images are large (6.9 GiB saved for HaWoR, against the 5 to 20 GiB section 5 guessed for all wheels together), so the filesystem budget in section 3 needs redoing once more components exist.

**Measured times and sizes [bench].**

| Step | Time | Note |
|---|---|---|
| HaWoR weights download | 91 s for 5.1 GiB | Hugging Face and Google Drive |
| torch-scatter | 714 s | Compiled from source: pip did not take the prebuilt wheel |
| `pip install -r requirements.txt` (PyTorch3D, mmcv) | 252 s | |
| DROID-SLAM (`droid_backends`, lietorch) | 903 s | The slowest step |
| Image export | 213 s | |
| Whole image from nothing | about 37 min [calc: sum of the step times] | Before saving it to the filesystem |
| Saved image | 6.9 GiB compressed | 21.9 GiB unpacked |
| Loading the saved image back | 65 s | Run on this same box, where Docker already had the layers. A fresh box will take longer; not measured |
| Filesystem in use after this | 12 GiB | Weights 5.1, image 6.9 |
| HaWoR on its demo clip | 135 s | 4 s of video, 121 frames at 1920×1080, cold start, overlay rendered in software. About 34 s of box time per second of video [calc], on one clip |
| Launch to HaWoR environment verified | about 80 min | Includes one failed build (20 min) and waiting on SSH access. The estimate for a first box was 2 to 4 h for all components; this is one |

**What went wrong, and the fix.**
- **HaWoR's demo assumes a screen.** It ends by opening an interactive Qt window, which crashes on a box. Its headless mode still opens an X11 OpenGL context, and the host's NVIDIA driver is the headless package with no OpenGL or EGL libraries, so the GPU can't render either. Fix: a virtual display (`xvfb-run`) with software OpenGL inside the image. Fine for a 121-frame overlay; not timed on long clips. Installing `libnvidia-gl` on the host would give GPU rendering and was not tried.
- **`xvfb-run` hung as the container's first process**, for nine minutes until killed. Fix: `docker run --init`.
- **HaWoR's validity flag can't tell seen from invented.** In the demo, `pred_valid` is true for 121 and 120 of 121 frames. Read from HaWoR's own files [bench]: the left hand was detected in 112 frames and filled in 9; the right hand was detected in 73, filled in 47, and has no estimate at all in 1. So 47 of the right hand's 121 frames are the infiller's invention and are flagged the same as the rest. I4 lists a patch to HaWoR for this. No patch was needed: the pre-infill information is still on disk (`frame_chunks_all.npy`, `model_tracks.npy`) and `to_clip.py` reads it into a per-frame source code (detected, interpolated box, infilled, missing).
- **A frame with no estimate is a hand at the world origin.** HaWoR leaves it as zeros. `demo.py` hides this by not drawing the last frame. The clip format stores NaN there, and the validator rejects zeros.
- **The focal length is a default, not an estimate.** `est_focal.txt` holds 600 because HaWoR writes its fallback there when no `--img_focal` is given. The hands still line up in the overlay, presumably because HaWoR fits them through the same assumed camera (inferred, not tested with another focal length), but depths and the metric trajectory depend on it. Real clips need the camera's actual focal length (U2).
- **The reprojection check first failed on a correct hand.** 15 left-hand frames had the hand hanging off the bottom of the image; the detector's box stops at the edge and the 3D joints don't. The check now compares only the in-image part. The threshold was not loosened.
- **The build replaced PyTorch.** HaWoR's `requirements.txt` leaves most packages unpinned. Today's releases of some of them need a newer torch, so pip swapped torch 1.13.0+cu117 for torch 2.14 built for CUDA 13, and DROID-SLAM then refused to compile against CUDA 11.7. Fix: a pip constraints file holding torch, torchvision and numpy, plus a build step that fails at once if torch has moved. Expect the same from every older research repo.
- **The idle check counts a compile as idle.** It only reads GPU utilization, and a CUDA compile uses the CPU. During builds its alerts are false alarms.
- **This image can't run on an H100.** CUDA 11.7 has no `sm_90` target. It is for A100 and A6000 boxes.

**Results.** On the filesystem at `outputs/hawor/demo-video_0/`, with the box's job logs (the source of the [bench] figures here) at `logs/box-20261201/`; the overlay, the input, `hawor_pred.npz` and the converted clip (`clip/`) are also on the Mac in `vision-pipeline/outputs/hawor-demo/` (gitignored).

**Next**, by the order in section 2: the eval harness (I3). Section 11 has what was done on it the following night. (This paragraph first said I3 was waiting on dataset logins; DexYCB and OakInk2 turned out to need none. Only ARCTIC does.)

## 11. Night of 1 to 2 Dec 2026: the eval harness and a second candidate

Same box as section 10, left running overnight with the user's agreement. Figures are **[bench]** unless tagged.

**What was added on the box.**

| Piece | State | How it was checked |
|---|---|---|
| Env file `~/xray/.env` | Copied by the user. No Discord lines in it, so alerts are still off | Variable names listed, values not read |
| DexYCB, the 8 test subjects of split s0, without depth | On the root disk, 45 GiB. Open download, no login was needed | The index has 78,768 labelled frames, the toolkit's own count |
| DexYCB eval environment ([`box/datasets/dexycb/`](box/datasets/dexycb/)) | A small CPU-only Python environment with the HaWoR authors' fork of the DexYCB toolkit | Its evaluator ran on our predictions |
| Metric code ([`pipeline/metrics.py`](pipeline/metrics.py), [`pipeline/world_metrics.py`](pipeline/world_metrics.py)) | PA-MPJPE, root-relative error, AUC; W- and WA-MPJPE; camera trajectory error | Matches FreiHAND's alignment to 1e-13 mm on synthetic data, and the authors' toolkit to three decimals on 77,004 real frames. World metrics tested on synthetic trajectories with a known scale error, drift and gap |
| OakInk2 sample: 8 sequences, 12 GiB ([`box/datasets/oakink2/`](box/datasets/oakink2/)) | On the root disk, with ground truth and egocentric videos extracted | Ground-truth joints drawn on 16 frames sit on the hands |
| MINT environment ([`box/components/mint/`](box/components/mint/)) | Built as the second hand candidate, 3.4 GiB saved. Nothing compiled: PyTorch 2.8 wheels on plain Ubuntu | Ran on an OakInk2 sequence and its output converted to the clip format |
| MINT checkpoint | On the filesystem, 4.3 GiB, SHA-256 matches the repo's own | `sha256sum --check` |

**Results** are in [xray-rebuild-project.md](xray-rebuild-project.md), Stage E: the DexYCB reproduction, and the OakInk2 pilot rows.

**Where I3 stands** ("reproduces a published number within a stated tolerance"):
- **The metric code is verified.** It matches the HaWoR authors' own toolkit to three decimals on 77,004 DexYCB frames.
- **With ground-truth boxes (the protocol as first written), the published row is missed on the two occlusion bins.** 4.52 against 4.76 mm (inside the 0.25 mm band); 4.77 against 5.03 and 4.75 against 5.07 (outside it by 0.01 and 0.07). All three are lower than the paper.
- **With HaWoR's own detector (variant (a)), all three figures are reproduced:** 4.74, 5.09 and 5.02 against 4.76, 5.03 and 5.07, each within 0.06 mm, on the 94.8% of frames the detector covers. The first-written protocol had the box source wrong. The variant took 2.5 hours of GPU, not the 75 minutes the miss policy assumed.
- **Not written:** the ARCTIC loader (needs the user's login to be used by a script, which waits for their go-ahead) and a published-number check on OakInk2 (no published row exists for it).
- **So I3 passes for DexYCB:** a published number is reproduced within the stated tolerance, under a protocol that differs from the first-written one in one named respect (the box source), with both runs on record. The other datasets I3 lists are not covered.

**Measured times and sizes.**

| Step | Time | Note |
|---|---|---|
| DexYCB download and unpack, 8 subjects | 43 min | About 5 min per 12 GiB subject, most of it checking and unpacking the archive |
| HaWoR on DexYCB, detector boxes | 9,059 s for 93,264 frames | About 10 frames/s; includes detection on every frame, and the GPU was shared for the first hour |
| HaWoR on DexYCB, ground-truth boxes | about 14 frames/s | 77,004 frames, about 90 min of GPU. Running four copies at once gave no speed-up: the GPU was the limit |
| Occlusion ratios for 78,768 frames | 4 min on 26 cores | The authors' single-process loop was not timed |
| OakInk2 sample download and unpack | 105 s | 12.6 GiB from Hugging Face |
| HaWoR on one OakInk2 sequence (850 frames) | 534 s | Full pipeline with SLAM and the overlay, GPU shared with another job |
| MINT on the same sequence | 97 s | Model load included, GPU shared |
| MINT image build | about 6 min | |

**What went wrong, and the fix.**
- **A box built from ground-truth joints can be empty.** DexYCB labels the hand in all 8 cameras, including ones where it is out of view. The first full run crashed there. The protocol was amended to the authors' own rule (at least 2 joints in the image), and the amendment's effect was measured (project doc).
- **Indexing a compressed `.npz` in a loop.** `np.load(...)[key][i]` decompresses the whole array on every access. It made inference slow and ran the occlusion pass out of memory (224 GiB). Fix: read each array once.
- **A worker pool whose start-up fails hangs silently.** Python's multiprocessing restarts a worker whose initializer raises, forever. Fix: run the initializer once in the parent first.
- **FreiHAND's eval code installs packages by itself.** If `open3d` is missing it runs `pip install open3d-python`, a 2018 build that does not load on Python 3.10. Fix: install `open3d` (and the system EGL library it needs) beforehand.
- **DexYCB's calibration files carry a Python-only YAML tag** that safe loaders reject. Fix: drop the tag; the tuple it marks is not needed.
- **MINT's README leaves out `chumpy`,** which loading the official MANO files needs. Added to its image.
- **A 30-pixel "offset", only partly explained.** HaWoR's hands on OakInk2 first looked shifted against the ground truth. One real mistake was found: projecting a prediction through the ground-truth intrinsics instead of its own. The rest was put down that night to HaWoR's fingers being shorter. **That part was wrong** (corrected 2 Dec): HaWoR's hand measures slightly longer than the ground truth on the one sequence checked (177 mm wrist to middle fingertip against 172 mm), and an independent 2D detector sits the same few pixels from the projected ground truth as HaWoR does. See the project doc, Stage 6, limits.

## 12. 2 Dec 2026, daytime: what was added to the box

- **New on the box's own disk (lost if the instance is terminated; all re-creatable):**
  - `~/xray/licensed_local/`: SMPL-H (`smplh/`) and SMPL-X (`models/smplx/`), uploaded from the Mac's `~/Downloads/xray-models/`. Kept off the shared filesystem on purpose. Re-upload is about 2 GB and took about 10 minutes from the home connection [bench].
  - `~/xray/envs/geocalib/`: a uv environment with GeoCalib and `requests`. It is also what runs the ARCTIC downloader.
  - `~/xray/datasets/arctic/`: metadata, raw ground-truth sequences and mocap (807 MB), plus every 20th cropped-image zip (17 sequences).
  - `~/xray/datasets/oakink2/`: now 24 sequences, the object scans (`_x_object_raw`, `_x_object_repair`) and the task annotations (`_x_program`).
  - `~/xray/scratch/oakink2/<sequence>/`: `body_gt.npz` and `obj_gt.npz` beside `gt.npz`; `~/xray/scratch/body_in/`: the body candidate's inputs and outputs.
  - `~/xray/scratch/arctic/<subject>__<sequence>/`: undistorted video, ground truth and clips for the ARCTIC sample. `~/xray/scratch/body_in/` now holds the ARCTIC body runs; the OakInk2 ones were moved to `~/xray/scratch/body_in_oakink2/`.
- **New on the shared filesystem:** `images/xray-omniegocap-fdcbd4a.tar.zst`, `weights/omniegocap/omniegocap.pt`, per-frame depth and the small results for the pilot sequences under `outputs/oakink2-pilot/` and `outputs/arctic-pilot/`.
- **Third image:** `box/components/omniegocap/` (CUDA 11.8 devel base, torch 2.7.1+cu118, theseus from source). Built in 12 minutes [bench]. The first attempt failed because the deadsnakes PPA returned 503; Python 3.11 now comes from uv's standalone build.
- **Things that went wrong and what they taught:**
  - **The ARCTIC download looked like a wrong password and was not.** A downloader written with `urllib` got the site's sign-in page back at status 200 for a correct login; the same login works through `requests`, the client ARCTIC's own script uses. The user was told their password was wrong on that evidence. A control (the MANO and SMPL-X logins from the same file, through the same code) is what showed the fault was the client. **Check the tool against a known-good case before blaming the input.**
  - **ARCTIC's own script sends the password with certificate checking off** (`verify=False`). `box/datasets/arctic/fetch.py` keeps it on.
  - **A plane fit took minutes instead of seconds** because `np.linalg.svd` on an (N, 3) matrix builds an N by N matrix unless `full_matrices=False`.
  - **`grep` in a pipe hides a job's progress** until it exits; the depth job looked stalled for five minutes and was fine.
  - **Files written from inside a container belong to root**, so a later job run as `ubuntu` cannot write beside them. Write to a separate folder or use `sudo`.
- **Measured times on the A100** [bench]: Metric3D depth about 2 frames a second when the GPU is shared; HaWoR 4 to 5 minutes per 700 to 1,100-frame clip this time (about 9 minutes on the first night; the difference is not explained); OmniEgoCap about 30 s per clip alone, several minutes when sharing the GPU with depth.

## 13. Evening of 2 Dec 2026: the object-pose image

- **Fourth image:** `box/components/foundationpose/` (FoundationPose a1b694b on the authors' image `wenbowen123/foundationpose`; only `mycpp` is compiled). 32 GB on disk [bench]. It is on the box's own disk only, not saved to the shared filesystem; `build.sh` rebuilds it.
- **Weights:** `$XRAY_FS/weights/foundationpose/weights` (refiner `2023-10-28-18-33-37`, scorer `2024-01-11-20-02-45`), fetched from the Google Drive folder the README links with `~/.local/bin/gdown --folder`. The uv environments on the box have no `pip`; `gdown` was installed for the `ubuntu` user.
- **New on the box's own disk:** `~/xray/scratch/<set>/<sequence>/obj_pose_fp_<depth>[_reinit].npz` (root-owned, see below), `~/xray/scratch/arctic_meshes/` (each ARCTIC object split into its two halves, in metres), `obj_gt.npz` and `depth_metric3d.npz` for the ARCTIC sample. Pose files are copied to `outputs/<set>-pilot/` on the shared filesystem.
- **Things that went wrong and what they taught:**
  - **Docker needs `sudo` on this box**, so everything the container writes is root-owned. Remove or replace it with `sudo`; a plain `rm` fails and a batch that skips existing outputs will then keep a truncated test file.
  - **trimesh 4.2 loaded ARCTIC's textured mesh with a blank 2 by 2 texture.** The split script sets the image from `material.jpg` by hand and checks its size after export. A pose network fed a blank texture would have run without error.
  - **ARCTIC's videos open on a near-black frame**, and the first object-pose run registered most objects on it. Look at the first frame of a new dataset before running anything on it. The files from that run were deleted.
  - **The ARCTIC object ground truth swung the wrong half of every hinged object** (part labels read the wrong way round). A run with depth drawn from the ground truth cannot catch a ground-truth error; drawing the ground truth over the video did. Do that for every new dataset before any run is scored.
  - **Six runs starting at once ran one out of GPU memory** (40 GB card); it skipped one sequence without stopping. Stagger the starts and check for missing outputs afterwards.
  - **A long wait over one `ssh` call died** (exit 255) while the jobs on the box carried on in tmux. Check the box before assuming a job failed.
- **Measured times on the A100** [bench]: six FoundationPose runs sharing the GPU took about 2 h 45 min for 24 OakInk2 sequences (about 70,000 object-frames each); one run alone tracks a 640-frame, 4-object sequence in about 2 minutes.

## 14. 3 Dec 2026: DexYCB sensor depth

- **Depth images added for subjects 03 and 04** with `box/datasets/dexycb/fetch_depth.sh 03 04` (`fetch.sh` leaves depth out). Each subject's archive is 12 GB and downloads again in full; about 58,000 depth images per subject [bench]. Drive did not hit its quota.
- **New on the box's own disk:** `~/xray/scratch/dexycb_obj/<subject>__<sequence>__<serial>/` (ground truth, `depth_metric3d.npz`, `obj_pose_fp_<depth>.npz`; 320 folders) and `~/xray/scratch/dexycb_meshes/`. The pose files, ground truth and score JSONs are also in `$XRAY_FS/outputs/dexycb-pilot/` and on the Mac in `outputs/dexycb-pilot/` (64 MB); the Metric3D depth files are only on the box's disk.
- **Things that went wrong and what they taught:**
  - **`run_pose.py` given many videos in one process grows by about 0.8 GB of RAM per video** and the kernel killed workers at about 57 GB (`sudo dmesg | grep -i "killed process"`). The filtered log shows nothing when that happens: the count of outputs was the only sign. `run_objpose.sh` now starts a fresh process every 16 videos. The leak itself is not found. After the change to take several sequences, one OakInk2 sequence was rerun from `video.mp4` and matched its stored poses to 1 mm.
  - **The brightness rule from ARCTIC rejected half of DexYCB**, whose black table puts the whole-image mean under the threshold. A first test registered nothing. It is now `--min_bright`, set to 0 for DexYCB.
  - **The dataset's hand occludes more than our drawn tubes.** DexYCB's label image is used for which object pixels are visible.
- **Measured times on the A100** [bench]: four pose workers sharing the GPU with two Metric3D processes took about 3 h for 320 videos with sensor depth; no-depth took about 2 h 50 min; Metric3D depth for 320 videos (about 23,000 frames) about 5 h 30 min alongside.

## 15. 4 Dec 2026: the lost-test reruns

- **Three more sensor-depth runs on DexYCB**, each through `box/datasets/dexycb/run_objpose.sh sensor <workers>` with `XRAY_POSE_TAG` and `XRAY_POSE_ARGS`: `lost_through` (`--lost through --lost_thr 0.16`), `lost_cover` (`--lost cover --lost_thr 0.26`) and `every` (`--every_frame --only_grasped`). Outputs are `obj_pose_fp_sensor_<tag>.npz` beside the earlier pose files, copied to `$XRAY_FS/outputs/dexycb-pilot/` and the Mac.
- **Subject 03 is only partly rerun for the two lost tests** (91 and 83 of 160 videos). The test is scored on subject 04, so the runs were stopped and restarted with `XRAY_POSE_ONLY=subject-04`, a new filter in the script. All 160 subject 04 videos are done for all three runs; `every` has all 320.
- **Things that went wrong and what they taught:**
  - **With eight workers on the GPU some videos failed with CUDA out-of-memory errors** (at least ten, logged per video and skipped; the worker count is the likely cause, not checked). Rerunning the same command fills the gaps, since finished videos are skipped.
  - **Copying a new `run_objpose.sh` over the one a running job was reading broke that job** (bash reads a script as it goes; it stopped with a syntax error at the `done` line after its current chunk). Do not replace a script on the box while a run started from it is alive.
  - **`pkill -f <pattern>` inside an ssh command kills the ssh shell itself**, because the pattern is in its own command line. Put the kill in a script file on the box and run that.
- **SAM 2 object masks for subject 04** (`box/components/sam2/object_masks.py`, in the `~/xray/envs/sam2` environment, no container): `obj_masks_sam2.npz` in each of the 160 video folders, about 25 min on two processes [bench]. The video folders were root-owned (written from the container), so they were given to `ubuntu` with `sudo chown` first. Two more pose runs use them, tags `sam_through` and `sam_cover`.
- **Measured times on the A100** [bench]: with all eight workers sharing the GPU, about 36 videos an hour per two-worker lost-test run; the every-frame run (grasped object only) about 55 videos an hour on four workers.

## Sources

- Claude Code docs, read 1 Dec 2026: [authentication](https://code.claude.com/docs/en/authentication.md), [remote-control](https://code.claude.com/docs/en/remote-control.md), [permission-modes](https://code.claude.com/docs/en/permission-modes.md), [headless](https://code.claude.com/docs/en/headless.md), [troubleshoot-install](https://code.claude.com/docs/en/troubleshoot-install.md).
- Repo VRAM and CUDA figures: [xray-rebuild-project.md](xray-rebuild-project.md), "Stages 1 to 4: which need NVIDIA", checked 29 Nov 2026. Sources in [research/bibliography.md](research/bibliography.md).
