# Working with the GPU box

Status: **Proposed.** Nothing here has been set up or run.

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
- **The default `ubuntu` user.**
- **Shared filesystems.** Whether one filesystem can be attached to several running instances at once.
- **Instance traffic.** Whether instance (as opposed to filesystem) traffic is charged.
- **The GH200's CPU.** It is ARM (Grace), so the x86 wheels would not carry over.

## 1. Short version

- No box stays on for the project. Rent one for a job, save the results off it, and terminate it.
- Three kinds of job, three kinds of box: perception (stages 0b to 4), training the stage 5 prior (only if we train one), and stage 8 per-clip training.
- Stages 6 and 7, and stage 8's trajectory-optimization branch, run on the Mac.
- The box's own disk is erased when it is terminated. Weights, built wheels, outputs and checkpoints go on a small persistent filesystem; datasets are downloaded to each box (Proposed, section 5). Code goes to git. Results come back to the Mac.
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
| Setup, each later box | Any | 0.5 to 1 | Built wheels and weights already on persistent storage. Add the dataset download, not yet timed |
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
2. **Launch** in that region, with the filesystem attached. Image: **GPU Base 22.04** (Proposed). It has the NVIDIA driver, CUDA toolkit, cuDNN and Docker, with no Python frameworks preinstalled. The Lambda Stack images add a system-wide PyTorch, TensorFlow and JAX that the per-component environments don't use [src: docs.lambda.com/public-cloud/on-demand/, 1 Dec 2026]. 22.04 over 24.04 because Lambda's docs report an apt upgrade error on the 24.04 images (as of December 2025) [src], and because older research repos' CUDA builds tend to expect Ubuntu 22.04's GCC 11 and Python 3.10 [est]. It can only be attached at launch, not afterwards [src: Lambda docs, 1 Dec 2026]. Connect with `ssh ubuntu@<ip>` [est: default user].
3. **Set up** with one script (I1): clone the repo, build each component's environment, reusing built wheels from persistent storage. You copy in the `.env` (section 7).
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
- **On the filesystem:** built wheels, model weights, the MANO, SMPL-H and SMPL-X files, checkpoints, and outputs until they're pulled to the Mac. Outputs are deleted from the filesystem once they're on the Mac.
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
- **Default: `setup-token`.** Run it once on the Mac and put the token in `~/.xray-box.env` (section 7). Every box gets it with the same `scp`, so there is no sign-in per box. Alerts come through Discord, which replaces the phone push Remote Control would give.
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
3. On the Mac, make one file outside the repo, `~/.xray-box.env`, and lock it with `chmod 600`. It holds every secret a box needs:
   ```
   DISCORD_WEBHOOK_URL=...
   DISCORD_USER_ID=...
   CLAUDE_CODE_OAUTH_TOKEN=...    # from claude setup-token (section 6)
   HF_TOKEN=...
   ```
4. For each new box: `scp ~/.xray-box.env ubuntu@<ip>:~/xray/.env`. Test it with `~/xray/box/notify.sh "test"`.

Never paste these values into chat or commit them. Anything on the box, Claude included, can read the `.env`. If the webhook URL leaks, anyone can post to that one channel: delete the webhook and make a new one.

## 8. Who does what

| You | Claude |
|---|---|
| Lambda account, budget, choosing and launching boxes (U4) | The setup script, environments, run scripts, the `notify` script and its wrappers |
| Adding your SSH key | SSH into the box and set it up once the key works |
| `claude setup-token` once, into `~/.xray-box.env` | Running in `tmux`, checkpointing, pulling results back |
| The Discord webhook and your user ID in `~/.xray-box.env`, copied to each box with `scp` (section 7); the heartbeat service sign-up | Wiring hooks, heartbeat pings and the idle check to `notify` |
| Terminating the box | The pre-termination checklist (section 4, step 6) |

## 9. Open

- Which GPUs Lambda offers, and in which regions.
- Confirm the Lambda details marked [est] above.
- Heartbeat service: not chosen.
- Whether stage 5 needs training at all. That decides whether the prior-training box exists.

## Sources

- Claude Code docs, read 1 Dec 2026: [authentication](https://code.claude.com/docs/en/authentication.md), [remote-control](https://code.claude.com/docs/en/remote-control.md), [permission-modes](https://code.claude.com/docs/en/permission-modes.md), [headless](https://code.claude.com/docs/en/headless.md), [troubleshoot-install](https://code.claude.com/docs/en/troubleshoot-install.md).
- Repo VRAM and CUDA figures: [xray-rebuild-project.md](xray-rebuild-project.md), "Stages 1 to 4: which need NVIDIA", checked 29 Nov 2026. Sources in [research/bibliography.md](research/bibliography.md).
