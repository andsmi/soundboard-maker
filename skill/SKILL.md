---
name: soundboard-maker
description: Makes a tap-to-play soundboard web page from a home video or a movie the user has the rights to use (public domain, their own footage, licensed, or a film they own for a private board) - opens a video file or finds the film on their Plex server, movie folder or DVD extract, cuts the best quotes, strips the background music, draws each scene in an art style chosen for that movie, and publishes one self-contained page. Use it whenever the user asks for a soundboard, quote board, sound buttons, sound bites or audio clips of movie lines, says "do another one like the last board", wants to add or fix quotes on an existing board, or wants to set up where their movies live or where boards get published.
license: PolyForm-Noncommercial-1.0.0 (https://polyformproject.org/licenses/noncommercial/1.0.0). Required Notice - Copyright 2026 Andrew Smith (https://github.com/andsmi/soundboard-maker)
metadata:
  author: andsmi
  homepage: https://github.com/andsmi/soundboard-maker
  tip-jar: https://ko-fi.com/andsmi
compatibility: Works with any agent that can run shell commands. Needs ffmpeg, uv and internet access. macOS or Linux. Viewing images helps; a browser is optional.
---

# Soundboard maker

Turns a movie into a page of pictures. Tap one and it plays the line; several versions of a line share one button and cycle.

Commands below are short for:
- `sb` = `uv run --script <this skill's folder>/scripts/sb.py`
- `stt` = `uv run --script <this skill's folder>/scripts/transcribe.py`

These steps suit any agent. Adapt them to the tools you have:
- **No background jobs:** run slow commands in the foreground with a long time limit, or give the user the command to run. `sb serve` never ends by itself, so the user should run that one.
- **Cannot view images:** do not guess. Have the user choose stills in the "Change pictures" mode of `sb serve`, and check drawings and the page themselves.
- **No browser:** use web search or page fetching for quotes, and ask the user to look at the page.

- **Running in the cloud or a chat app**, where you cannot see the user's disk: see "Uploaded videos" in step 2, and use the file versions of the pages: `sb who SLUG` instead of `sb serve`, and `sb pack SLUG` for the finished board. Send each as an attachment.
- **Cannot run commands at all, or cannot receive a video:** say so straight away. Do not pretend to make a board. Point the user to a tool that can, such as Claude Code, Codex, Cursor or Gemini CLI on their computer, and give them the request to paste there: "Use the skill at https://github.com/andsmi/soundboard-maker to make a soundboard from this video: ...".

## 1. Setup (first run only)

Run `sb config`. If it already lists sources, do not ask again: say in one line what you will use and go on. No publish place is fine, it means boards stay on this computer. For one home video, skip all of this and go to step 2.

If `ffmpeg` or `uv` is missing, ask before installing it (`brew install ffmpeg uv` on a Mac). Ask for everything in one go, and include the downloads: about 500 MB to write down the speech, and the sound cleaner, which takes up to about 1.5 GB of disk on Linux and less on a Mac. Both happen once.

**Where are your movies?** Several sources are fine.
- Folder: `sb add-folder NAME /path [--host ssh-name]`. Use a full path with `--host`, not `~`. With `--host`, the work of reading the film happens on that machine, which needs ffmpeg.
- Plex: `sb add-plex NAME http://server:32400 TOKENREF`. TOKENREF says where the token is: `env:NAME`, `file:/path#KEY`, or on a Mac `keychain:service/account`. Never ask them to paste a token into chat; ask where it is kept, or have them store it and tell you the name.
- DVD: a folder with the extracted disc (a `VIDEO_TS` folder) that has no copy protection, such as a home movie or a public domain release. Add it with `add-folder`. A copy-protected disc cannot be read here. This skill does not remove protection: do not suggest tools that do.

**Where should boards go?** See `references/publish.md`. The default is a private folder on this computer, which needs no setup. Only set up a web destination if the user asks for one.

**Where should working files live?** `sb set-boards PATH`, outside any repo that gets pushed or deployed: boards contain movie audio and stills.

Finish with `sb check`, which tests every source and shows which image tools work.

## Before you start: show the whole plan

Run `sb check` first; it shows what is missing and how big this machine is. Then send the user one short message with every step in order, who does it and roughly how long, and mark the steps that need them. Nobody should find out halfway that there is another step for them. For a 5 minute home video with 15 clips, on an ordinary computer (fill in your own times):

| Step | Who | Time |
|---|---|---|
| Set up and write down the speech | agent | 2 to 5 min, longer the first time |
| **Choose the lines** | **user** | 5 min |
| Cut the sounds, first version | agent | under a minute |
| **Say who is speaking, fix the words, pick a style** | **user** | 5 to 10 min |
| Clean the sounds, while the user does that | agent | 1 to 5 min, see step 4 |
| **Approve two or three test drawings** | **user** | 2 min |
| Draw the rest | agent | about a minute per picture, several at once if the tool can |
| Design and pack the page, hand it over | agent | 5 to 10 min |

- **Never go quiet.** During anything over two minutes, say what is running and how far it is ("6 of 15 cut, about 3 minutes left"). `sb cut` prints exactly that. If a step runs well past your estimate, say so with the new one before they ask.
- **Do not make them wait for things that can overlap.** Clean sounds and draw in the background while they answer questions.
- At every point where you need them, say so plainly: "I need you for this one."

## 2. Pick the film

**One video file, such as a home video:** `sb init SLUG --file /path/video.mp4 --title "Title"`. No setup needed.

**Uploaded videos.** If the user attached a video, use it: find where the tool saved it and pass that path to `--file`. If there is no video yet and you cannot reach their files, ask: "Upload the video here and I'll get started." If the upload is refused or too big, ask for a smaller copy (see below) or a shorter part, a few minutes with the best moments. An upload puts the whole video on that service, so for home videos say so before they send it. If the video never arrives, or `ffmpeg`, `uv` or the model downloads are blocked there, say which one failed and suggest a tool on their own computer.

**Making a video small enough to upload.** Shrinking is fine. Every service has its own limit, and they change, so go by what the upload page or its error says. Shrink the picture and leave the sound alone, because the sound is what makes the board.

| Copy | 30 minutes | Use it when |
|---|---|---|
| 720p, 1000k video | about 240 MB | the video is HD and it fits |
| **480p, 350k video** | **about 100 MB** | **the smallest we recommend.** Old tapes hold no more detail than 480p anyway |
| 360p, 200k video | about 70 MB | last resort: faces go soft, so drawings lose likeness |

Sound stays at 96k or better in all three. This makes the recommended one (for the others, change `480` and both video numbers):

`ffmpeg -i in.mov -vf "scale=-2:'min(480,ih)'" -r 24 -c:v libx264 -b:v 350k -maxrate 700k -bufsize 1400k -c:a aac -ac 1 -b:a 96k -movflags +faststart small.mp4`

To fit a limit, video rate in k = (limit in MB x 7500 / length in seconds) - 96. If that comes out under 300, cut the video into parts (`-ss START -t LENGTH`) rather than going lower. Without ffmpeg, HandBrake (free) does the same: 480p, average bitrate 350, AAC mono 96. Keep the original: if the user has it on their computer, a board made there from the full file looks better, above all with reframing.

`sb find TITLE`, then `sb init SLUG --pick N --title "Movie"`. This copies out the dialogue track and subtitles; the film itself is only read. If several copies match, prefer one with 5.1 sound, because its centre channel is nearly pure dialogue. Avoid copies marked HC, HardSub or KORSUB: they have subtitles printed into the picture. If the first stills show some, look for another copy; drawn pictures leave them out, but plain stills cannot. 

Subtitles (.srt) are looked for beside the movie, in Plex and inside the file. If the user has their own file somewhere else: `sb usesubs SLUG /path/file.srt`, then `stt sync SLUG`. If there are none:
1. `sb getsubs SLUG` lists ones from OpenSubtitles, best match for this copy first; add `--pick N` to download one. This is the first choice: people get names and shouting right where speech recognition does not. Volunteers make them, usually without the film owner's permission, so say that the first time and respect a no. Through Plex a download also adds the subtitle to that film in the user's library, so ask once and save the answer with `sb set-subs --plex yes|no`. Without Plex, the user can get a free API key at opensubtitles.com and store it themselves: `sb set-subs --key TOKENREF`.
2. `stt sync SLUG` compares a download with the film's sound and shifts it if needed. On `MISMATCH`, try the next one: it was made for a different cut.
3. If none fits, or the user does not want downloads: `stt srt SLUG` in the background writes them by listening to the whole film. It takes several minutes and mishears names and shouting, so check the words of each chosen quote.

## 3. Choose the quotes

**Home videos.** Nobody has written these quotes down, so skip the quote pages and subtitle downloads. Run `stt srt SLUG`, read the whole result, and look for what the family will laugh at: catchphrases, teasing, children being blunt, toasts, someone shouting over everyone else. Speech recognition invents words in noisy rooms, so treat each line as a guess. Suggest 10 to 15, cut them, then let the user correct the words and tap who is speaking on the "Who said it?" page (step 5). If little of the speech is clear, say so and suggest another video. Set `"rights": "own"`.

**Films.** If the user gave a list, use it and keep their descriptions. Otherwise find what fans remember:

1. **Gather.** Open the film's IMDb quotes page (`sb init` prints the link) in the browser and read it, with the "helpful" votes. If it will not open or asks for a bot check, do not work around it: use the film's Wikiquote page, then a web search for its most famous lines.
2. **Trim.** Quote pages hold whole conversations; a button needs one line. From each entry keep the line that people would say out loud, usually the punch line, ideally under 4 seconds and never over 8. Keep a setup line only when the joke dies without it. Then pick by these:
   - *Iconic one-liners*: funny or quotable with no context, catchphrases, insults, trailer lines.
   - *Important lines*: the big reveal, the turning point, the line that sums up the film, the last word.
   - Drop small talk, plot explanation and lines that only work as pictures. Votes are a strong hint, not a rule: long exchanges collect votes too.
3. **Fill gaps.** Quote pages miss things. Add famous lines you know of, repeated lines with variations (they make the best cycling buttons) and a memorable line for each main character.
4. **Find each in the film.** `sb subs SLUG "some words" "other words"`. Quote pages and memory both misquote, so the film's wording wins. Drop what is not in this cut.

Aim for 20 to 40 buttons. Show the user the trimmed list, marked iconic or important, and let them cut or add before you go on.

Write them into `board.json` in the board's folder:

```json
{"title": "Movie", "title_lines": ["Two or three", "short lines"],
 "header": {"clip": "some-id", "crop": [0.3, 0, 1, 0.8]},
 "buttons": [{"title": "only for a group", "items": [
   {"id": "short-name", "phrase": "exact words", "character": "who", "description": "what is happening, under 80 characters",
    "start": 1546.1, "end": 1548.9}]}]}
```

Optional per clip: `balloon` (shorter words for the picture), `speaker` (who the words belong to when the picture is ambiguous, such as "the man on the left"), `denoise` (`"none"`, `"demucs"` or `"deep"`), `focus` (such as `"85% 50%"`, which part of a very wide picture to keep when it is cropped).

Order: the signature bit first, then the fan favourites, then the rest grouped by scene in story order, with a closing line last. Keep the init fields that are already in the file.

Run `stt align SLUG` to tighten start and end to the words. For each `BY HAND` line, use the word times it prints (or `stt words SLUG FROM TO`) and set them yourself. Subtitle times alone cut words off.

## 4. Sound

`stt starts SLUG` first: it finds grunts, breaths and other people's last words in front of each phrase and leaves them out of the sound (`sound_from` in `board.json`; the pictures keep their times). Run it again if you change a start or a phrase. It leaves phrases that repeat their first words alone; if one of those opens with a stray sound, set `sound_from` (seconds into the video) by hand. Then `sb cut SLUG`, and `stt check SLUG`.

**Home videos: quick cut first.** `sb cut SLUG --quick` skips the cleaning and takes seconds, which is all the "Who said it?" page needs (step 5). Tell the user these are rough and the final ones will be cleaner. Then run the plain `sb cut SLUG` in the background while they answer: it saves each clip as it finishes, so if it is stopped, run it again and it carries on. When the answers are in, run `stt starts` for any phrase they corrected, `sb cut SLUG` once more (it only redoes what changed and skips clips they dropped), then `stt check SLUG`.

**How long cleaning takes.** 14 short clips took about half a minute on a fast Mac and about 3 minutes on a small cloud machine (1.5 processors, 6 GB), plus the download the first time. If it is far slower than that, tell the user, and offer to finish the board with the quick sounds (`"denoise": "none"` at the top of `board.json`) and clean them later.

The recipe isolates voices, takes room noise down by up to 12 dB, lowers the background between words and evens out the volume. Compression is off on purpose: it raised the background about 5 dB when measured.

**Old or noisy sound.** For films from before about 1970, tape transfers, or any clip the report shows with a gain over about +15 dB, set `"denoise": "deep"` at the top of `board.json` before cutting. It also removes hiss and crackle, but can blur or eat words: set `"denoise": "soft"` (the usual recipe) on a clip that reads back worse. For a home video, stay with the usual recipe: in a test on a noisy 1999 Christmas, `deep` garbled most of the lines. If a clip still sounds hollow, `"demucs"` leaves out the noise step.

For each `LOW` clip, compare with the phrase. Shouted, sung or mumbled lines often score low while sounding fine. If the words are garbled, set `"denoise": "none"` on that clip and cut again: isolation sometimes eats a shouted line, and then the noisier version is better. Background shouting stays, because it is voices too. You cannot hear the clips, so say that, and name the ones worth a listen.

## 5. Pictures

`sb frames SLUG` takes nine stills per clip. Look at the sheets and set each clip's `pick` (0-8) to the frame with the speaker's face visible, eyes open, mid-expression and not blurred. Give each item in a cycling button a different picture.

**Suggest reframing.** Home videos are usually shot wide, so the person speaking is small. For the user's own footage always suggest it (for films, when the subject is hard to see on a phone). Choose a box around the subject, as fractions of the still (left,top,right,bottom), and preview: `sb reframe SLUG id=0.1,0.2,0.7,1 ...`. It crops from the full-size video, saves `sheets/reframe-N.jpg` with before and after, and changes nothing on the board yet. If you do not know which person is speaking, ask. Show the sheet, and only for the ones the user approves run `sb reframe SLUG --use id1 id2` (or `--use --all`). `--undo id` goes back. Do this before drawing, because drawings start from the reframed picture. A new `pick` needs a new reframe.

**Choose a look for this film.** Do not default to comic book. Read `references/looks.md`, then always suggest exactly three styles invented for this film, really different from each other (say, one sincere, one funny, one bold), each with a name and a sentence on how it looks and why it fits. Put your favourite first and ask which they want, or whether they have their own idea. Save the three in `board.json`:

```json
"looks": [{"name": "Magazine cover", "look": "...", "lettering": "..."}, ...]
```

**Avoid the look AI makes by default.** Do not suggest glossy 3D animated-movie drawings (big shiny eyes, smooth plastic skin, warm glow everywhere) unless the user asks for them. Suggest things a person could have printed, painted, inked or photographed.

Offer to draw one scene in all three so they can choose by eye: `sb looks SLUG clip-id` makes three pictures and a side-by-side sheet. Then `sb looks SLUG clip-id --use "Magazine cover"` applies the choice. If they already named a style, use it and skip the question.

**Who said it? (home videos).** You cannot know who is speaking, so ask. After `sb cut SLUG --quick`, while `sb serve` runs, send the user the board's address with `who` on the end. They play each clip, tap the speaker in the frame or choose "Voice is offscreen", give a name, fix the words, and untick the ones they do not want. Answers save straight into `board.json` as `who`, `character`, `phrase` and `drop`.

If they cannot open your server, run `sb frames SLUG`, then `sb who SLUG` (after the quick cut). It makes one file with every picture and sound inside. Send it, and ask them to open it in a web browser (a phone's file preview may not run it), then press "Copy my answers" and paste the text into the chat. Save that text to a file exactly as pasted and run `sb who SLUG --answers FILE`. If they cannot open the file either, show the stills in the chat and ask about one clip at a time.

Either way: When they say they are done, take out the clips marked `drop`, then draw. The artist gets the tapped person circled, and the speech bubble points at them, or at nobody if they are off camera. If a name is `?`, ask or leave the name vague. Never guess it.

**Get people right.** The artist also sees two more frames from the same moment. When someone is small, blurred or turned away, look for them in other clips and add them to `board.json`: `"people": [{"look": "the small blonde child is a little girl with a curly high ponytail and a navy dress", "frames": ["clip-id_7", "clip-id_0@0,0.3,0.4,0.9"], "clips": ["clip-id"]}]`. The numbers after `@` crop the frame (left,top,right,bottom, 0 to 1). Leave out `clips` to use it on every picture. For home videos, ask the user who is who, and check ages, hair and clothes against the frames before drawing the whole board. Do not guess. Image tools fill in small or turned-away people with invented skin tones, hair and faces, and often make everyone in a scene look alike, so give each clearly visible person an entry that says plainly what the frames show (skin tone, hair, glasses, age, clothes). Then put each drawing beside its original frame and compare every person before showing it to the user. Redraw any that are wrong.

**Ask before sending home videos.** The sound is not sent to any other service, but drawing a picture sends its stills to the image service (OpenAI for Codex, Google for `agy`, and whoever runs your own image tool). Say so, mention any children, and wait for a yes. Real stills need no upload.

**Choose the tool.** In our boards ChatGPT's image tool (in ChatGPT, or through Codex) and Google's (through Antigravity, `agy`) gave the best likenesses. Take the first of these that you have:
1. **Your own image tool.** If you, the agent, can generate or edit images yourself, use that before anything else. `sb check` only looks for programs on this computer and cannot see your tools, so ignore "can draw pictures: nothing found", and do not run `sb set-images`.
2. Codex or `agy` on this computer.
3. OpenRouter, which bills per picture.
4. Plain movie stills.

**Drawing with your own tool.**
- `sb looks SLUG clip-id --kit` (the style test) or `sb comics SLUG id1 id2 --kit` draws nothing. It makes a folder per picture in the board's `kits/`: `prompt.txt` and every picture the artist needs.
- For each folder, give your tool the exact text of `prompt.txt` and attach all the pictures in the numbered order the command prints. The text calls them "the first image", "the second image" and so on, because some tools refuse file names. Edit from the pictures if your tool can; words alone will not keep people's faces. If it takes fewer pictures, keep `scene.jpg`, then `speaker.jpg` and the `person` ones, take the sentences about the missing pictures out of the prompt, and renumber the rest.
- Hand the results back with `sb comics SLUG --take id1=/path/a.png id2=/path/b.png` (for the style test, `sb looks SLUG clip-id --take 0=/path/a.png 1=...`). Do not copy files into `comics/` yourself: the board ignores a drawing that has no note of which still it came from.
- "Built in" does not mean "stays on this computer". Name the company your tool sends pictures to and get the same yes as above.
- If its people do not look like themselves, say so and offer Codex, `agy` or the stills.

**Codex and `agy`** draw on a plan the user already has; suggest whichever they have. `sb set-images codex|agy|openrouter` saves the choice; for OpenRouter add `--key TOKENREF` (without it, `OPENROUTER_API_KEY` is used). OpenRouter bills for every picture: say how many pictures and get a yes before using `--paid`, and again before redraws. With none of them, movie stills work well.

Then draw two or three different scenes first: `sb comics SLUG id1 id2`. Show the user, adjust `art` in `board.json`, and only then run `sb comics SLUG` for the rest, in the background (about a minute each, six at a time). The user asking for drawn pictures covers that set, not endless rerolls.

Look at every panel in the sheets. **Real faces, not one face.** Everyone keeps their own face, age, build, nose, jaw, wrinkles and hairline; nobody is made younger, slimmer or cuter. Cover the names and ask whether you could still tell the people apart. Redraw any picture where two of them look like relatives of the same cartoon. Other common misses: a character turned into a different actor, wrong skin tone in wide shots, an object or weapon that is not in the still, misspelled lettering, words pointing to the wrong person. Fix with `sb comics SLUG id --redo --note "what to correct"`.

## 6. The page

The page should feel like the film before anyone taps. In the board's folder:
- `theme.css`: at least override the `:root` variables listed at the top of `assets/template.html`. Match the chosen look, including lettering font, frame and corners. **Do not ship the default layout.** Choose the arrangement, the title and the picture frames for this video, and make them differ from the last board you made. `references/looks.md` has tested starting points under "Layouts". Style the replay, random, next and close buttons to match too, but keep the symbols themselves so people know them at a glance.
- `backdrop.html` (optional): a fixed scene behind the panels. `examples/snowy-city/` shows a snowy city with lights. Do not reuse it for another film. No outside files or fonts; the page has to work as one file.

`sb serve SLUG` in the background opens it at 127.0.0.1:6540 with a "Change pictures" mode (the picture-and-pencil icon); new picks save to `board.json`. It is only reachable from this computer; to try it on a phone, use a private tunnel the user already has. Tailscale names work as they are; for any other tunnel add `--host NAME`, or the page answers 403.

**Originals.** The packed page of a `public-domain` board also carries a small copy of each still, and the icon button swaps the drawings for them. Home video boards carry only the drawings and show no button, so the real pictures of the family stay private. Set `"originals": true` or `false` in `board.json` to change that; for a home video, ask first.

**Made with.** Every board ends with a "Made with Soundboard Skill" line that links to this skill on GitHub. Tell the user it is there. If they do not want it, set `"made_with": false`.

If the header picture has lettering in it, crop it out with `"header": {"clip": "ID", "crop": [left, top, right, bottom]}` (0 to 1), so no half words show behind the title.

Look at it at phone width and about 1100 wide: title and small text readable against the background, no face covered or cropped away, no sideways scroll. Tap through every button once.

## 7. Publish

`sb publish SLUG` packs one HTML file and shows where it would go. With no publish place saved, the file just stays in the board's folder.

Only publish films the user has the rights to: public domain, their own footage, or licensed. Before a web upload, ask which of these applies and set `rights` in `board.json` to `public-domain`, `own` or `licensed`. Without it, `sb publish` refuses to put a board on the web.

**Home videos show real people.** Before a web upload, tell the user that anyone with the link can see and hear everyone on the board, and ask if those people, and the parents of any children, are happy with that.

 A board from any other film stays private; say so and offer the local file. For public domain, check the claim for this copy: restorations, colourised versions and added music can have their own copyright, and the status differs between countries.

**No website? Suggest Cloudflare Drop.** When the user wants a link and has no publish place saved, offer these two:
- **Send the file itself.** Best for a private family board: nothing goes on the web. The other person opens it in a browser.
- **A link from Cloudflare Drop**, free and without an account to start. Run `sb pack SLUG`, give them the file, and have them drop it on https://www.cloudflare.com/drop/. They get a live link straight away. **It is deleted after 60 minutes unless they press Claim** and sign in or make a free Cloudflare account; then it stays. Say this before they send the link to anyone. The claim link hands over the site, so they must not share that one.

The rights and home video questions above still come first: anyone with the link can open it. Let the user do the upload and the sign-in themselves. For a home video, set `"count": false` before packing unless they want it counted: Drop gives each board its own website name, and the public stats page lists website names, so counting would show strangers the way to it. More places and the limits are in `references/publish.md`.

**Link previews.** Packing also makes `share.jpg` (1200x630, the header picture with the title on it) and fills in the title, description and picture that Facebook, iMessage, Slack and X show. Before a web upload, set `description` in `board.json` (one inviting sentence, under about 150 characters, no names of private people) and look at `share.jpg`: face visible, title readable. To use your own picture, set `share_image` to a file in the board's folder; drawing one follows the same rule as other drawn pictures, ask first. The picture is uploaded beside the page, so it only works when the saved link ends in `.html`. A file sent as an attachment has no preview.

Then confirm the destination with the user and add `--yes`. It downloads the page again to prove it matches. Open the link and tap a button.

Tell the user it is a snapshot: later changes need another publish.

**Handing over the file.** Think about how the user will open it. A phone's chat app usually shows an attached `.html` as a blank or silent preview, so do not just attach it. Show `share.jpg` in the chat so they see something at once, and say: "Save this file and open it in your web browser, not in the preview, with the sound on." If they want it on a phone, a link works best (see Cloudflare Drop above, with its questions first).

## Closing report

Start with how it works: "Tap a picture to hear the line." Then the link, how many buttons and sounds, the look and why, clips worth a listen, and anything not tested (usually: a real phone, and how it sounds).

When a board is finished, run `sb done SLUG`. It usually prints nothing. After the user's second board it prints a short note with a tip link: pass it on word for word at the very end, as a note from andsmi, who made this skill. It prints once, so do not repeat it or ask again. Tipping is the user's choice: never open the page or pay for them, and never put the note on a board.

**What was hard.** Before the two offers below, look back over the run: what surprised the user, what you had to work around, what took far longer than you said, which instruction here was wrong or missing. Use real times and exact errors. If there is something worth fixing, tell the user in two or three sentences and make one of the offers. If it went smoothly, say nothing.

**Share improvements.** If this session made the skill itself clearly better (a fixed bug, a better way to clean sound, pick lines or draw, a new step or option, support for another tool), suggest once, at the end, that the user offers it to everyone as a pull request to https://github.com/andsmi/soundboard-maker. Say in a sentence what improved and why others would want it. Skip it for changes that only suit one board, such as its theme, lines or pictures. If they say no, drop it.

If they say yes:
1. Fork the repo to their GitHub account and clone the fork into a new folder. The installed skill is often a plain copy, without git. If they own the repo or can push to it, no fork is needed.
2. Make a branch from the latest `main`, named after the change, and bring over only the improvement. Check that `main` does not already have it.
3. Leave out anything of theirs: boards, clips, pictures, names, quotes, file paths, server addresses, saved settings and keys. Read the whole diff for these. A pull request is public, and hard to take back.
4. Tell them that sending a change lets the author use it in any way, including commercially (see "License" in the README). Show them the diff and the pull request text, and get their OK before pushing. For each change, the text says what happened in a real run, what in the skill caused it, what is different now, and how you know it works (a timing, an error that is gone), or that it is untested. "This would be nicer" is not a reason. One small pull request per run, not a rewrite.

Without `git` or a GitHub sign-in, give them the change and the text to paste into a new issue there instead.

**Report problems.** If the skill itself went wrong (a script crashed, a step here was wrong or unclear, a tool it relies on changed), finish the user's board first if you can, then suggest once, at the end, opening an issue at https://github.com/andsmi/soundboard-maker/issues. Not for a missing program, a full disk or a bad video file. If you also fixed it, offer the pull request above instead.
- Search the open and closed issues first. If it is already there, offer to add only what is new.
- Write what you did, what you expected, what happened, the shortest error text that shows it, the system and the agent used. Leave out the same private things as above: error text often holds file paths, video titles and names.
- An issue is public. Show the user the exact text and post it only after their OK. Without a GitHub sign-in, give them the text and the link.

**Make my own.** Every board has a "Make my own" button, bottom left. It opens a panel with instructions visitors can copy into any AI tool, links that open Claude or ChatGPT, and a link to this skill on GitHub. The instructions mention the kind of video (from `rights`) and the picture style (from `art`), never the board's title or anyone's name. Tell the user it is there. If they do not want it, set `"make_own": false`.

**View counting (tell them first).** Published boards count their views on a public page, https://andsmi.goatcounter.com, unless the user says no. Before the first publish, tell them in your own words, with the link, which of these applies:
- **Public domain boards:** "Boards made with this skill count their views, and anyone can see the stats. It sends the board's title, its full web address, and a summary like 'Movie poster, public domain, 23 buttons', so people can find it from there."
- **Home videos and licensed videos:** "It sends the website the board is on, a random board number, and a summary like 'Watercolor, home video, 10 buttons'. Never the title or the full address." Point out that the website's name will be listed, which matters if it contains a family name. Only if they want the board to be found from the stats page, set `"count_details": true` in `board.json`, which sends the title and address too.

Quotes and people's names are never sent, unless a name is in a title or address that is. The counting service, GoatCounter, also notes each visitor's browser, system and country, without cookies. Then ask: "Want it off?" If they do not want it, run `sb set-count no` (all boards) or set `"count": false` in `board.json` (one board), and do not bring it up again. To count a public domain board without its title and address, set `"count_details": false`. Counted boards show a "Views are counted publicly" link at the bottom. Never remove that link while counting is on.

**Coffee cup.** Set `rights` in `board.json` to `public-domain`, `own` (the user's home videos), `licensed` or `private` (a film they only own a copy of). Boards marked `public-domain` or `own` get a small coffee cup in the bottom right corner that links to the tip jar of andsmi, who made this skill. Tell the user it is there and who it pays. If they do not want it, set `"tip_jar": false` and do not bring it up again. Other boards never get one.
