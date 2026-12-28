# Visual assets

One palette, one type pairing, one motif: a flat, geometric Raspberry Pi Pico board — green PCB, amber castellated pads, a dark RP2 chip, a BOOTSEL button and straight PCB traces. It is the plugin's brand mark, not a wiring diagram of real hardware.

Every visual is authored as SVG and rasterised only where a platform requires PNG. Each SVG carries `<title>` and `<desc>` elements; the main README adds alt text and a text equivalent for each diagram.

## Inventory

| File | Dimensions | Purpose |
|---|---|---|
| [`banner.svg`](banner.svg) | 1280 × 320 | README hero banner |
| [`social-preview.svg`](social-preview.svg) | 1280 × 640 | Source for the GitHub social preview |
| [`social-preview.png`](social-preview.png) | 1280 × 640 | Upload in GitHub **Settings → Social preview** |
| [`architecture.svg`](architecture.svg) | 1280 × 752 | Plugin architecture diagram used in the README |
| [`routing.svg`](routing.svg) | 1280 × 824 | Task-routing map used in the README |

Plugin icons live with the plugin because `marketplace.json` points at them:

| File | Dimensions | Purpose |
|---|---|---|
| [`pico-sdk/assets/icon.svg`](../pico-sdk/assets/icon.svg) | 256 × 256 | Icon source of truth |
| [`pico-sdk/assets/icon-256.png`](../pico-sdk/assets/icon-256.png) | 256 × 256 | Marketplace icon URL in `marketplace.json` |
| [`pico-sdk/assets/icon-128.png`](../pico-sdk/assets/icon-128.png) | 128 × 128 | Small-size icon, transparent corners |

## Palette

| Token | Hex | Used for |
|---|---|---|
| ink | `#0D1216` | Canvas |
| tile | `#12181D` | Nodes, tiles, chips |
| panel | `#10161B` | Inset cards, alternating table rows |
| stroke | `#2C3A43` | Card outlines, board traces |
| stroke-soft | `#22303A` | Dividers |
| text | `#F2EDE3` | Titles (warm white) |
| body | `#C9D3D9` | Secondary text |
| muted | `#A7B3BA` | Explanations |
| dim | `#7C8B94` | Kickers, captions |
| green | `#35A57E` | Primary accent, flow arrows |
| pcb | `#24805F` | Board fill |
| amber | `#E4B04A` | Castellated pads, non-book markers |
| teal | `#8FB8A8` | File paths, labels, book markers |

Keep these semantics consistent:

- **Green + BOOK** — distilled from the official SDK book.
- **Amber + NON-BOOK** — SDK source tree or an upstream repository, plus hands-on verification.
- **Teal** — file paths, topic labels and secondary accents.

## Type

- **Sans:** `'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif`
- **Mono:** `'Cascadia Mono', 'Cascadia Code', Consolas, 'SFMono-Regular', Menlo, monospace`

No web fonts are loaded. README images render inside an `<img>` element, where external font files would not load anyway; these stacks fall back cleanly on Windows, macOS and Linux. Keep file names and numbers in mono, titles in bold sans (600–700 weight).

## Layout rules

- Canvas width is 1280 px for README-wide art; 56 px side margins; 12–14 px card radii.
- Keep text inside card padding. The longest paths in the diagrams are 44 mono characters at 11–13 px; measure before adding longer file names.
- Minimum text sizes: 10.5 px uppercase micro-labels, 11 px mono paths, 12.5 px body, 15 px and up for labels.
- Flat fills only: no gradients, glows, drop shadows, stock photography or generic illustration.
- Every SVG needs a `<title>`, a `<desc>`, meaningful `alt` text in the README, and a nearby text equivalent (list or table).
- Icons are drawn in a 256 viewBox and must stay recognisable at 128 px. The board shape carries the identity; the PICO / SDK silkscreen is a bonus, not the only cue.
- Keep transparent corners on the icon PNGs and keep the icon's rounded tile (`rx="56"`).

