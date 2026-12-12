# Breathing sensing with laptop sound: findings

All work described here was done on 12 December 2026, on one laptop, with one person, in one room.
Read the "Where it stands" section first; the rest is the evidence and the instructions.

## Where it stands

**The idea:** the laptop plays a tone too high to hear, the microphone listens to how it comes back, and
the small movement of a breathing chest changes that echo in a rhythm the software can measure. The
distant goal is fatigue detection. A one-minute webcam measurement of blinking was added beside it as
a second sign of fatigue; it has been run on a person once.

**What works**

- A guided breathing intro. When the person sits close and follows a circle on screen, the software
  measures the breathing rate accurately: its estimates for all 9 paced blocks in the final setup
  came out within 0.2 breaths per minute of the pace shown, across paces from 7.5 to 18 per minute.
- Knowing when nobody is there. In every empty-chair recording on the current rule (5 of 5), the
  software gave no reading.
- Saying "no reading" instead of guessing. On the final setup the current rule gave 9 readings in
  guided sessions: 8 matched the pace shown, and 1 was in a natural-breathing block with nothing to
  check it against.
- The camera minute, technically. In its one real run the webcam delivered 31 pictures per second,
  the face was found in every picture, and 20 blinks were timed. Whether the resulting value means
  anything is not known (see "What does not work yet").
- A live meter, technically. It shows the breathing signal about 40 ms behind real time and a rate
  that updates every second. In one of three tries it held a steady reading of about 14 per minute
  for over a minute. Nothing was counted alongside, so that reading is unchecked.

**What does not work yet**

- Natural, unguided breathing. It was checked against a count once: 11.7 measured against 12.0
  counted. The number was right, but the software was not confident enough to call it a reading.
  On the live meter, two of three tries gave no confirmed reading at all.
- Sitting back, away from the laptop. This gave the worst results of the day.
- Counting individual breaths with the first method (the "peak counter"). It returns 9 to 17
  whatever happens, including with an empty chair.
- Fatigue detection. The one-minute eye measurement gave its first value in one session: 40 out of
  100 ("in between") while the person rated themselves 4 out of 9, "rather alert". One session
  cannot show whether the value is right or wrong. The breathing comparison could not be made: the
  natural-breathing minute gave no reading (see "Eyes and the fatigued-to-energised value").

**How much to trust this:** it is a promising proof of concept and nothing more. Three seated guided
sessions (one of them with the camera minute), one empty-chair session and three short live-meter tries were run on the final setup. No
second person, no second room, no reference sensor.

## How it works

| Part | Detail |
|---|---|
| Sound out | Built-in speakers. Steady tones at 20, 21 and 21.5 kHz, played very quietly (each 46 dB below full scale). The first trials used 21 kHz only. |
| Sound in | Built-in microphone array, two channels, 48 kHz. |
| What is kept | Only how strong each tone is and how its timing shifts, 20 times per second. No raw audio is ever saved. |
| What is measured | Five slow signals per tone: loudness on each microphone, timing on each microphone, and the timing difference between them. |
| The rate | The repeat time that the five signals agree on, converted to breaths per minute. |

A session only produces a reading when at least four of the five signals agree and the tone is
strong enough at the microphone.

## What was tested

Times are local. "Agree" means how many of the five signals found the same repeat time.

### 1. First recordings, quiet room (about 10:50 to 11:00)

Done in an earlier session with another assistant, 21 kHz only.

| Recording | What happened |
|---|---|
| First, unlabelled | No regular rhythm. It is not known what was happening during it. |
| Seated | A clear rhythm about every 4.3 seconds. |
| Empty chair | No regular rhythm. |
| Seated, counted | Peak counter found 9; the person counted 9, with a tenth breath under way. |

A later re-check showed the peak counter also finds 9 to 13 "peaks" in the empty-chair recording.
The match of 9 against 9 was therefore weaker evidence than it first looked. What separated the
seated recordings from the empty chair was how regular the rhythm was.

### 2. Round 1: counted trials with people talking nearby (11:16 to 11:29)

The software's estimates were saved before the person reported each count.

| Trial | Counted | Peak counter | Current rule's estimate | Agree | Reading? |
|---|---|---|---|---|---|
| Upright, normal | about 10 | 17 | 9.8 | 5 of 5 | yes (rule was shaped on this trial) |
| Upright, slow | about 4 | 11 | 13.2 | 2 of 5 | no |
| Upright, faster | about 20 | 12 | 18.0 | 3 of 5 | no |
| Leaning back | 13.5 | 13 | 18.0 | 2 of 5 | no |
| Leaning forward | 11.5 | 13 | 11.1 | 5 of 5 | yes, correct |
| Empty chair | nobody | 9 | 6.2 | 1 of 5 | no, correct |

- Sitting close gave the clearest signal and the only confident, correct answer.
- Leaning back gave the weakest signal and the worst result.
- The slow trial was about 11 seconds per breath, which is outside what the software can see
  (see "Limits").
- The current rule did not exist yet during this round. Its column was computed afterwards from
  the saved measurements, so only the trials recorded after it was written count as tests of it.

### 3. Round 2: five trials back to back, with spoken instructions (11:34 to 11:40)

| Trial | Counted | Current rule's estimate | Agree | Reading? |
|---|---|---|---|---|
| Seated | 9 | 13.8 | 2 of 5 | no |
| Empty chair | nobody | 15.3 | 1 of 5 | no, correct |
| Seated | 18 | 21.4 | 4 of 5 | **yes, and 3.4 too high** |
| Empty chair (person sat back down near the end) | nobody | 7.1 | 1 of 5 | no, correct |
| Seated | 11.5 | 15.5 | 1 of 5 | no |

The tone arrived 5 to 20 dB weaker than in round 1 throughout this round. The round is not a fair
test of the method, and it is also not a pass. It contains the one confident wrong answer the
current rule has given.

### 4. Tone check (12:07)

Seven pitches from 19 to 22 kHz, at 38 % and 75 % speaker volume.

- Raising the volume from 38 % to 75 % made the tone about 11 dB stronger at the microphone.
- The same tone arrived 10 to 20 dB stronger or weaker depending on the exact pitch, and on which
  of the two microphones picked it up.

