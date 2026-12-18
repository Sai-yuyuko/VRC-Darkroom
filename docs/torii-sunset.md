# Why Did My Program Mistake a Torii Gate for a Sunset?

*Building Adaptive Airy, the CPU color grading engine in VRC-Darkroom*

There is a moon above the gate in this photo from [Tsukuyomi](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b), a blue whale made of lights in the sky, and a row of lanterns along the bridge. Adaptive Airy v3.5 logged `sunset`. The gate was a clue. The grader counted warm pixels across the whole frame and lost track of where they were.

**TL;DR**

- The sunset score treated warm light on the deck just like warm light in the sky.
- Comparing the upper 28% with the rest of the frame brought sky luma from 79.25 back to 55.45, close to the camera's 53.79.
- The face needed a separate fix. With the scene corrected but local protection disabled, 99.77% of the cheek sample still hit 255 in red.

![The same camera frame graded by v3.5 on the left and v3.7 on the right. The older grade brightens both the sky and the avatar.](images/torii/comparison.jpg)

[Camera RGB](images/torii/original.webp) · [Adaptive Airy v3.5](images/torii/v3.5.webp) · [Adaptive Airy v3.7](images/torii/v3.7.webp) · 2560 × 1440, lossless WebP

The label was amusing. What bothered me was the face. The stars in the eyes were starting to blend into the irises, and the shading around the cheeks was disappearing. I expected that fixing the scene estimate would fix both the sky and the portrait. That turned out to be only half right.

## 1. What the grading engine gets from VRChat

[VRC-Darkroom](../README.md) watches my VRChat photo folder. By the time a PNG arrives, the world has already applied its lighting and post-processing. I have the rendered pixels. I have no depth buffer, exposure history or separate layer for the avatar. The camera timestamp is particularly unhelpful here. I can visit a world with a permanent sunset at two in the morning.

I wanted the grader to run locally while VRChat was using the GPU. The [grading module](../vrc_darkroom/airy.py) uses Pillow and NumPy on the CPU. For a regular RGB screenshot, `grade()` does the following.

1. Make a BOX-filtered thumbnail with a maximum side of 384 pixels. This photo becomes 384 × 216.
2. Estimate scene weights from the thumbnail. Use the same preview to estimate local sharpness, neighborhood brightness and the color of bright light sources.
3. Apply the grade to the original image in strips of 192 rows. Compute the blurred maps before splitting the image so that a lamp near a strip boundary can illuminate both sides.
4. Quantize to 8-bit RGB and apply the final sharpening pass. The optional photo frame is added downstream.

The white border, world name and photographer credit would all affect the statistics. I left the frame off for the entire comparison.

## 2. How a red gate contributes to a sunset

The function called `luminance()` in the code computes a weighted sum of the encoded RGB values. I use it as a luma estimate. The values below are in image code levels, with no conversion to linear light.

```python
y = .2126 * r + .7152 * g + .0722 * b
```

For scene analysis, each channel is in the range 0–1. A warm pixel gets more weight as red exceeds blue and as the pixel gets brighter. Here is the relevant part of the sunset calculation, using shorter names for the channels.

```python
warm = mean(_smooth(.11, .23, r - b) * _smooth(.40, .50, y))
foreground = _smooth(.16, .32, low)
sunset = (foreground * _smooth(.09, .21, warm)
          * _smooth(-.06, .06, warm - .6 * vivid))
```

`_smooth()` clamps a normalized input to [0, 1] and evaluates `t²(3 − 2t)`. A pixel near a threshold contributes a fraction of a vote. `low` measures dark coverage and `vivid` measures the prevalence of bright, colorful pixels. Despite its name, `foreground` has no idea where the foreground is. It is a single number calculated from the entire image.

The dark sky supplied plenty of shadow coverage. The lit deck, lanterns and brighter parts of the gate supplied the warm pixels. A sunset over a dark landscape can satisfy exactly the same conditions.

There is a useful way to see what information is missing. **Turn the photo upside down.** Every RGB triplet is still present, and so is every entry in a global histogram. All the terms in the expression above survive the flip.

