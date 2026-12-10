export const APP_URL =
  process.env.NEXT_PUBLIC_APP_URL ?? "https://app.audioreconstruction.org"

export const GITHUB_URL =
  "https://github.com/rohan-prasen/audioreconstruction"

export const PYPI_URL = "https://pypi.org/project/audioreconstructor/"

export const TWITTER_URL = "https://x.com/@RohanPrasen"

export const PORTFOLIO_URL =
  process.env.NEXT_PUBLIC_PORTFOLIO_URL ?? "https://rohanprasen.dev"

export interface ListeningScene {
  number: string
  id: string
  title: string
  shortTitle: string
  stripCaption: string
  heading: string
  body: string
  detail: string
  image: string
  imageAlt: string
  objectPosition?: string
}

export const LISTENING_SCENES: ListeningScene[] = [
  {
    number: "01",
    id: "scene-dance-floor",
    title: "The Dance Floor",
    shortTitle: "Dance Floor",
    stripCaption: "Live brass & room acoustics",
    heading: "A saxophone phrase you know by heart.",
    body: "A record sleeve used to open into a whole room: brass horns echoing off wood walls while couples danced salsa across the floor. That feeling never belonged to the vinyl itself; it belonged to how deeply people listened.",
    detail: "Why a favorite recording is worth carrying with you.",
    image: "/assets/plates/scene-01-photo.png",
    imageAlt:
      "Warm wood-paneled ballroom where a musician plays a brass saxophone near vintage horn speakers while couples dance salsa.",
    objectPosition: "center 32%",
  },
  {
    number: "02",
    id: "scene-metro",
    title: "The Metro",
    shortTitle: "Metro + USB-C DAC",
    stripCaption: "Phone, pocket DAC & wired cans",
    heading: "A pocket library on an ordinary commute.",
    body: "An MP3 makes it effortless to carry hundreds of tracks on a phone. Plug in a pocket USB-C DAC and wired headphones when the train fills up, reconstruct the track into a FLAC when you want to hear more of it, and listen without a subscription gating your own music.",
    detail: "Compact MP3 to carry. Reconstructed FLAC on demand.",
    image: "/assets/plates/scene-02-photo.png",
    imageAlt:
      "Evening metro commuter wearing wired over-ear headphones connected through a compact black USB-C DAC dongle to a smartphone.",
    objectPosition: "center 78%",
  },
  {
    number: "03",
    id: "scene-home",
    title: "The Home System",
    shortTitle: "Home Hi-Fi",
    stripCaption: "Dedicated amp & speakers",
    heading: "Bring the same file home to your speakers.",
    body: "Use music you already have. Keep the file you make. The reconstructed 44.1 kHz / 16-bit FLAC plays cleanly on a dedicated stereo amplifier and bookshelf speakers, a portable DAP, or the player already on your phone.",
    detail: "Standard 44.1 kHz / 16-bit stereo FLAC you keep forever.",
    image: "/assets/plates/scene-03-photo.png",
    imageAlt:
      "Mid-century walnut credenza holding a brushed silver stereo amplifier, turntable, vinyl shelves, and twin walnut bookshelf speakers in warm evening light.",
    objectPosition: "center 55%",
  },
]

export interface SampleClip {
  id: string
  label: string
  description: string
  mp3Href: string
  mp3Filename: string
  mp3Size: string
  flacHref: string
  flacFilename: string
  flacSize: string
}

export const SAMPLE_CLIPS: SampleClip[] = [
  {
    id: "sample-1",
    label: "Excerpt 01",
    description: "Matched MP3 input and reconstructed stereo FLAC from our reference set.",
    mp3Href: "/evidence/clips/sample1_before.mp3",
    mp3Filename: "sample1_input.mp3",
    mp3Size: "189 KB",
    flacHref: "/evidence/clips/sample1_after.flac",
    flacFilename: "sample1_reconstructed.flac",
    flacSize: "2.5 MB",
  },
  {
    id: "sample-2",
    label: "Excerpt 02",
    description: "Download both files and switch back and forth in your own player.",
    mp3Href: "/evidence/clips/sample2_before.mp3",
    mp3Filename: "sample2_input.mp3",
    mp3Size: "189 KB",
    flacHref: "/evidence/clips/sample2_after.flac",
    flacFilename: "sample2_reconstructed.flac",
    flacSize: "1.5 MB",
  },
  {
    id: "sample-3",
    label: "Excerpt 03",
    description: "Same passage, 44.1 kHz / 16-bit stereo FLAC output ready for headphones or speakers.",
    mp3Href: "/evidence/clips/sample3_before.mp3",
    mp3Filename: "sample3_input.mp3",
    mp3Size: "189 KB",
    flacHref: "/evidence/clips/sample3_after.flac",
    flacFilename: "sample3_reconstructed.flac",
    flacSize: "1.5 MB",
  },
]

export const CLI_STEPS = [
  {
    step: "1",
    label: "Install the native ONNX CLI",
    command: "pip install audioreconstructor",
  },
  {
    step: "2",
    label: "Download and verify the model weights once",
    command: "audioreconstructor setup",
  },
  {
    step: "3",
    label: "Reconstruct a track (swap song.mp3 for your file)",
    command: "audioreconstructor enhance --input song.mp3 --output song.flac",
  },
] as const

export const CLI_FULL_SCRIPT = CLI_STEPS.map((s) => s.command).join("\n")
