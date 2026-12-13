# audioreconstruction

<!-- impeccable:product-schema 1 -->

## Platform

web

## Product purpose

**Carry the MP3. Make the FLAC when you need it.**

Our model estimates detail lost during compression and gives you a reconstructed FLAC to keep.

An MP3 makes it practical to carry a music collection on a phone. When a listener wants to revisit a recording, the hosted app runs the audio super-resolution model on their MP3. They can also run it locally through the `audioreconstructor` CLI.

Ownership is part of the appeal. The listener brings their own music and can play the downloaded file wherever they choose. Describe that benefit directly. The approved message makes no commitment about future pricing.

FLAC stores the reconstructed signal losslessly. The model can estimate detail that the MP3 no longer contains, and the listener decides whether they prefer the result. Claims such as “near-lossless,” exact recovery of the master, or an audible improvement on every track would require evidence beyond the output format or a spectrogram.

## Positioning

Portability plus ownership without a streaming lock-in: carry compact MP3 files you already own, run audio super-resolution on demand in the browser or locally via the open-source `audioreconstructor` CLI, and keep the reconstructed 44.1 kHz / 16-bit FLAC to play on any player or setup.

## Operating Context

Listening happens across three everyday contexts — a communal live-music room (dance floor), a mobile commute with a phone, pocket USB-C DAC, and wired headphones (metro), and a dedicated amplifier and speakers (home system). Listeners evaluate audio by downloading the reconstructed FLAC and playing it in their own player on hardware they already trust. Phone file-picker uploads and returning to a queued job in the same browser are first-release requirements.

## Users and their three jobs

**Primary audience.** Audiophiles, audio enthusiasts, and people who care deeply about how their music sounds. They may recognize a familiar saxophone phrase by ear and have little interest in configuring a model. A long-held MP3 collection is one reason to arrive. A single favorite song on a phone is enough.

**Secondary audience.** People who want to try a file and collect the result with minimal explanation. Use familiar words such as *track*, *minutes of audio*, and *download*. Keep the model explanation and visual evidence available to those who want them.

1. **Reconstruct music I care about.** Help me choose supported MP3s, understand my allowance, and tell whether my tracks are uploading, waiting, or being processed.
2. **Judge the result by ear.** Give me a way to compare the input and output on the equipment I trust. In the first release I download the files and use my own player.
3. **Keep the result.** Let me save each finished FLAC under a recognizable filename, including when another track in the batch fails.

## Product surfaces

| Surface | Responsibility | What a visitor can accomplish |
| --- | --- | --- |
| Public site · `apps/www` | Introduce the product through music, explain the MP3-to-FLAC promise, and show a concrete example. | Inspect and download the comparison, go straight to the hosted app, or find the local commands. |
| Hosted app · `apps/app` | Connect the listener to the reconstruction backend. Own sign-in, guest access, allowances, upload, job recovery, and results. | Submit one or several MP3s and collect each completed FLAC. |
| Local CLI · `audioreconstructor` | Run reconstruction on the listener’s own machine after setup. | Install the tool, fetch the model, and reconstruct a first track locally. |

## Visual direction and voice

The public site tells a story about **where listening can happen**. Follow the same affection for music through three scenes.

1. **The dance floor.** A record sleeve introduces a large room, the sound of a saxophone, and people dancing salsa together. The sleeve gives the story a tactile starting point. Show why someone loved being in that room.
2. **The metro.** Move close enough to see the connection between a phone, a pocket USB-C DAC, and a pair of headphones. A listener can carry a small music file and enjoy a considered listening setup on an ordinary journey. This scene carries the portability promise.
3. **The home system.** The same music has a place on a dedicated amplifier and speakers. Give the home listener room in the story while keeping the phone listener equally welcome.

Treat the existing record-sleeve mockup as a visual reference. Its layout is open for review. Keep the people, their surroundings, and the act of listening recognizable. Avoid implying that older recordings are inferior or that expensive equipment is a prerequisite. Photography versus illustration, hardware models, typography, and motion are decisions for the first visual concept.

On **the public site**, use warm, social language. Lead with the music and introduce the model when it helps explain the result. On **the hosted app**, use a calm, precise voice. During a cold start, “Your tracks are queued. You can return to this browser to check on them” answers the listener’s immediate concern. Avoid studio controls that suggest expertise is required, invented progress estimates, and generic AI imagery.

## Landing page and first actions

Make the MP3-to-FLAC purpose and the invitation to try it visible from the beginning. Visitors who already have a track in mind can act immediately. Others can follow the story, inspect the evidence, and choose how to proceed.

- **Toolbar:** `open app` goes directly to the hosted app (configured via `NEXT_PUBLIC_APP_URL`).
- **Main in-page action:** `Give this a try?` takes the visitor to the choice section on the same page.

Present the choices in this order:

1. **Really like it and want to run locally?** Provide copyable installation, setup, and first-track commands. Explain that setup downloads and verifies the model and that the listener substitutes their own MP3 filename.
2. **New here and want to try before making a decision?** Provide an `open app` button leading to the hosted app’s identity choice.

```sh
pip install audioreconstructor
audioreconstructor setup
audioreconstructor enhance --input song.mp3 --output song.flac
```

**Evidence a listener can inspect.** Show a matched input/output spectrogram with the same time span and frequency and intensity scales. Label the track, input bitrate, and which panel is the reconstructed FLAC. Caption the observable difference in that example. Offer the corresponding MP3 and FLAC as downloads so visitors can compare the same passage in their own player. The supplied *Thriller* comparison guides the presentation. Choose a sample suitable for public distribution before publishing the downloads.