## 3. Measuring where the light is

I added one spatial test to `_illuminated_night()`. For this image, the upper 28% of the preview comes to 60 rows. The test measures how much of that area is both blue and dark, then compares the warm light above and below the split.

```python
rb = r - b
h = max(1, round(.28 * len(y)))
sky = _blue_dark(y[:h], -rb[:h]).mean()
amber = _smooth(.10, .24, rb) * _smooth(.38, .62, y)
lower = amber[h:].mean()
```

The blue response begins at `b - r = .03` and reaches full strength at .10. Its brightness weight fades from 1 to 0 between luma .29 and .47. A black ceiling by itself contributes very little to the score.

| Measurement on the camera preview | Mean mask value |
| --- | ---: |
| Dark blue in the upper band | 0.8165 |
| Warm light in the upper band | 0.0122 |
| Warm light below the band | 0.2584 |

These are averages of soft masks. The interesting number is the difference between the last two rows. Most of the warm light is below the sky. In this frame the difference is 0.2462, well above the .12 required for full weight on that term.

I ran `classify()` twice with spatial analysis enabled, reversing the thumbnail rows for the second call.

| v3.7 input | Dominant profile | Illuminated-night weight |
| --- | --- | ---: |
| Upright | `illuminated_night` | 1.00 |
| Upside down | `sunset` | 0.00 |

That also explains a limitation of this implementation. The upper 28% is a cheap assumption about composition. Point the camera down from a rooftop, roll it sideways or fill the upper part of the frame with an avatar, and the assumption can break.

## 4. What changes when the label changes?

The logged name is the profile with the largest weight. The actual grade uses a blend. Each profile takes a fraction of the weight left by the profiles above it. For example, if illuminated night takes 0.7, the remaining profiles share 0.3. In the upright shot the first profile takes the full weight.

| Parameter returned by the archived grader | v3.5 | v3.7 |
| --- | ---: | ---: |
| Dominant profile | `sunset` | `illuminated_night` |
| Automatic strength | 1.168 | 0.800 |
| Shadow lift | 0.633 | 0.180 |
| Contrast | 0.047 | 0.075 |
| Vibrance | 0.030 | 0.045 |
| Base glow | 0.059 | 0.045 |

The largest change is in shadow lift. One term in the tone curve is

```python
delta = scene.lift * y * (1 - y) ** 2.6 * (1 - peak ** 4)
```

`peak` is the largest input channel at that pixel. For the same pixel, the product of strength and lift drops from about 0.739 to 0.144. This is only one term in the grade. The final result also includes local contrast, color adjustments and glow.

For illuminated night, I reduce the adjustment in dark blue areas and give warm surfaces a little more local contrast against their surroundings. There is already a glow around the lanterns in the camera image.

I checked the compiled `grade()` function in both archived builds and recorded the final `glow` value during each run. Both versions scale the base glow by strength and add Airy's **0.150** term scaled by strength capped at 1.25. The base glow alone fell about 24%, from 0.0589 to 0.045. The [v3.7 implementation](https://github.com/Sai-yuyuko/VRC-Darkroom/blob/0a2c7537243f3e7d903cd9b6f729f3e6711fb8f1/vrc_darkroom/airy.py#L265-L278) also multiplies the combined coefficient by `1 − 0.40 × illuminated_weight`.

For this frame, the bloom slider was at 1.0, neither strength reached the cap, and frame-wide highlight pressure was zero. The illuminated-night weight in v3.7 was 1.0.

```text
v3.5   1.167518 × (0.058900 + 0.150)        ≈ 0.243894
v3.7   0.800000 × (0.045000 + 0.150) × 0.60 = 0.093600
```

The final glow coefficient fell **61.62%** across versions. The 40% cut was the last step in v3.7, taking the coefficient from 0.1560 to 0.0936. A lantern's brightness also depends on the original pixel and the surrounding glow map, so its change in brightness can differ from that percentage.

## 5. Why the cheek still clipped

![Camera, v3.5 and v3.7 portrait and sky details. The middle image loses color separation around the eyes and cheek.](images/torii/details.png)

