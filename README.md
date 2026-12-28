# formcoach

Film a set with your phone. formcoach scores every rep out of 100, tells you the one thing to
fix first, and draws it on the video. Everything runs on your computer. Your video is not uploaded, and no AI chat
service is involved.

> **Beta (0.1).** Tuned on one person's videos. The scores have not been compared with a qualified trainer's.
> This is not medical advice: if something hurts, stop and see a professional.

Works with **side-view barbell or dumbbell curls, one-arm rows and push-ups**.

## Install

formcoach needs **Python 3.11 or 3.12**. MediaPipe 0.10.21, which does the tracking, does not support newer versions.

The easiest way is [uv](https://docs.astral.sh/uv/getting-started/installation/), which fetches the right Python for
formcoach and leaves your own Python alone. In this folder, run:

```
uv tool install --python 3.12 .
```

If you already use Python 3.11 or 3.12, `pip install .` works too. The error `requires a different Python` means yours
is too new: use the uv command.

The first run downloads MediaPipe's heavy pose model (about 30 MB). After that it works offline.

## Use

```
formcoach my_set.mp4 --exercise curl --height 165
```

`--exercise` is `curl`, `row` or `pushup`. `--height` is your height in centimeters.

You get a table of every rep, what to fix first, and `my_set_coached.mp4` next to your video with the original sound.
Existing files are never overwritten.

| Option | What it does |
|---|---|
| `--start 10 --end 45` | Look only at this part of the video, in seconds |
| `--no-video` | Print the scores only (faster) |
| `--json result.json` | Also save every number |
| `--out FOLDER` | Save the video somewhere else |
| `--limits my.toml` | Use your own scoring limits |
| `--cm-per-px 0.2` | Set the scale yourself |
| `--workers 4` | Processes to use; fewer needs less memory |

## Filming

- Film from the **side**, with the working arm nearest the camera.
- Keep your **whole body** in the frame, head to feet, for the whole set.
- Put the phone on something **still**, around hip height, a few meters away.
- For curls, stand up straight for a second before you start: that sets the scale.
- One set and one person per video. Someone closer to the camera can be tracked instead of you.

## How scoring works

Each rep starts at 100. A check that is slightly off costs 4 points; a bad one costs 8. The limits are in
[`limits.toml`](src/formcoach/limits.toml). To change some, put only those in your own file:

```toml
[curl]
lowering = { good = 2.0, bad = 1.2 }
```

- **Squeeze** is the time the weight stays within 1 cm of its highest point.
- **Lift and lowering** stop counting when the weight moves slower than 0.10 m/s, so they read a little shorter than a
  stopwatch.
- A rep marked `*` is only partly in the set. The missing part is not scored, which makes its score generous.

## Known limits

- The camera sees two dimensions. Angles are off if you are turned away from a true side view.
- Centimeters come from your height and average body proportions. Expect them to be off by about 5%, or more if the
  phone is low and close.
- In rows, the tracker can overstate how much your hips move.
- If you are still settling into position, the first push-up can score lower than it should.
- Clear front views are refused. Partly turned views may not be.

## Development

```
pip install -e ".[dev]"
pytest
ruff check .
```

The tests use a computer-generated skeleton with known reps, times and angles, so no real person's video is needed.
Please do not add workout videos or tracking data to the repository.

## Credits

The idea, the 100-point scoring and many of the form limits come from a workout-coach prompt by
[Arshman Khalid](https://arshmankhalid.com) ([@arshman on Instagram](https://www.instagram.com/arshman)). Thank you!

Pose tracking by [MediaPipe](https://github.com/google-ai-edge/mediapipe) (Apache 2.0). Video writing by FFmpeg through
[imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg). Text in the DejaVu fonts
([license](src/formcoach/fonts/LICENSE_DEJAVU.txt)).

## License

[MIT](LICENSE). The bundled DejaVu fonts keep their own license.