## Evidence on Hand

- Matched *Thriller* spectrograms (`media/screenshots/input_mp3_256.png`, `reconstructed_flac.png`, `original_flac.png`, copied into `apps/www/public/evidence/spectrograms/`): 256 kbps MP3 showing a high-frequency cutoff below 20 kHz vs reconstructed 44.1 kHz / 16-bit FLAC extending up to 22 kHz on identical time and dB axes.
- Before/after MP3 and reconstructed FLAC audio clips (`media/samples/clips/sample{1,2,3}_{before.mp3,after.flac}`, copied into `apps/www/public/evidence/clips/`) for download comparison while a final public-distribution-safe track is selected.
- Real CLI package (`audioreconstructor` on PyPI) and open-source repository (`https://github.com/rohan-prasen/audioreconstruction`).
- Absences (do not fabricate): no testimonials, pricing tiers, user counts, or claims of exact lossless master recovery.

## Hosted app journey

**Entry.** Ask a first-time visitor to sign in. Place a clearly visible, one-click **Continue as guest** action alongside the invitation. Explain the practical difference before they choose: guests get **10 audio minutes / 24hrs** and signed-in listeners get **100 audio minutes / 24hrs**. Both use the same model. A returning visitor with an active session goes straight to their workspace.

**Choose tracks.** Support the phone’s file picker and desktop multi-file selection. Show remaining audio minutes and the applicable limits beside the uploader before submission. Identify an unsupported or oversized file by name and explain what the listener can do. The backend determines exact duration and eligibility.

| Hosted limit | Guest | Signed in |
| --- | --- | --- |
| MP3s per batch | 5 | 7 |
| Duration per MP3 | 5 minutes | 7 minutes |
| Size per MP3 | 25 MB | 25 MB |
| Personal allowance | 10 audio minutes / 24hrs | 100 audio minutes / 24hrs |
| Shared network allowance per 24-hour window | 30 audio minutes across guests on the same IP | 300 audio minutes by default across signed-in listeners on the same IP, in a separate pool from guests |
| Queued or running jobs per identity | 1 | 1 |

The window starts when processing first begins. Accepted tracks reserve minutes, completed tracks consume them, and unused reservations are released on failure, expiry, or queued cancellation. Show the lower of the personal and shared network balances as the minutes available to use. Show the personal reset time when available. When the network allowance is tighter, explain why the personal balance can still show minutes and show the network reset time when available. Guests can sign in to use the separate signed-in network allowance. Signed-in access requires a verified email. If verification is needed, prompt the listener to verify their email while keeping them signed in.

**Follow the job.** Distinguish upload, inspection, queued, and processing states. A worker waking up can take roughly 20–60 seconds. Explain the wait and offer cancellation while the job is queued. Show each track’s outcome individually. If two tracks qualify and a third is too long, the first two can proceed and the third gets its own explanation. For temporary service or queue problems, give a clear next action and respect the service’s retry timing.

**Return and collect.** Recover all active and unexpired batches under the identity that submitted them. Signed-in listeners can return from another device; guest jobs belong to the original browser's guest identity. Keep a route back to guest downloads if the visitor signs in. Enable each track’s download as soon as it completes, even while others are queued. Use its recognizable output name, such as `song_reconstructed.flac`, and show when collection expires. Results are available for 24 hours after the job reaches a terminal state. The listener can keep a downloaded file beyond that window.

Use the [frontend API handoff](apps/app/API_HANDOFF.md) for the current service contract, quota rules, and per-file outcomes.

## Product Principles

1. **Lead with listening, not ML jargon.** Talk about tracks, rooms, and sound first; explain the model only where it clarifies what changed.
2. **Prove honestly, let ears decide.** Show matched scales and downloadable files; never claim exact master recovery or guaranteed audible improvement.
3. **Welcome every setup equally.** Treat a phone with a pocket USB-C DAC on the metro with the same care as a dedicated home amplifier.
4. **Respect ownership.** Listeners bring music they already have and keep every FLAC they generate, locally or via the hosted app.

## Accessibility and inclusion

Target WCAG 2.1 AA across the public site and hosted app. Maintain at least 4.5:1 contrast for body text and status labels in both light and dark themes. Provide visible keyboard focus and full keyboard operation, including file selection, identity choice, and downloads. Announce meaningful asynchronous changes to screen readers. Pair status colors with text and give the spectrogram a caption that communicates the observation visually encoded in the plots. Respect reduced-motion preferences and keep every part of the story and both routes usable with motion reduced.

## Design decisions and owner review

Agents can choose responsive layouts, spacing, type sizes, and routine interaction details within these accessibility requirements. Preserve the existing sleeve mockup for reference. Bring the first visual concept to the owner with imagery, typography, and motion shown together across the dance floor, metro, and home scenes. Seek review before changing the agreed calls to action, identity flow, product claims, or release scope.

## First-release success

Assess the release by observing these journeys without coaching:

- **New visitor:** Can explain why they would start with an MP3, what the model gives them, and how to try it. Can find the matched example and compare the files outside the site.
- **Hosted listener:** Can choose guest or sign-in, understand their allowance, submit a batch, identify the outcome for each track, and collect the successful FLACs. On a phone, they can select a file, leave after submission, return to the job in the same browser, save the result, and open it in their own player.
- **Local listener:** Can find the CLI from the landing page, install it, complete setup, and reconstruct a first track using the published commands.

In-browser streaming and A/B playback are planned for a later stage. The first release delivers the listening comparison through downloadable files on the listener’s own setup.