I sampled a 60 × 50 rectangle on the cheek. In the camera image, none of its 3,000 pixels had a red value of 255. In the v3.5 output, **2,972 did**. The mean luma of the patch had only increased from 220.01 to 228.82. Looking at the average alone, I would have missed how little room was left in red.

A pixel with R = 255 can still contain detail in green and blue. That distinction matters for pink skin and warm highlights. Counting pure white pixels would miss this failure too.

The engine already had a frame-wide check for very bright scenes. Its pressure value was zero in both runs. The face occupied too little of the image to trigger it.

In v3.7, `_limit_highlight_gain()` checks the original pixel before adding more light. Positive gain starts fading at an input peak of .72 and reaches zero at .96. A second step eases each channel into its available headroom using `tanh` above .85. This preserves the input as the baseline. Detail already clipped by the world renderer is gone.

### Testing the two changes independently

I ran the v3.7 grader four times. To disable the spatial test, I replaced only the return value of `_illuminated_night()` with zero. For the other switch I used `highlight_protection`. With global pressure already at zero, this isolates the local protection path on this particular image.

| Illuminated-night test | Highlight protection | Frame luma | Sky luma | Cheek pixels with R = 255 |
| --- | --- | ---: | ---: | ---: |
| Off | Off | 128.81 | 79.25 | 99.07% |
| Off | On | 125.80 | 79.25 | 0.00% |
| On | Off | 113.45 | 55.45 | 99.77% |
| On | On | 111.72 | 55.45 | 0.00% |

I checked the first row against the archived v3.5 output because all three numbers matched at two decimal places. With both switches off, v3.7 reproduced the decoded v3.5 RGB values at **all but 5 of 3,686,400 pixels** in this frame. The largest difference in any channel was 2 levels. I haven't isolated the cause of those five differences.

The third row surprised me. I could get the night sky almost exactly where I wanted it and still clip practically every red value in the cheek sample. The second row shows the reverse. I could protect the face and still have a sky that was 25 levels too bright relative to the camera image.

That is why I kept both checks.

## 6. Reproducing the comparison