That pattern is what interfering echoes look like. A small change in posture or screen angle can
move one pitch from strong to weak. This is the best explanation for the weak tone in round 2, but
it was not proved to be the cause.

### 5. Guided sessions (12:03 to 12:26)

The person follows a circle on screen; the pace shown is the correct answer. The software never
sees the pace.

| Session | Setup | Pace shown → software's estimate (agree) | Readings |
|---|---|---|---|
| 1, seated | 21 kHz only, volume 38 % | 15 → 15.2 (2), 10 → 10.1 (5), 7.5 → 11.1 (3), free → 10.9 (5) | none: tone too weak |
| 2, **empty chair** | three pitches, volume 75 % | 15 → 25.0 (2), 10 → 29.3 (3), 7.5 → 25.5 (3), free → 10.8 (2) | none, correct |
| 3, seated | three pitches, volume 75 % | 15 → 15.0 (5), 10 → 10.1 (5), 7.5 → 7.7 (4), free → 10.1 (5) | all four |
| 4, seated | three pitches, volume 75 % | 12 → 12.0 (3), 18 → 17.9 (5), 9 → 9.0 (4), free → 11.7 (3) | two of four |
| 5, seated, 13:12, with the camera minute | three pitches, volume 75 %, free block 60 s | 15 → 15.0 (4), 10 → 10.1 (4), 7.5 → 7.5 (5), free → 11.5 (2) | three of four |

- Session 2 shows the moving circle does not leak into the measurement: with nobody there, nothing
  followed the pace.
- In session 4 the person counted 9 breaths in the 45-second free block, which is 12.0 per minute,
  against the software's 11.7.
- Sessions 3 and 4 passed the tone-strength check by only 1 to 2 dB. Session 5 passed it by 12 dB
  (-67 dB), without any change to the setup.
- Session 5 ran with the camera program working alongside. No audio problems were reported and the
  three paced blocks were as accurate as before.

### 6. Live meter (12:52 to 13:05)

Natural breathing, seated close, three pitches, volume 75 %. The same rule as the guided sessions,
applied every second to the last 40 seconds. A reading is possible from 30 seconds in.

| Try | Length | Seconds with a confirmed reading | Signals agreeing | Tone | What it showed |
|---|---|---|---|---|---|
| 1 | 57 s | 0 of 28 | 1 to 3 of 5 | -67 dB | Unconfirmed estimate wandered between 11 and 24. |
| 2 | 77 s | 0 of 48 | 1 to 3 of 5 | -68 to -70 dB | Unconfirmed estimate wandered between 13 and 25. |
| 3 | 165 s | 52 of 135 | 1 to 5 of 5 | -66, then -76 dB | Confirmed readings of 12.5 to 14.5, typically 14.0, between 0:41 and 1:58. |

- In try 3 the estimate was between 12.5 and 14.6 in 95 of the 135 seconds, and confirmed in 52 of
  them. After about 2:10 the rhythm was lost and the meter stopped confirming, as it should.
- 14 per minute is about 4.3 seconds per breath, the same as the first seated recording of the day.
- **None of this was checked against a count**, and it was not recorded what the person was doing
  (natural or deliberately steady breathing). It shows the meter can lock on; it does not show the
  number is right.
- In try 3 the tone dropped by about 10 dB within a few seconds around 1:30 and stayed there,
  probably a change of posture. Readings continued through it.
- The tone was strong in all three tries (about 10 dB above the minimum in tries 1 and 2), so the
  missing readings in tries 1 and 2 were not caused by weak sound. Why the signals disagreed is not
  known.
- No audio glitches in any try, including the two with 10-millisecond audio chunks.

## The rules that were tried

| Rule | Status | Why |
|---|---|---|
| Peak counter | Retired | Returns 9 to 17 for anything, including an empty chair. |
| "Regular rhythm" check | Kept as a side check | Correctly flagged every unreliable peak count. |
| Second estimator | Retired | Gave a confident answer for an empty chair twice. Its search limits produced false agreement. |
| **Third estimator** | **Current** | A repeat time must be a real bump in the signal, and four of five signals must agree. |
| Tone-strength check | Current | No readings when the strongest tone arrives below -79 dB. |
| Two-pitch rule | Built, not adopted | Requires two pitches to agree. No false readings, but it gave only one reading in four blocks on its first fair test. |

Record of the current rule on recordings made after it was written (round 2 and the guided
sessions): no readings in the three empty-chair recordings. With a person present it gave
8 correct readings, 1 that could not be checked, and 1 wrong one, and no reading in the rest.

## Corrections made along the way

These were stated during the day and later found wrong or overstated.

- "9 against 9 shows it counts breaths." The peak counter finds a similar number in an empty room.
- "The slow trial was close (4.7 against 4)." That number came from the search limit, not from the
  breathing.
- "The spoken instructions weakened the tone." The tone was just as weak in a later session with
  no voice at all.

Each rule was shaped on the recordings that existed at the time and then looked perfect on them.
Only recordings made afterwards count as tests. The same trap applies to machine learning.

## Limits

- **Rates:** the software can only see between 6 and 36 breaths per minute.
- **Time:** it needs about 40 seconds per reading. Very slow paces give few cycles and are less reliable.
- **Fast false alarms:** random noise tends to look like 25 to 30 breaths per minute. Treat readings
  above about 25 with suspicion.
- **Position:** the person must be close and fairly still. Talking makes breathing irregular and
  breaks the measurement.
- **Other people:** the tone bounces off anything that moves. Someone moving within a metre or two
  can drown out the breathing. Nearby voices as sound matter little; this was not tested separately.
- **Tone strength:** it varies a lot with posture and screen angle, and the margin is thin.
- **Direction:** the method sees that a breath happens, not whether it is in or out.
- **Labels:** counts were self-reported and the guided pace is what was shown, not what was done.
- **Sample:** one person, one room, one morning.
- **Machine:** Windows only, and the scripts look for this laptop's Realtek speakers and microphone by name.
- **Eyes:** see "What is not known" under "Eyes and the fatigued-to-energised value".

## The guided intro

The app opens with a short breathing exercise. It doubles as data collection: every block comes
with its correct answer, so no chest belt or counting is needed.