## Text alternatives

Use these when embedding the assets elsewhere; the main README already carries the first four as alt text.

- **banner.svg** — "Banner: ZCode plugin marketplace — pico-sdk. Raspberry Pi Pico-series C/C++ SDK knowledge for RP2040 and RP2350, SDK 2.x through 2.3.1, 9 book digests and 2 integration digests, CC-BY-4.0. Motto: route first, read one digest, state the chip."
- **social-preview.png** — "Social preview card. Repository zcode-plugins, ZCode plugin marketplace. Plugin pico-sdk: Raspberry Pi Pico-series C/C++ SDK knowledge, distilled. Supports RP2040 and RP2350 families, Arm and Hazard3 RISC-V, SDK 2.x through 2.3.1. 9 book digests, Windows host bring-up, FreeRTOS SMP on RP2040. License CC-BY-4.0."
- **architecture.svg** — "Architecture diagram: ZCode Marketplace lists the pico-sdk plugin, which bundles a routing skill, the pico-sdk-engineer subagent, host-side verification scripts and two project templates. The skill reads the master synthesis and then one reference digest: nine of the digests are distilled from the official SDK book, and two are integration digests for Windows host bring-up and FreeRTOS SMP on RP2040. The engineer subagent loads the skill, states the target chip, refuses to invent API details, and proves builds with the verification scripts. Outputs: firmware development for RP2040 and RP2350, and Windows host bring-up."
- **routing.svg** — The table under "Reference-library routing overview" in the main README is the full text equivalent.
- **icon.svg / icon PNGs** — "pico-sdk plugin icon: a green Pico-style board with amber castellated pads, an RP2 chip, a BOOTSEL button and PICO SDK silkscreen, on a dark rounded square."

## Regenerating

The SVG files are the sources. The committed PNGs were produced with Chrome (headless) and, for icons, downsampled with ImageMagick.

```bash
# Social preview, 1:1
chrome --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 \
  --window-size=1280,640 --screenshot=social-preview.png \
  file:///ABSOLUTE/PATH/assets/social-preview.svg

# Icon: render at 4x with transparency, then downsample
chrome --headless=new --disable-gpu --hide-scrollbars --default-background-color=00000000 \
  --force-device-scale-factor=4 --window-size=256,256 --screenshot=icon-1024.png \
  file:///ABSOLUTE/PATH/pico-sdk/assets/icon.svg

magick icon-1024.png -filter Lanczos -resize 256x256 -strip PNG32:pico-sdk/assets/icon-256.png
magick icon-1024.png -filter Lanczos -resize 128x128 -strip PNG32:pico-sdk/assets/icon-128.png
```

Copy `social-preview.png` into `assets/` after rendering, then upload it under **Settings → Social preview** in the GitHub repository.

## Change log

- **2026-12-28** — `architecture.svg` version labels bumped to `pico-sdk v0.3.3`, and the plugin box updated to mention the verification scripts and the two project templates. Digest counts are unchanged (still 9 book + 2 integration digests), so `banner.svg`, `routing.svg` and `social-preview.svg` needed no changes.
- **2026-12-26** — `routing.svg` digest filenames corrected from `hash3` to `hazard3`: the real SDK library is `hardware_hazard3` (book §5.1.12), "hash3" appears nowhere in the book or the SDK, and the filenames now match `SKILL.md`, the README routing table and the digest files themselves. The architecture diagram's version label now reads `pico-sdk v0.3.2`.
- **2026-12-26** — Icon refreshed to the current palette (flat fills, no gradients, sharper silkscreen) and both PNG sizes regenerated. Added `banner.svg`, `social-preview.svg`, `social-preview.png`, `architecture.svg` and `routing.svg`. `icon.svg`, `icon-256.png` and `icon-128.png` were replaced in place, so the marketplace icon URL is unchanged. The architecture diagram's version label now reads `pico-sdk v0.3.1`.
