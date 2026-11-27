# Wiring this listener into the pi agent

This file is for the agent that attaches this listener to the main agent in `~/.pi`. Read it before editing either repo. The listener is already shaped for that attachment.

## Where this checkout stands

This work continues from `~/.pi/vad-code`. The earlier copy is still at `~/python/261127-VAD&transcribe&match&jev-wired&harness-ready/vad-pi-harness-ready`. Edit this checkout.

This directory is its own git repo. The remote is `https://github.com/neopmpmtj/vad-pi-harness-ready.git`. At the copy it was commit `50b9f99` (`first commit`), level with `origin/main`. There is no `.venv` here. From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

`src/transcribe/.env` and `src/jev/.env` were copied. Both are gitignored.

It is not a submodule yet. That is the decided shape, the same way `jev-classifier` is registered in `~/.pi/.gitmodules`. pi-workspace still has `vad-code/testfile.txt` in its index, and that file is gone from disk. `vad-code/` is in `~/.pi/.gitignore` so a shutdown cannot commit this source, or `recordings/`, into pi-workspace. Remove that ignore line in the same pi-workspace commit that adds the gitlink.

`agent/extensions/auto-sync.ts` runs `git add -A` in `~/.pi` on session shutdown and pushes pi-workspace. It does not commit or push this listener repo. Commit and push this repo to GitHub before any pi-workspace commit records a new submodule pin. Otherwise the VPS `git submodule update` cannot fetch that commit.

The VPS has no microphone. The `.env` files do not travel with the repo. An extension under `~/.pi/agent/extensions/` loads on every host, so the listener process starts only when this laptop asks for it.

Run it from this repository, with the virtualenv active:

```bash
python -m vad
```

`SIGTERM` takes the same path as Ctrl+C. The process leaves the microphone and prints `Stopping...`. Start it again by running it again.

## What one phrase prints

`_phrase` in `src/vad/__main__.py` builds one `PhraseResult` after silence, then prints from that value. Each of these lines is flushed, so a pipe reader does not wait on a full buffer. These lines are the input and output slots. They stand in for actions that direct the agent. Replace a line with the action when you wire it. Do not delete a line because it looks like a status message.

- `[3] What time is it?` is the transcript.
- A listed phrase on the next line is one hit. Several hits are printed as a Python list.
- `yes` or `no`, then `confidence 0.86`, is the single-request check. It runs only when no listed phrase hit.
- `[3] No text detected` means the short-clip gate dropped the audio before transcription.
- `[3] Empty transcript` means transcription returned nothing.
- A sentence with no count in front is a failed transcription, or a failed classifier call after the transcript line.

`PhraseResult` holds the same facts: `count`, `text`, `matches`, `answer`, `confidence`, `skip` (`short`, `empty`, or `transcribe`), and `sentence`.

Startup lines stay as they are and are not flushed on purpose: the listening line, `Ready. Room level ...`, and `Stopping...`. `voice started` and `silence` are already gone.

Phrase matching, the short-clip gate, and the single-request check stay on this path. Settings stay in the modules they already live in. The OpenAI key is `OPENAI_API_KEY` in `src/transcribe/.env`. The classifier key and address are `TYPESAFE_API_KEY` and `JEV_API_URL` in `src/jev/.env`.

## The classifier already on the input path

`~/.pi` classifies each user message before the turn. That classifier is `~/.pi/agent/src/jev-classify.ts`. The calendar and reminder hooks share it. Leave it in place.

This repo asks a different question, in `src/jev/classify.py`: whether the transcript is exactly one request. Append that check to the input pipeline after the listener is attached. Another class, a second call, or a gate in front of the turn are all open. Decide that while wiring, from inside pi. Read the `yes`, `no`, and `confidence` lines, or the `answer` and `confidence` fields, as the result of the check.

The listener is a long-running process. An extension under `~/.pi/agent/extensions/` is loaded for every session of that home, including hosts with no microphone. Start the process only when this machine asks for it, and stop it on session shutdown with `SIGTERM`.
