# formcoach

Film a set with your phone. formcoach scores every rep out of 100, tells you the one thing to
fix first, and draws it on the video. Everything runs on your computer. Your video is not uploaded, and no AI chat
service is involved.

![Two Romanian deadlift reps with the skeleton, live score and coaching line drawn on the video](docs/demo.gif)

Prefer clicking to typing? formcoach also has a [window](#use-a-window). This is a scored set, with what to fix:

![The formcoach window after scoring a curl: 70 points, the score of every rep, and what to fix first](docs/window-score.png)

Want corrections while you lift? **[formcoach live](https://github.com/SathArun/formcoach-live)** runs in your phone's browser, counts your
reps out loud and says when you lower too fast, stop short, swing or don't squat deep enough: [open it on your phone](https://satharun.github.io/formcoach-live/).

> **Beta (0.12).** Tuned on one person's videos and tried on a second person's. The scores have not been compared with a qualified trainer's.
> This is not medical advice: if something hurts, stop and see a professional.

| `--exercise` | What it scores | Film from |
|---|---|---|
| `curl` | Barbell or dumbbell curl | side |
| `curl-front` | The same curl, with fewer checks | front |
| `row` | One-arm dumbbell row | side |
| `pushup` | Push-up | side |
| `rdl` | Romanian deadlift | side |
| `press` | Seated dumbbell shoulder press | side |
| `press-angle` | The same press, with fewer checks | front, at an angle |
| `press-standing` | Standing overhead press, barbell or dumbbells | side |
| `pullup` | Pull-up or chin-up | front or back |
| `triceps` | Seated overhead triceps extension | side |
| `squat-goblet` | Goblet squat, one weight held at the chest | side |
| `row-incline` | Chest-supported row, face down on an incline bench | side |
| `press-incline` | Incline dumbbell press | side |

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

`--height` is your height in centimeters. It is remembered, so you only need it the first time.

Prefer a window? See [below](#use-a-window).

You get a table of every rep, what to fix first, and `my_set_coached.mp4` next to your video with the original sound.
Existing files are never overwritten.

| Option | What it does |
|---|---|
| `--weight 12.5` | The weight you lifted in kg, saved with your progress. For dumbbells, always give the weight of one; 0 means body weight only |
| `--start 10 --end 45` | Look only at this part of the video, in seconds |
| `--no-video` | Do not make the coached video (faster) |
| `--best-worst` | Also make a short clip with your best and worst rep side by side, at normal and half speed |
| `--json result.json` | Also save every number |
| `--out FOLDER` | Save the video somewhere else |
| `--limits my.toml` | Use your own scoring limits |
| `--cm-per-px 0.2` | Set the scale yourself |
| `--bench 15` | Seated press: how far the backrest leans back from upright, in degrees. Needed to score your back on the pad. Remembered for next time; `--bench off` forgets it |
| `--person Sam` | Keep someone else's progress, height and bench angle apart from yours |
| `--date 2026-12-28` | When the set was done, if the video does not say |
| `--no-history` | Do not save anything: no progress, height or bench angle |
| `--workers 4` | Processes to use; fewer needs less memory |

## Use a window

```
formcoach window
```

The window follows the light or dark mode of your computer and has four pages, with suggestions to help you fill them in:

- **Score a set.** Drop in a video or click to choose one, pick the exercise, check your height, add the weight if you like and
  press Start. The scores show as soon as they are known, while the coached video is still being drawn.
  If the video shows more than the set, fill in a start and end, like `0:05` or `12.5`.
  The date comes from the video; correct it if it is wrong.
- **Whole workout.** Choose or drop a folder, or drop several videos. Click a name to play the video, say which
  exercise it shows, and press Start. The ✕ takes a video off the list, not off your computer. They are
  scored one after the other. **Show details** opens the full report of a scored set. A video that cannot be scored says why, and does not stop the others.
  The camera angles are checked first. If one does not fit, pick another exercise while the others are being scored.
- **Best and worst rep.** On both pages, tick the box to also get a short clip with your best and worst rep side by side. It is
  saved next to your video. After scoring one set, the **Best and worst** button plays it.
- **Suggestions.** On both pages formcoach looks at the video for a few seconds and suggests the exercise. Click the suggestion to
  accept it; nothing is picked for you. It says nothing when it is not sure. It got all 24 videos it was tried on right, 4 of
  which were kept aside while it was built, but they show only two people, and many exercises only once. So do check it.
- **Progress.** Your scores over time, for all exercises or one, with a button to save the picture. **Correct sets** lists
  what is saved: change the date or the weight, or delete a set. If it was scored as the wrong exercise, delete it and score
  the video again.
- **Gym card.** What to fix, to take along on your phone. Tick the exercises you are going to train and you get one card with
  at most two fixes for each, from your latest set, and the fix most of them share at the top. Press **Save picture** or **Copy as
  text** and send it to yourself; formcoach sends nothing. For sets scored before this page existed the fixes come from
  the averages of the set, so a mistake in only a few reps can be missing. Score the video again to include it.

A scored workout, with the main fix for each set and the one to work on across all of them at the bottom. The last video is not
scored yet: formcoach suggests what it shows.

![The Whole workout page: three scored sets with their main fix, and a suggested exercise for a fourth video](docs/window-workout.png)

The gym card:

![The Gym card page: ticked exercises on the left, and a card with the main fixes for each of them](docs/window-card.png)

Pick who is training at the bottom left: everyone has their own progress, height and bench angle. Take the tick away from
**Save to progress** to only see the scores, and choose under **Save videos in** where the videos go. You can stop at any time. The
scores are the same as with the command. For the other options above, use the command.
On Linux you may need to install Tk first, for example with `sudo apt install python3-tk`.

## Score a whole workout

```
formcoach workout my_videos
```

You are asked which exercise each video in the folder shows. If the file name gives a hint, press Enter to accept it. Type
`s` to skip a video. You can also type the weight you lifted; Enter leaves it out. Videos you have already scored are skipped if you press Enter, so you can add new ones to the same
folder. After the questions it runs on its own, and ends with one table for the workout, including where your form dropped in each set, and the check that cost you the
most across your sets. A video that cannot be scored does not stop the others.

The camera angles are checked right after the questions, so you can correct an answer before you walk away.

`--height`, `--bench`, `--person`, `--out`, `--no-video`, `--best-worst`, `--limits`, `--no-history` and `--workers` work here too. A
`--bench` angle counts for every seated press in the folder. Folders inside the folder are not searched.

## Progress

Every set you score is remembered, so you can see what is changing:

```
formcoach progress
formcoach progress --exercise curl
```

You get every set with its date and score, and which checks got better or worse between the first set and the latest.
Changes too small for the tracking to tell apart are called "about the same": for the score of a set, that is up to 2 points. Scoring the same video again replaces its
old entry. Sets saved by version 0.2 or older used hard steps of 4 points; they are marked `*` and their scores are not
compared with newer ones.

Add `--weight 12.5` when you score a set and progress shows it too, so a lower score with a heavier weight is not mistaken
for getting worse. The weight never changes the score. To add it later, score the same video again with `--weight`.

For a picture to keep or share:

```
formcoach progress --chart progress.png
```

It shows the scores over time and what changed most, one chart per exercise. It has no video names in it.

Only numbers (weights included), what to fix, dates and video names are saved, in `.formcoach/history.json` in your home folder. Your
height and bench angle are in `settings.json` next to it. Nothing is uploaded. To correct or delete one set, use the
[window](#use-a-window). Delete the folder to forget everything.

## Filming

- Film from the **side**, with the working arm nearest the camera. Pull-ups are filmed from the front or back.
- Keep your **whole body** in the frame, head to feet, for the whole set.
- Put the phone on something **still**, around hip height, a few meters away.
- For curls and RDLs, stand up straight for a second before you start: that sets the scale.
- One set and one person per video. Someone closer to the camera can be tracked instead of you.

## How scoring works

Each rep starts at 100. A check costs nothing up to its "good" limit and 8 points from its "bad" limit on. In between
it costs evenly more the further off you are, so halfway costs 4. The rep score is rounded to a whole number. Green means
good, orange is in between, and pink is bad. The limits are in
[`limits.toml`](src/formcoach/limits.toml). To change some, put only those in your own file:

```toml
[curl]
lowering = { good = 2.0, bad = 1.2 }
```

- **Squeeze** is the time the weight stays within 1 cm of its highest point.
- **Lift and lowering** count only while the weight is clearly moving up or down, so they read a little shorter than a
  stopwatch.
- **"From rep 8 your form drops"** appears when the scores fall by 4 points or more on average and stay lower, and the
  drop is too clear to be ordinary ups and downs. It needs at least 8 full reps. If nothing is said, there was no clear
  drop; a small one can go unnoticed, and about 1 steady set in 20 gets the message by chance.
- A rep marked `*` is only partly in the set. The missing part is not scored, which makes its score generous.

## How steady the scores are

The same file always gets the same score. To see how much the tracking alone moves a score, 12 real clips covering the
first ten exercises in the table were tracked again as a compressed copy and with 16 pixels cut from the picture:

| | Average change | 95% within | Largest |
|---|---|---|---|
| Average score of a set | 0.3 points | 1.3 points | 1.5 points |
| Score of a single rep | 0.7 points | 3 points | 7 points |

So trust the average of a set more than any single rep. This does not cover filming from another place or angle, or how much
you vary from day to day.

## Known limits

- The camera sees two dimensions. Angles are off if you are turned away from a true side view.
- Centimeters come from your height and average body proportions. Expect them to be off by about 5%, or
  10% for seated exercises.
- In rows, the tracker can overstate how much your hips move.
- In the first push-up, your hips and body line are not judged until you have settled into position (at most the first
  half of the lowering).
- A front view cannot show swinging or elbows drifting forward, so do not compare `curl-front` scores with `curl`.
- `press-angle` cannot show your back on the pad or the weight over your shoulders, so do not compare it with `press`. It
  does tell you when one elbow locks out less than the other.
- From the front or back, pull-ups show swinging from side to side only, not forward and back.
- For pull-ups, seated and incline press, triceps and goblet squats, a rep that is only partly in the video is left out.
- The goblet squat, chest-supported row and incline press were tuned on one person's eight videos, and only one of those shows the row.
- From the side, squats do not show your knees caving in, and the incline press does not show how far your elbows flare out. When
  the dumbbell hides your wrist, forearms and depth are not scored for that rep.
- Front and clearly angled views are refused for side-view exercises, usually within seconds. Slightly turned views may
  not be.

## How it works

The tracking is done by [MediaPipe Pose](https://github.com/google-ai-edge/mediapipe), an open-source library from Google. It only says where
your joints are in each picture. Counting reps, timing them and judging your form is formcoach's own code.

```
picture → MediaPipe → 33 body points → angles → movement curve → reps → checks → advice
```

1. **Finding the body.** Two small neural networks work together. A *detector* finds where the person is; it is only needed at the start, or
   when the person was lost. A *landmark model* then places 33 points, such as shoulder, elbow, hip and knee, each with a position and how
   visible it is. Where to look in the next picture follows from the points in the last one, which is what makes it fast. Both networks come
   trained from Google; nothing was trained for this project.
2. **Points become angles.** Plain geometry: the elbow angle comes from shoulder, elbow and wrist, the depth of a squat from the slope of
   the line from hip to knee.
3. **Angles become reps.** Over time a set looks like a row of waves, and each wave is a rep. Waves that are too small, or in the wrong
   position, are ignored, such as putting the weight down.
4. **Reps become advice.** Each rep is measured against limits, such as "thighs level" or "lower for at least 1 second".

[formcoach live](https://github.com/SathArun/formcoach-live) does the same in your phone's browser. MediaPipe's core is written in C++ and
its networks are data files, so Python and JavaScript get the same 33 points in the same order. The ideas carry over; the code is written
separately for each. The big difference is that formcoach sees the whole video, while the phone only knows the past:

| | formcoach (Python) | formcoach live (JavaScript) |
|---|---|---|
| MediaPipe runs as | compiled C++ code inside a Python package | WebAssembly in the browser, with the network on the graphics chip |
| Model | heavy: slower, most accurate | full: lighter, fast enough to use live |
| Speed | minutes per video, split over processor cores | about 29 pictures a second on an iPhone 16 Pro Max |
| Removing jitter | uses the pictures before and after each moment | only knows the past, so it lags very slightly |
| Finding reps | looks at the whole curve, then picks the turning points | follows start, out and back, and decides while you move |
| Result | a score per rep, distances in cm, a coached video | one short spoken correction per rep |
| Also uses | NumPy and SciPy for the maths, OpenCV and FFmpeg for video | the browser's camera, voice, sound and recording; no framework |

What took the most care here:

- **Speed.** The video is cut into pieces of 300 pictures that are tracked at the same time. Each piece starts 30 pictures early, so the joins
  do not show, and the pieces are always the same size, so the scores do not depend on the number of processes.
- **Centimeters from a flat picture.** The scale comes from your height, or from the length of your limbs when you are not standing.
- **Hidden joints.** A dumbbell can cover a wrist. On the incline press, reps where that happens are not scored on the hand's position.
  Elsewhere MediaPipe's best guess is used, and a note tells you when your body was hard to see during the set.

To read the code, start with [`tracking.py`](src/formcoach/tracking.py) (MediaPipe), [`pose.py`](src/formcoach/pose.py) (geometry),
[`setfinder.py`](src/formcoach/setfinder.py) (reps) and [`scoring.py`](src/formcoach/scoring.py) (checks).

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
[imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg). The window is built with
[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter). Text in the DejaVu fonts
([license](src/formcoach/fonts/LICENSE_DEJAVU.txt)).

## License

[MIT](LICENSE). The bundled DejaVu fonts keep their own license.