- **Default session:** about 3.5 minutes. Three paced blocks of 45 seconds (15, 10 and 7.5 per
  minute), then 45 seconds of natural breathing.
- **Cues:** visual only. No sounds.
- **Look:** an instrument dial in a dieselpunk spirit with a flat, minimal finish. Oil-black plate,
  brass breathing ring, gauge ticks, engraved-style lettering (Bahnschrift), and a brass marker that
  travels the outer track once per breath, with the breathe-in part lit.
- **Pictures:** [breathe in](docs/pacer-breathe-in.png) and [settle in](docs/pacer-settle-in.png).

Two cautions for the data set: paced breathing is tidier than natural breathing, and a person who
ignores the circle produces a wrong label.

## The live meter

Added on 12 December 2026 after the guided sessions. Same dial, same tones, same rule; it runs until
Esc or a time limit. [Picture](docs/live-meter-made-up-signal.png), taken on a made-up signal.

**What is on screen**

- **The big number:** breaths per minute over the last 40 seconds. Bone-white when confirmed (four of
  five signals agree and the tone is strong enough), grey when unconfirmed. The first number appears
  after 30 seconds.
- **The brass line round the dial:** how loud the tone arrives at the microphone, with only
  breathing-speed changes kept. Time runs clockwise and one lap is 40 seconds. The dot is "now".
- **The ring in the middle:** moves with the same signal.
- **The strip at the bottom:** how many signals agree, tone strength, and time elapsed.

**How to read the line**

- The thin circle is the average. Outside it the tone is louder than average, inside it quieter.
- The scale is fixed, so a small wave is a small change.
- One wave out and back is one breath. Eight waves in a lap is 12 breaths per minute.
- **Outside does not mean breathing in.** Whether breathing in makes the tone louder or quieter
  depends on how the echoes combine, and it can flip with posture or pitch.
- Anything that moves at a breathing-like pace shows on the line. Even, regular waves suggest
  breathing; a ragged line means movement or noise. With an empty chair the line still wiggles.

**Delay**

| Part | Figure |
|---|---|
| Microphone delay, as reported by Windows | 22 ms |
| Audio chunk | 10 ms |
| Display | over 100 redraws per second, slowest frame about 5 ms |
| Sound to screen, added up | about 35 to 45 ms |

The microphone figure was not measured independently. The last half second of the line is
provisional: a breath is a slow wave, so the newest part appears at once and settles slightly as
more sound arrives. The big number is not affected; it still needs 30 to 40 seconds.

**What the microphone is used for**

Only the three played pitches. The software keeps three very narrow slices of sound around 20, 21
and 21.5 kHz. Breathing noises and voices are not analysed and not saved, and the method cannot make
out speech. Using breathing sounds as a second signal was considered and left out: they are faint
at laptop distance and sit in the same range as speech, which would give up that privacy advantage.

## Eyes and the fatigued-to-energised value

Added on 12 December 2026. **Run on a person once (see "First real session" below). Everything else
was tested on made-up signals and one public sample photo.**

