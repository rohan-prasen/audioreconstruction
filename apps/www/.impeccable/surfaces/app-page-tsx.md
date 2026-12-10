---
version: 1
slug: "app-page-tsx"
primary_target: "app/page.tsx"
related_targets: []
---

# Surface Brief: apps/www (Public Landing Page)

- **Scope:** `apps/www/app/page.tsx` and supporting `@workspace/ui` primitives in `apps/ui/src/`
- **Visitor mode:** Persuade
- **Approved comp:** `.impeccable/mocks/comp-3-modern-audio-saas.png`

## Audience, job, and proof

- **Primary audience:** Audiophiles, audio enthusiasts, and music lovers who care deeply about how a track sounds; secondary audience wants to try a song and collect a FLAC cleanly.
- **Jobs:** Understand the MP3-to-FLAC portability promise immediately, inspect honest matched evidence (and download MP3/FLAC clips for critical listening on their own setup), and choose either local CLI (`audioreconstructor`) or the hosted app (`open app`).
- **Evidence on hand:** Real matched *Thriller* 256 kbps MP3 vs reconstructed 44.1 kHz / 16-bit FLAC spectrograms (`public/evidence/spectrograms/`) and three downloadable before/after MP3/FLAC pairs (`public/evidence/clips/`).

## Direction contract

- **THESIS:** Own the promise "Carry the MP3. Make the FLAC when you need it." inside ultra-crisp matte-obsidian hi-fi minimalism — pairing an atmospheric warm amber-indigo shader hero and footer (`@react-bits`) with immediate above-the-fold proof (`@xevrion/compare-slider` over real matched spectrograms) and the three real listening scenes, refusing noisy AI-audio waveform gimmicks and generic icon-card grids.
- **OWN-WORLD:** Deep matte obsidian ground (`#0B0C0E`), hairline-bordered dark-graphite panels (`#14161A`, 1px `rgba(255,255,255,0.08)`), bone-white display and body ink (`#F5F5F7`), disciplined warm amber signal accent (`#E5951A`) plus muted slate secondary text (`#8E929B`), `@coss` Base UI primitives, `@xevrion` tactile motion/code/compare controls, and `@react-bits` SoftAurora shaders anchoring hero and footer.
- **STORY:** A first-time visitor immediately understands why they carry an MP3 and reconstruct a FLAC on demand, sees the below-20 kHz to 22 kHz spectrogram difference and the dance-floor → metro USB-C DAC → home hi-fi story, downloads the matched MP3/FLAC pair to judge by ear, and clicks `Give this a try?` (scrolling to local CLI first, `open app` second) or `open app` directly in the top bar.
- **FIRST VIEWPORT:** Translucent 56px top bar (`Audioreconstruction` mark left, `Story · Spectrogram · CLI` center, crisp white `open app` button right) over an expansive dark hero lit softly by a warm amber-indigo shader; centered bold `Almarai` display headline ("Carry the MP3. / Make the FLAC when you need it."), two-line subcopy, solid white `Give this a try?` button beside `Or install audioreconstructor CLI →`, and directly beneath them the hairline-bordered split showcase panel pairing the interactive matched MP3/FLAC spectrogram slider (left) with the three horizontal listening strips `01 Dance Floor`, `02 Metro + USB-C DAC`, `03 Home Hi-Fi` (right).
- **FORM:** Modern Audio SaaS Standard (canon standing exit, approved by owner from the 3-comp spread), seed:44186ef2a8b760b0.
- **FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.
