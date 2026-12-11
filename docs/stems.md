# Voice isolation — आवाज़ और music अलग

Editor → **Audio** tab → **🎚 आवाज़ और music अलग करें**, and in the Library the **🎚** button on a song, sound or video.
One recording becomes two parts: the spoken voice, and everything else (music, background noise). Each part then has its
own slider — keep only the voice, keep only the music (karaoke), or any mix in between. The preview plays the parts live;
the render uses the same levels. The voice polish (preset, EQ, voice character) is applied to the voice part only.

From the Library the two parts become two new items, “… — सिर्फ़ आवाज़” (Sound) and “… — सिर्फ़ music” (Music); the
original is not touched.

## Three ways (API & Keys → “आवाज़ और music अलग कहाँ हों”, `STEMS_ENGINE`)

| Way | Quality | Speed | Cost | Needs |
|---|---|---|---|---|
| Demucs on this server (`local`) | best | ≈ the recording's length on 16 cores | free | image built with `WITH_STEMS=1` |
| Demucs on fal.ai (`fal`) | best | seconds | ~$0.0007 / second of audio | fal.ai key |
| Basic (`basic`) | fair — a faint shadow of the voice can stay in the music | seconds | free | nothing (uses DeepFilterNet when present) |

`auto` (default) takes the first one that is possible here. If an AI way fails, the job falls back to Basic and says so.

## Turn on Demucs on this server

1. `df -h /` — keep at least 8 GB free (PyTorch ~2 GB, the model ~80 MB is downloaded on first use).
2. `cd /srv/studio/vividora && nano .env` → add `WITH_STEMS=1` → save.
3. `git pull && docker compose --profile tunnel up -d --build && docker compose ps` (10–15 minutes the first time).
4. API & Keys → “आवाज़ और music अलग कहाँ हों” → *Auto* or *Demucs इसी server पर*.

Undo: remove `WITH_STEMS=1` from `.env` and run step 3 again.

## How Basic works

The voice part is the DeepFilterNet-cleaned voice (from upload, or made for the job with no limit on how much noise it removes).
The music part is the original minus that voice, lined up in time (±60 ms) and matched in level second by second.
Without DeepFilterNet installed the voice part is only a band-limited centre of the recording and the music keeps most of the voice.

Settings: `STEMS_MODEL` (default `htdemucs`), `STEMS_DF_ATTEN` (default 100 dB), `PRICE_STEMS_FAL_SEC` (cost estimate).