**What it does.** With `--eyes`, the webcam runs beside the breathing measurement for the whole
exercise (changed on 12 December from the last minute only, at the user's request). The software
measures how long each blink lasts and how much of the time the eyes are closed, and turns that into
one value from 0 (fatigued) to 100 (energised). Blinks are also counted per block. The free block
still lasts 60 seconds, so the natural breathing rate and the eye numbers cover the same minute. A
session with `--eyes` lasts 3 minutes 40 seconds, against 3 minutes 25 without.

**Why the whole exercise.** One minute held about 20 blinks, which is thin for a mean. The whole
exercise holds about 70. The cost is that following the circle is not natural behaviour, so the
per-block figures are saved separately and **the free block is the one to compare between sessions**.

**Privacy.**

- The camera is on for about 3 minutes 15 per guided session, or 90 seconds per work check.
- The screen says so before and during ([before](docs/eyes-before-camera.png),
  [during](docs/eyes-camera-minute.png)).
- Each picture is turned into two numbers (how open each eye is) and then thrown away. No picture or
  video is saved or sent anywhere. The face-finding model runs on the laptop.
- What is saved: those two numbers per picture, and the blink summary.

**The self-rating.** Before anything is measured, the person rates how they feel on the Karolinska
Sleepiness Scale, 1 (extremely alert) to 9 (very sleepy) ([screen](docs/eyes-rating.png)). This is the
standard research scale, and it is the reference the measured value will be checked against.

**How the value is built.** Every number was fixed from published studies before any eye recording
existed here, so the first real sessions count as a fair test.

| Sign | Scores 100 (energised) | Scores 0 (fatigued) | Published basis |
|---|---|---|---|
| Mean blink duration | 202 ms or shorter | 259 ms or longer | Caffier and others 2003 [1]; supported by [2] and [3] |
| Eyes closed, outside blinks | 0 % of the minute | 8 % or more | PERCLOS [4][5]; the 8 % per minute level is from [6] |

A blink is timed from the start of closing to the end of reopening, as in [1]. The camera cannot see
those two moments exactly, so the software times the blink at two levels (20 % and 50 % closed) and
extends both sides in a straight line to fully open.

The value is the lower of the two scores. No value is given when the camera is slower than 20 pictures
per second, the face is found in under 80 % of pictures, or fewer than 5 complete blinks were seen.
Blink rate is reported but not scored, because it depends heavily on what the person is doing.

**How breathing is lined up with it.** There is no published breathing rate that separates tired from
alert across people. What is published is a change within a person: breathing slowed by 3.5 per
minute from wakefulness to extreme drowsiness in 12 simulator drivers [8], and breath-to-breath
variability changes over minutes of driving [9]. So the software compares the natural rate with the
person's own usual rate (the middle value of their earlier free-breathing readings, at least 3) and
says whether breathing "points the same way as the eyes". Slower by 1.75 per minute or more counts as
slowed. Today there is 1 earlier reading, so this line will say "no personal baseline yet".

**First real session (12 December, 13:12).** Guided session 5, one person, seated close. An attempt
just before it was stopped early and saved nothing.

| What | Result |
|---|---|
| Self-rating, given before measuring | 4, "rather alert" |
| Camera | 31 pictures per second; face found in 100 % of pictures; 60.0 seconds, lined up with the free-breathing block to the tenth of a second |
| Blinks | 20 complete blinks, 21 per minute |
| Blink duration | mean 236 ms, middle value 217 ms, from 139 to 422 ms |
| Eyes closed outside blinks | 0.4 % of the minute; one closure of just over half a second |
| Value | **40 out of 100, "in between"** (blink score 40, eye-closure score 94) |
| Natural breathing, same minute | no reading: 2 of 5 signals agreed (unconfirmed estimate 11.5 per minute) |
| Breathing comparison | not possible |

- **The camera part works on this laptop.** Speed, face finding and timing were all well inside the
  limits, and the sound measurement ran undisturbed beside it.
- **The value and the self-rating do not obviously agree.** "Rather alert" would suggest a value
  nearer the energised end. With one session there is no way to tell whether the value is too low,
  the anchors do not fit this person or this camera, or the self-rating was generous.
- **The blink durations vary a lot**, from 139 to 422 ms within one minute. The mean is pulled up by
  three blinks over 350 ms; without them it would be about 208 ms. Nothing was changed because of
  this: which blinks count was fixed beforehand.
- **The real signal is less steady than the made-up one.** The open-eye number scattered about three
  times more (8.5 % of the open-to-closed range against 2.9 %), and the time between pictures varied
  from 32 to 50 ms. Repeating the made-up test with that scatter shifted the measured duration by
  only about 3 ms (201 ms blinks read 208 ms on average), so scatter alone does not explain 236 ms.
- **Breathing and eyes have not been lined up yet.** That needs a confirmed natural-breathing reading
  in the camera minute and three earlier ones. So far natural breathing has been confirmed once in
  three guided sessions.

## Checking again later

Added on 12 December 2026, at the user's request: measure once, measure again about half an hour
later, and see whether the person is heading towards more tired or less. **Not tried on a person
yet.**

`work_check.py` is the repeat measurement. It has no exercise and nothing to follow, so the person
can carry on working: the quiet tones play, the microphone listens for the breathing rhythm, and the
webcam counts blinks, for about 90 seconds. `fatigue_summary.py compare` then reports the change.

**The person being measured is told.** A small panel stays in the corner for the whole check saying
the camera is on and that no pictures are kept, and Esc stops it at once. The check is unobtrusive,
not hidden. Measuring someone's face and breathing without their knowledge is not something these
tools do, and in the EU a covert camera check on a worker would need a lawful basis that a hidden
tool cannot provide.

**How the change is judged.** Each sign votes on its own, and they have to agree. A sign votes
"more tired" only when it has moved by at least the amount below, in the direction published work
reports for growing drowsiness.

| Sign | Counts as a move | Where the size comes from |
|---|---|---|
| Blink duration, longer | 19 ms | a third of the published 57 ms alert-to-drowsy gap [1] |
| Eyes closed, more of the time | 2.7 % | a third of the published 8 % warning level [6] |
| Breathing rate, slower | 1.75 per minute | half the published 3.5 per minute drop [8] |

If any sign says more tired and none says less, the answer is "more tired", and the other way round.
If none moved, "too close to call". If they disagree, it says so rather than picking one. **The
fractions of a third and a half are a judgement call, not a published figure.** They were fixed on
12 December before any pair of measurements existed, so the first real pairs are a fair test.

**What this cannot do.** It compares a person with themselves, which is the right shape for fatigue,
but nothing here is validated. Two measurements half an hour apart show what the method reports, not
whether it is right. The same session-to-session traps apply: the tone level swings with posture, and
natural breathing often gives no reading at all.

**What is not known, in order of importance.**

1. Whether a 30-pictures-per-second webcam can time blinks well enough. One picture is 33 ms; the
   published difference between alert and drowsy is about 57 ms. The software estimates between
   pictures, and on ten made-up minutes of each kind it recovered 201 ms blinks as 204 to 208 ms and
   270 ms blinks as 267 to 274 ms. A real face in real light is untested.
2. Whether the published anchors carry over. They come from an infrared lid sensor on other people.
   People differ a lot in blink duration whatever their sleepiness [3], so a personal baseline will
   probably be needed, as for breathing.
3. The 202 and 259 ms figures were taken from other papers that quote [1]. The original could not
   be opened to check them.
4. Eye closure (PERCLOS) is known to miss mild and moderate drowsiness [4]. It can pull the value
   down but cannot show that someone is energised.
5. Whether the repeat comparison tracks real tiredness. Nothing has been measured twice yet.
6. Sleepiness and fatigue are not the same thing. The sources measure sleepiness.

**Sources**

1. Caffier, Erdmann, Ullsperger (2003). Experimental evaluation of eye-blink parameters as a drowsiness
   measure. *European Journal of Applied Physiology* 89(3-4):319-325. doi:10.1007/s00421-003-0807-5.
   60 adults.
2. Schleicher, Galley, Briest, Galley (2008). Blinks and saccades as indicators of fatigue in sleepiness
   warnings: looking tired? *Ergonomics* 51(7):982-1010. doi:10.1080/00140130701817062. 129 participants.
3. Ingre, Åkerstedt, Peters, Anund, Kecklund (2006). Subjective sleepiness, simulated driving performance
   and blink duration: examining individual differences. *Journal of Sleep Research* 15(1):47-53.
   doi:10.1111/j.1365-2869.2006.00504.x. 10 shift workers.
4. Abe (2023). PERCLOS-based technologies for detecting drowsiness: current evidence and future
   directions. *Sleep Advances* 4(1):zpad006. doi:10.1093/sleepadvances/zpad006. Review.
5. Wierwille and others (1994) and Dinges and others (1998), reports for the US National Highway Traffic
   Safety Administration: the origin and the validation of PERCLOS. Read only as cited in [4].
6. Ayoob, Grace, Steinfeld (2005), Carnegie Mellon University, on a PERCLOS monitor for trucks: 8 % over
   1 minute was its most sensitive warning level. Read only as a search summary.
7. Soukupová, Čech (2016). Real-time eye blink detection using facial landmarks. 21st Computer Vision
   Winter Workshop. The method for the eye-openness number.
8. Ebrahimian Hadi Kiashari, Nahvi, Homayounfard, Bakhoda (2019). Monitoring the variation in driver
   respiration rate from wakefulness to drowsiness. *Journal of Sleep Sciences* 3(1-2):1-9. 12 drivers.
9. Guede-Fernández, Fernández-Chimeno, Ramos-Castro, García-González (2019). Driver drowsiness detection
   based on respiratory signal analysis. *IEEE Access* 7:81826-81838. doi:10.1109/ACCESS.2019.2924481.
10. Åkerstedt, Gillberg (1990). Subjective and objective sleepiness in the active individual.
    *International Journal of Neuroscience* 52(1-2):29-37. The Karolinska Sleepiness Scale. Cited from
    memory; not looked up on 12 December.

For [1], [2], [3] and [9] only the summaries were read, and for [8] only the summary page.

## The app: the workflow we propose

Written on 12 December 2026 from the user's sketch, then settled with them the same day. **This is a
plan. The opening session, the tone check, the work check and the comparison exist; the timer, the
prompts and the screen tint do not.**

### Who it is for, and why both signals

- **A person studying at their own desk, measuring themselves.** Decided on 12 December. Not a tool
  for an employer to run on staff, which keeps it clear of workplace-monitoring and consent law, and
  means the person using the app is the person being measured.
- **That setting suits the method.** Everything that broke the breathing measurement is an office or
  meeting problem: other people moving within a metre or two, talking, leaning back. Someone studying
  sits close, still, alone and quiet, which is where the clearest signal and the only confident
  correct answer came from.
- **Both signals, not one.** Two independent measurements that can disagree are worth more than one
  that cannot, and the comparison is built to say so when they do.
- **The data stays with the person.** Nothing leaves the laptop, and the model is trained on this
  person's own recordings rather than on a company's data set. That is a real difference from a
  commercial fatigue monitor, and it is part of the point of the project.

### 1. Opening session, about 4 minutes

The mindfulness exercise, with the camera on throughout. It does three jobs at once:

- **Checks that this person can be measured today at all.** Built on 12 December: before the exercise
  starts, the tones play for 6 seconds and the level coming back is measured. Too weak, and it says
  so and stops, instead of failing quietly for three and a half minutes. It separates two cases:
  *weak* (sit closer, change the screen angle: posture moves this by 10 to 20 dB) and *absent*
  (headphones or a Bluetooth speaker, so the tone never enters the room at all). Headphones are the
  likeliest way this breaks for someone studying, and without the check it would look like a person
  who simply cannot be measured.
- **Grows the labelled data set** for this person, this laptop and this room: every paced block comes
  with its correct answer.
- **Sets today's baseline**: natural breathing rate, blink duration, eyes closed, and a self-rating.

### 2. Repeat checks on a timer, 90 seconds each

Default every 30 minutes, set in settings. `work_check.py` as it stands: no exercise, the person
works through it, a panel in the corner says it is running. Each check is compared with two things,
which mean different things:

- **This morning's baseline:** has the day worn them down?
- **The check before:** what has the last half hour done?

**The self-rating is given once, at the start of the session** (decided 12 December). Asking it at
every check would interrupt the person and anchor them on their last answer, and a rating given after
seeing a result is worthless. So the person rates themselves once, and the machine measures the
change from there. The cost is that there is only one reference point per session, which makes
validation slower; `work_check.py --ask-rating` can still ask when a session is being used to
validate rather than to work.

### 3. Between checks

**The trigger is the breathing measurement** (decided 12 December). Breathing keeps being measured
between checks, and a sustained slowing is what raises the prompt.

The risk this carries, recorded so it is not forgotten: natural unguided breathing is the weakest
thing in the project. It was confirmed in 1 of 3 guided free blocks and in 1 of 3 live-meter tries,
and when it is not confirmed the unconfirmed estimate wanders between about 11 and 25. So the trigger
will mostly see nothing, and the danger is that it fires on noise, which tends to look like 25 to 30
breaths per minute. Two guards follow from that and should be built with it: **a prompt needs the
slowing to hold across several consecutive readings, not one**, and **readings above 25 per minute
should not count**. For a proof of concept a trigger that rarely fires is honest; one that fires at
random is not.

Two practical costs of running it continuously, which point towards short bursts rather than a
constant stream: the tone occupies the speakers and holds the volume up, which collides with calls
and music, and the camera is better left off except during checks. Camera on for 90 seconds every
30 minutes is about 3 % of the working day; camera on all day is a different product.

### 4. When a check says "more tired"

In the order the evidence supports them:

| Prompt | What is known |
|---|---|
| Stand up and move | The best supported of the three, and the only one that does not depend on this software being right. |
| A faster breathing pace | The pacer already runs at any pace. Slow paces calm; faster is the plausible energising direction. Not validated, and not tested here. |
| Cooler, brighter screen | See below. Modest, mostly self-reported evidence. |

**On the screen tint: the proposed yellow is the wrong direction.** Warm, yellow light is the
wind-down setting. For alertness during the working day the evidence points the other way: in an
office trial of 94 people, blue-enriched white light at 17 000 K improved self-reported alertness,
concentration and daytime sleepiness compared with 4000 K white [11]; lab work found 6500 K raised
subjective alertness against warmer light [12]. So if the app touches the screen when someone is
flagged tired, it should go **cooler and brighter**, not yellow. Keep the warm, f.lux-style shift for
the end of the day, where it belongs, and treat it as sleep protection rather than as an energiser.
The evidence is largely self-reported and mixed, and brightness may matter as much as colour.

### 5. The agenda: tasks sorted against the day

Added on 12 December 2026. **Built and tested on made-up days; no real day has been planned with it.**

You type in the day's tasks and rate each one from 1 (light) to 5 (demanding). The app predicts the
energy curve for the day and puts the demanding work where the energy is predicted to be, leaving the
light work for the dip. Fixed appointments keep their time; deadlines are respected; anything that
does not fit is listed rather than dropped.

**Where the prediction comes from, and why it is not made up.** One person's day cannot be predicted
from the handful of recordings this project has. So the curve starts as the pattern that holds for
people in general, and bends towards the person's own measurements as they accumulate:

- **Sleep pressure** builds from waking and does not let up: process S of the two-process model [13][14].
- **The body clock** works against it, strongest in the middle of the day: process C [13].
- **The early-afternoon dip is real and is not about lunch.** It appears in people who ate nothing
  and did not know the time, and is thought to follow the 12-hour harmonic of the body clock. A heavy
  lunch makes it worse rather than causing it [15].
- **Sleep inertia** makes the first hour after waking worse than the one after that.
- **Chronotype** shifts the whole clock-driven part by 1.5 hours either way [16].

**The numbers that produce this shape were tuned to match the pattern those papers describe. They are
not fitted to a published parameter set, and they have never been fitted to a person.** The curve is
a sensible default, not a measurement, and the app says so on every plan.

**How it becomes personal.** Every measurement that produced an energy value counts towards the hours
around it, and the whole adjustment is held back until there is enough of it, so three sessions cannot
redraw the day. The plan prints what share of the curve is the person's own: 0 % today. On a made-up
person who is flat in the morning and fine in the evening, 2 measurements moved the 09:00 prediction
by 5 points, and 8 measurements moved it by 10 and shifted the day's peak to 17:00.

**What this does not do.** It does not know what the tasks are, only the intensity typed in. It
assumes a task can go anywhere its deadline allows, which is false for anything needing other people.
It plans one day at a time, and it has never been tried on a real one.

### 6. The trap this workflow walks into

If the app always prompts when it says "more tired", it can never learn whether the prompt helped.
The next check will often read better simply because these numbers wander. Two things are needed
before any claim that an intervention works:

- **How much the numbers wander on their own.** Two checks back to back, nothing changed in between.
  Until that is known, no 30-minute change can be called real. This is the cheapest useful measurement
  left and nothing else should be trusted before it.
- **Sometimes not prompting.** Hold the prompt back on a share of the occasions when it would fire,
  and compare. Without that, every result is "the person got better after we did something", which
  is also what would happen if the prompt did nothing.

11. Viola, James, Schlangen, Dijk (2008). Blue-enriched white light in the workplace improves
    self-reported alertness, performance and sleep quality. *Scandinavian Journal of Work, Environment
    & Health* 34(4):297-306. 94 office workers analysed. Read as a summary only.
12. Chellappa and others, with Cajochen (2011), *PLOS ONE*: 6500 K light raised subjective alertness
    and suppressed melatonin more than warmer light. Lab study. Read as a summary only.

## The dashboard, from the hackathon partner

Merged on 12 December 2026 from `hackathon-csi.zip`. The partner built a local dashboard around this
project's measuring code and it now lives in [dashboard/](dashboard/). Their adapter was checked
against the current code: nothing it needs is missing.

**What it is.** `server.py` (standard library only, bound to 127.0.0.1) serves `index.html`, which is
self-contained: no fonts, no CDN, no analytics, and every request it makes is a relative path to the
local server. `sensors.py` imports `live_meter`, `eye_analysis`, `eye_minute` and `speaker_volume`
from `tools/` and posts numbers to `localhost:8000`. The analysis rules are unchanged, the camera
runs in its own process so it cannot disturb the sound, and only confirmed readings are sent.

**What it adds that this project did not have**

- **Five named breathing exercises**, with the pace written out: a square 4-4-4-4, a calm 4 in 6 out,
  a long 4 in 8 out, a double sigh, and the full sequence. `planner.suggest()` picks one from the
  last check. This is the "exercise to energise" the workflow asked for.
- **A 1.5-minute baseline** (`nulmeting`: 24 s paced, then 60 s free) against this project's 3 m 40.
  The free block is a full minute because the eye value needs one.
- **A rolling 60-second eye window**, re-analysed every second, instead of one block at the end.
  Checked against a 10-minute rolling window: 198 blinks, reading given.
- **A 60x demo clock**, so half an hour of the workflow takes 30 seconds.
- **Replanning on a measurement**: a break first, then light work, and deep work moved to the next
  workday's peak. Fixed blocks never move.

**Coere, and how it was made optional.** Coere is a cloud memory service and a sponsor of the
hackathon, so it stays. It was wired in as a dependency: the profile came from it, and the server
retried every 15 seconds forever until it answered. That is now turned around.

- **The app runs on a profile worked out on this laptop**, by `local_profile()` in
  [tools/energy_curve.py](tools/energy_curve.py): the person's peak and dip read off their own energy
  curve. No network, no account.
- **Coere is off unless switched on**, with `--coere` or `COERE_ENABLED=1`. Off, `_request` returns an
  empty answer and no connection is attempted at all. Checked by making any socket call raise: zero
  network calls, and every caller already treats an empty answer as "Coere knows nothing".
- **Switched on, it only fills gaps.** Where both the person's own measurements and Coere have an
  opinion, the measurements win.
- **Nothing is sent unseen.** Writing needs `--clock --learn` *and* Coere on, every sentence is
  printed to the terminal first, and `coere.outbox()` holds everything that left during the run.
- **Values coming back from the cloud are checked** before they reach the page, because they land in
  its markup and in an inline style. Only a real `HH:MM` or a sane number of minutes gets through.
- **`known` still means "this person's own pattern"**, whichever source it came from, so
  `explain()` cannot claim a personal dip that is really the published default shape.

**The self-rating, put back in** (12 December). The dashboard asks the Karolinska scale once, on
screen, before the first exercise, and refuses a second answer: a rating given after a value has been
shown tells you nothing, and asking at every check anchors the person on their last answer. Each real
measurement is then saved to [experiments/watch/](experiments/watch/) in the shape
`fatigue_summary.py` already reads, so a dashboard session feeds the table, the comparison and the
energy curve like any other. Demo and made-up data are never saved: a simulated day carries a made-up
date, and writing that would quietly poison the person's own curve.

**The two planners, joined** (12 December). They turned out to be complementary rather than
competing, and each kept what it was better at:

- **Laying out a normal day** is [tools/agenda.py](tools/agenda.py): tasks with an intensity from 1
  to 5, placed so the demanding work lands on the predicted peak and the light work in the dip. The
  dashboard now reads the real task list from [data/agenda.json](data/agenda.json) and shows that
  instead of its demo day, translating intensity into the words it already used (4-5 deep, fixed
  meeting, otherwise light).
- **Reacting to a measurement** stays [dashboard/planner.py](dashboard/planner.py): a break first,
  then light work, and deep work moved to the next workday's peak, with fixed blocks never moving.
- **The forecast** now uses the day-curve rather than a trend line. It was a linear extrapolation of
  the last four points, which needed at least two of them and could only ever run straight. It is now
  the published-plus-personal curve, shifted so it passes through the latest real measurement, so it
  shows the afternoon dip and the recovery after it and works from a single point. Without that curve
  there is no forecast at all, rather than a guessed one.
- **Where the peak and dip are** comes from `local_profile()`, so the replan sends deep work to the
  person's own best window and not to a fixed `09:00`.

**The small panel** (12 December). The full-screen dashboard is a demo view, not something to work
beside, so the same server now also serves [dashboard/panel.html](dashboard/panel.html): a narrow
panel that sits in the bottom right corner with two tabs, **Adem** (energy level, breathing rate and
wave, blink numbers) and **Agenda** (the suggested exercise and today's tasks).

- [dashboard/panel.py](dashboard/panel.py) opens it as an app window, no tabs and no address bar,
  placed in the corner above the taskbar. A page cannot size or place itself, so this is what makes
  it a panel rather than a browser tab. Without Edge or Chrome it falls back to an ordinary tab.
- It uses its own small browser profile, so the size is honoured even when the browser is already
  open and nothing touches the person's own profile or their logged-in sessions.
- The breathing exercise needs room, so starting it from the panel opens the full view, which begins
  the exercise straight away through the hook the partner already built.
- The full view is kept for the demo and for the exercise itself. Nothing was removed.

**The OME mark and the energy bar** (12 December). The app is called **OME** and its logo is a
battery whose block is the charge, drawn in exactly this project's colours (#0e0d0b, #daa64e,
#e9e1cd). The panel uses it twice over: the mark sits in the header
([dashboard/ome-logo.png](dashboard/ome-logo.png), cropped from
[docs/ome-titelkaart.png](docs/ome-titelkaart.png)), and the energy bar underneath is the same
battery, filling with the measured level. Brass above 34, ember (#e5703a) and slowly pulsing below
it, which is the empty-to-recovered story the film tells.

Three things had to be fixed before it behaved on a real screen, each worth remembering:

- **A browser window freezes when it is not focused.** The panel's clock stopped and the readings
  stuck the moment it lost focus. `panel.py` now starts the browser with background timer throttling
  and renderer backgrounding switched off. Those switches only apply to a browser process that is
  *starting*, so the panel uses its own profile folder.
- **The window's size is not the page's size.** On a scaled screen a window asked to be 380 wide laid
  the page out at about 250, and everything spilled over the edge. The panel is now sized from one
  `--u` unit tied to the viewport, so it is right at any width.
- **A panel that fails silently is worse than one that admits it.** An error while drawing used to be
  swallowed, leaving a frozen screen that looked alive. It is now written across the status line.

Taking a picture of the window to check it needs the same care: `GetWindowRect` reports in logical
pixels while `PrintWindow` draws in real ones, so an unaware capture quietly crops the right-hand
side and looks like a layout bug.

**Still to reconcile.** The thresholds differ: `FATIGUE_LIMIT 65` and `MIN_DROP 10` were chosen
freely, where this project's are fractions of published effects.

## Files

| Path | What it is |
|---|---|
| [tools/guided_breathing.py](tools/guided_breathing.py) | The guided session: plays the tones, records, analyses, saves. Start here. |
| [tools/pacer_window.py](tools/pacer_window.py) | The look and animation of the session window. |
| [tools/live_meter.py](tools/live_meter.py) | The live meter: continuous tones and listening, rolling rate, the dial with the line. |
| [tools/eye_minute.py](tools/eye_minute.py) | The camera minute: turns each picture into two eye-openness numbers. Also runs on its own. |
| [tools/eye_analysis.py](tools/eye_analysis.py) | Blinks, eye closure, the fatigued-to-energised value, the breathing comparison, and the sources. |
| [tools/agenda.py](tools/agenda.py) | Tasks, intensities, and the day sorted against predicted energy. |
| [tools/energy_curve.py](tools/energy_curve.py) | The predicted day-curve, how a person's own measurements bend it, and the sources for it. |
| [tools/work_check.py](tools/work_check.py) | The 90-second repeat check that runs while the person works, with the panel on screen. |
| [tools/fatigue_summary.py](tools/fatigue_summary.py) | Table of all measurements, and `compare` for the change between two of them. |
| [models/face_landmarker.task](models/face_landmarker.task) | Google's public face-landmark model (MediaPipe), used on the laptop only. |
| [tools/acoustic_breath_trial.py](tools/acoustic_breath_trial.py) | The earlier counted trials, and the shared analysis (`lag_consensus_v2` is the current rule). |
| [tools/breath_series.py](tools/breath_series.py) | Records counts against counted trials and prints the summary table. |
| [tools/tone_check.py](tools/tone_check.py) | 10-second check of tone strength per pitch and volume. |
| [tools/speaker_volume.py](tools/speaker_volume.py) | Reads and sets the Windows speaker volume, and restores it. |
| [tools/acoustic_probe.py](tools/acoustic_probe.py) | The very first 8-second test that the tone reaches the microphone. |
| [ui-export/](ui-export/) | Snapshot of the screen on its own: code, a sound-free preview, pictures of all six states, and the design sheet. |
| [experiments/acoustic-probe/](experiments/acoustic-probe/) | 15 counted and control trials, the tone check, and [series-summary.json](experiments/acoustic-probe/series-summary.json). |
| [experiments/guided/](experiments/guided/) | The five guided sessions. The fifth also holds the eye minute. |
| [experiments/live/](experiments/live/) | The three live-meter tries: a second-by-second timeline each, plus the measurements. |
| [experiments/watch/](experiments/watch/) | The work checks: breathing, blinks and the self-rating per check. |
| [dashboard/](dashboard/) | The local dashboard: server, the corner panel, the full view, sensor adapter, reactive planner, and the optional Coere client. [STARTEN.md](dashboard/STARTEN.md) explains running it. |
| [data/agenda.json](data/agenda.json) | The task list and each person's waking time, chronotype and working hours. |

Each recording is a `.json` report plus a `-features.npz` file with the 20-per-second measurements.
Guided session 1 stores one tone (`iq`); sessions 2 to 4 store three (`iq_20000`, `iq_21000`,
`iq_21500`). The first four trials and the two original scripts also still exist in another
local project folder, where the work started.

## Running it

Since 12 December this folder has its own Python: `.venv\Scripts\python.exe` (Python 3.10; the
packages and versions are listed in [requirements.txt](requirements.txt)). The breathing self-test
gives the same output as with the Python environment of another local project, which was used
until then and cannot run the camera part.

Run from the `tools` folder:

| Command | What it does |
|---|---|
| `python guided_breathing.py --label "who, where"` | Full guided session. |
| `python guided_breathing.py --paces 12,18,9,free --count-free` | Other paces, and asks the person to count in the free block. |
| `python guided_breathing.py --eyes --person A --label "where"` | Guided session with the camera on throughout. Checks the tone first, then asks the self-rating on screen. |
| `python guided_breathing.py --eyes --skip-check` | The same without the 6-second tone check beforehand. |
| `python guided_breathing.py --dry-run --no-window --eyes --kss 4` | Silent self-test including the eye part. No sound, no microphone, no camera. |
| `python eye_minute.py` | The camera minute on its own, without breathing. `--dry-run tired` tests it without the camera. |
| `python work_check.py --person A` | 90-second check while the person works. Run it again half an hour later. No self-rating asked. |
| `python work_check.py --dry-run` | Silent self-test of the check. No sound, no microphone, no camera. |
| `python fatigue_summary.py` | Table of all measurements. |
| `python fatigue_summary.py compare` | The change between each measurement and the one before it. |
| `python agenda.py --person A add "Write the report" -i 5 -m 90` | Add a task: intensity 1-5, minutes. `--at 14:00` fixes it, `--by 12:00` sets a deadline. |
| `python agenda.py --person A settings --wake 07:00 --chronotype evening --day 08:30-18:00` | Waking time, chronotype and working hours. |
| `python agenda.py --person A plan` | The day sorted against the predicted energy curve. |
| `python agenda.py --person A curve` | The predicted curve on its own. |
| `python energy_curve.py` | The published curve for all three chronotypes, for checking the shape. |
| `python guided_breathing.py --dry-run --no-window` | Silent self-test on a made-up signal. No sound, no microphone. |
| `python guided_breathing.py --dry-run --freeze 10.9` | Shows the window for 6 seconds at one moment, for design work. |
| `python live_meter.py --label "who, where"` | Live meter until Esc, 10 minutes at most (`--max-minutes`). |
| `python live_meter.py --dry-run` | The live meter window on made-up breathing at 13 per minute. No sound, no microphone. |
| `python live_meter.py --dry-run --no-window --seconds 60` | Silent self-test of the live meter. |
| `python tone_check.py --volumes 38,75` | Tone strength per pitch at two volumes. |
| `python breath_series.py summary` | Table of all counted trials. |

Rules that were followed and should stay:

- A real session plays sound and uses the microphone. Start one only when the person has said they
  are ready for it.
- Save the software's estimate before asking for a count, and do not change a rule after seeing
  the counts it will be judged on.
- The camera is switched on only by `--eyes`, `eye_minute.py` or `work_check.py`, and only when the
  person has said they are ready. The self-rating is given before the measurement, never after seeing
  the value.
- The person being measured can always see that it is running: the exercise says so on screen, and the
  work check keeps a panel in the corner. Do not add a hidden or silent measuring mode.
- Do not change the eye anchors after seeing self-ratings they will be judged on. If they need changing,
  fix the new ones first and test them on later sessions.
- The guided session and the live meter set the speaker volume to 75 % and put it back afterwards
  (it was 38 %). If one is killed halfway, check the volume by hand.
- If the live meter reports audio glitches, run it with `--block-ms 20` or higher.

## What to do next

1. **Raise the tone level** on the digital side so the strength check passes with room to spare.
2. **Repeat the guided session** on several people, in a few rooms, on different days, including
   empty-chair runs each time.
3. ~~Give this folder its own Python environment.~~ Done on 12 December.
4. **Close the natural-breathing gap:** more free blocks with counts, or a chest belt as a proper
   reference. Pressing a key per breath would not work, because the arm movement shows up in the signal.
   For the live meter specifically:
   - Run it for a few minutes while the person counts breaths for one of them, so a live reading is
     checked at least once.
   - Run it once with deliberately steady breathing and once with natural breathing, and note which
     was which. That separates "the meter cannot lock on" from "natural breathing is too irregular".
   - Let the guided intro teach it the direction of the breath, so breathing in is always drawn outward.
5. **Add a check for fast false alarms** (readings above about 25 per minute).
6. **Then machine learning**, on the labelled blocks, for two jobs: deciding whether a reading can be
   trusted, and combining the signals into one rate. With today's handful of recordings a model
   would only memorise them.
7. **Consider short frequency sweeps instead of steady tones.** Published research on phone-based
   breathing monitoring uses them to separate the chest from other moving things. That would address
   the "other people" and "tone strength" limits together.
8. **Fatigue** needs its own study with its own labels, such as sleepiness ratings or reaction-time
   tests. The eye minute and the self-rating are the first step. Next:
   - ~~One real session with `--eyes`, to see the camera speed, whether the face is found, and whether
     the blink durations look plausible.~~ Done on 12 December: all three were fine.
   - Then sessions at different times of day (rested morning, after lunch, late evening), so the
     self-ratings spread out. `fatigue_summary.py` shows whether the value follows them.
   - A personal baseline for blink duration, as already done for breathing.
   - A reaction-time test would be a stronger reference than a self-rating.
   - Two work checks half an hour apart, at a moment when tiredness is likely to change (late
     afternoon, or either side of lunch), then `fatigue_summary.py compare`.
   - A repeat check straight after another one, with nothing changed in between, to find out how much
     the numbers wander on their own. Without that, no change can be called real.
