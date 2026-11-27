# Wiring this listener into the pi agent

This file is for the agent that attaches this listener to the main agent in `~/.pi`. The listener is already shaped for that. Nothing under `~/.pi` has been changed.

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