The [initial public commit](https://github.com/Sai-yuyuko/VRC-Darkroom/commit/0a2c753) already contained Adaptive Airy v3.7. I still had the Windows builds for both engine versions, so I loaded the compiled `vrc_darkroom.airy` module from each PyInstaller archive and called `grade()` in the same Python environment. This kept Pillow, NumPy and the configuration constant. It also excluded the desktop UI, file watcher and export pipeline.

I checked the original camera PNG against the unframed copy I had used during development. Their decoded RGB pixels matched. Both graders received that same RGB image with no alpha mask, the Airy preset, automatic strength and highlight protection enabled, and strength, bloom and sharpness scales set to 1.0. The three linked WebP files contain only the image data. I decoded each one and checked it against its in-memory RGB array.

| Full-resolution measurement | Camera | v3.5 | v3.7 |
| --- | ---: | ---: | ---: |
| Mean frame luma | 108.23 | 128.81 | 111.72 |
| Mean sky luma | 53.79 | 79.25 | 55.45 |
| Mean cheek luma | 220.01 | 228.82 | 219.91 |
| Mean eye luma | 176.83 | 195.96 | 180.53 |
| Mean deck luma | 131.33 | 151.88 | 136.43 |
| Red channel at 255 across the frame | 5.71% | 7.90% | 5.41% |

The rectangles use NumPy's `[y, x]` order with exclusive upper bounds. The figure shows surrounding context. Measurements come from the full-resolution samples.

| Patch | Rows | Columns |
| --- | --- | --- |
| Sky | 50:320 | 70:700 |
| Cheek | 1110:1160 | 1130:1190 |
| Eye | 1025:1090 | 1085:1165 |
| Deck | 900:1010 | 190:460 |

With the project dependencies installed, run the [measurement script](measure_torii.py) from the repository root.

```sh
python -m docs.measure_torii
```

The script reads the archived images, flips the preview, runs the four switch combinations and compares the decoded RGB arrays against both saved outputs. Regenerating the historical v3.5 grade requires the older build, which predates the public Git history.

I recorded the SHA-256 of the archived executable so I can identify the build used for this run. The executable is unpublished. The public comparison uses the [saved v3.5 output](images/torii/v3.5.webp), whose file digest is listed second.

```text
516e2a9cfd46e8a2ec41e455646391e353b257b2d7d273e899b3de8a7ec16fe7  Airy-v3.5/VRC-Darkroom/VRC-Darkroom.exe
78352c58fd06942b55a854535766bcd6350e2a565dcbeea2c629bbabd7a00a2e  v3.5.webp
```

### CPU time

I timed five calls per version on an AMD Ryzen 9 7945HX under Windows with Python 3.12.10, NumPy 2.5.5 and Pillow 13.0.0. Both modules had already processed the image. I alternated their order between rounds and measured wall time around `grade()` with the decoded 2560 × 1440 frame in memory.

| Grader | Median | Observed range |
| --- | ---: | ---: |
| v3.5 | 1.251 s | 1.243–1.326 s |
| v3.7 | 1.439 s | 1.411–1.600 s |

The median increased by 188 ms on this machine. These measurements cover one image and the full grading function. They cannot tell me how much time to attribute to any individual change, or how the game’s frame time behaves during a burst of photos.

## 7. What I kept as a regression test

The [regression tests](../tests/test_torii.py) check both orientations and set two limits for the upright frame. The mean sky luma must stay within three levels of the camera image, and no red value in the cheek patch may reach 255. I chose these tolerances for this one fixture. The grader knows nothing about this world, the position of the gate or the avatar.

The [GitHub Actions workflow](../.github/workflows/torii.yml) runs `python -m pytest -q tests/test_torii.py` on pushes and pull requests. The separate measurement script reports exact RGB comparisons for diagnosis. Rounding can vary across platforms and library versions, so CI uses the scene and patch checks above.

### Two more frames

I also ran the same archived modules on two other 2560 × 1440 camera frames with the same settings. These are manual spot checks. Only the torii frame ships with this case study as a test input.

#### Endless hug · Sunset portrait

| Measurement | Camera | v3.5 | v3.7 |
| --- | ---: | ---: | ---: |
| Dominant profile | — | `sunset` | `sunset` |
| Cheek luma, rows 495:538, columns 809:854 | 183.14 | 199.34 | 196.75 |
| Whole frame, any RGB channel at 255 | 0.058% | 0.924% | 0.058% |

The portrait kept its sunset classification and most of the cheek lift. The fraction of pixels with at least one channel at 255 returned to the camera value at the precision shown here.

#### Dissociation · Blue skyline

| Measurement | Camera | v3.5 | v3.7 |
| --- | ---: | ---: | ---: |
| Dominant profile | — | `neon` | `night` |
| Upper sky luma, rows 0:400 | 72.39 | 75.35 | 73.14 |
| City luma, rows 600:840 | 15.27 | 15.30 | 21.47 |

I wanted to lift the dark city while keeping the blue sky close to its original exposure. The `night` profile lifts shadows, and the [blue-sky adjustment](https://github.com/Sai-yuyuko/VRC-Darkroom/blob/0a2c7537243f3e7d903cd9b6f729f3e6711fb8f1/vrc_darkroom/airy.py#L368-L373) adds a nearly neutral offset to dark tones outside the sky mask. Compared with the camera image, the city strip gained 6.20 levels (40.6% from a low starting point of 15.27), while the sky gained 0.75. These averages tell me where the lift went. They can't establish how much detail is visible in individual buildings.

When I look at the two versions at normal size, I notice the face first. I only needed the pixel counts to work out why fixing the sky had left it washed out.

---

All three photographs by C1rnoo in [Tsukuyomi](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b), [Endless hug](https://vrchat.com/home/world/wrld_226f5714-74cb-4569-a302-6069a80cf678) and [Dissociation](https://vrchat.com/home/world/wrld_9aafec94-6592-450e-b5e8-21e441546835). See [showcase credits](../README.md#credits--showcase-sources) for world and avatar sources.
