# Soundboard maker

**Your family has already made the funniest film you will ever own. The trouble is that it's 22 minutes long and nobody has pressed play since it was recorded.**

The usual answer is to improve the video. Sharpen it, colour it, move it to a better cloud. This is a very logical solution to the wrong problem. Nobody at Christmas has ever said, "I'd watch that, if only it were in 4K."

The problem isn't the picture. It's the commitment. Watching a home video is an evening. Pressing a button that makes your brother shout "WHO MOVED MY CHAIR?" takes two seconds, and you will do it forty times.

So this doesn't make your video better. It makes it *smaller*. Give your AI agent a video, and you get back a page of cartoon pictures. Tap one and it says the line.

A photo album lets you see people again. It has always been oddly quiet about the fact that you can't hear them.

## What you get

- **The good lines only**, trimmed to the word, with music and room noise turned down. The sound is cleaned wherever your agent runs, not by an outside service.
- **A cartoon of each moment**, in a style chosen for the film: animated movie, newspaper cartoon, 1950s horror comic. Or keep the real pictures, which cost nothing and need no image tool.
- **"Who said it?"**, a page where you tap the person speaking, because you know your uncle's voice and a computer does not. If your agent can't show you a page, it sends you a file and you paste your answers back.
- **One file.** No app, no account, no subscription. Send it to your family, or put it on any website.

It works on old films too, if they are in the public domain or you have the rights. "They're coming to get you, Barbara" is wasted on a film you have to sit through first.

> Boards you put on the web count their views on a [public stats page](https://andsmi.goatcounter.com) unless you ask us not to. [What is counted, and how to turn it off](#this-skill-counts-views).

## Examples

Tap a picture to open the board, then turn your sound on.

<table>
<tr>
<td width="50%" valign="top"><a href="https://andsmi.github.io/soundboard-maker/examples/reefer-madness.html"><img src="examples/reefer-madness.jpg" alt="Play the Reefer Madness soundboard"></a><br><b><a href="https://andsmi.github.io/soundboard-maker/examples/reefer-madness.html">Reefer Madness</a></b><br>1930s film, public domain. Drawn as an exploitation movie poster.</td>
<td width="50%" valign="top"><a href="https://andsmi.github.io/soundboard-maker/examples/night-of-the-living-dead.html"><img src="examples/night-of-the-living-dead.jpg" alt="Play the Night of the Living Dead soundboard"></a><br><b><a href="https://andsmi.github.io/soundboard-maker/examples/night-of-the-living-dead.html">Night of the Living Dead</a></b><br>1968 film, public domain. Drawn as a horror comic.</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="https://andsmi.github.io/soundboard-maker/examples/reagan-one-liners.html"><img src="examples/reagan-one-liners.jpg" alt="Play the Reagan One-Liners soundboard"></a><br><b><a href="https://andsmi.github.io/soundboard-maker/examples/reagan-one-liners.html">Reagan One-Liners</a></b><br>White House recordings, public domain. Drawn as newspaper cartoons.</td>
<td width="50%" valign="top"><a href="https://andsmi.github.io/soundboard-maker/examples/wedding-1994.html"><img src="examples/wedding-1994.jpg" alt="Play the The Wedding, 1994 soundboard"></a><br><b><a href="https://andsmi.github.io/soundboard-maker/examples/wedding-1994.html">The Wedding, 1994</a></b><br>Home video. Drawn as a 1990s animated fairy tale.</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="https://andsmi.github.io/soundboard-maker/examples/family-christmas-1999.html"><img src="examples/family-christmas-1999.jpg" alt="Play the Family Christmas, 1999 soundboard"></a><br><b><a href="https://andsmi.github.io/soundboard-maker/examples/family-christmas-1999.html">Family Christmas, 1999</a></b><br>Home video. Drawn as a 3D animated movie.</td>
<td width="50%" valign="top"><b>Yours</b><br>It is on a tape in a cupboard. You know the one.</td>
</tr>
</table>

Each board is one file, kept in [`examples/`](examples). On the three public domain boards, the picture button swaps the drawings for the original stills. The family boards only have the drawings.

## Install

```bash
npx skills add andsmi/soundboard-maker
```

It asks which agents to install for. Or copy or link the `skill/` folder yourself, named `soundboard-maker`, into your agent's skills folder:

| Agent | Folder |
|---|---|
| Codex, Gemini CLI, GitHub Copilot | `~/.agents/skills/` |
| Claude Code | `~/.claude/skills/` |
| Cursor | `.cursor/skills/` in your project |

An agent without skills support can still use it: tell it to read `skill/SKILL.md` and follow it.

Then ask your agent: **"Make a soundboard from this video: ~/Movies/christmas.mp4"**

If your agent runs in the cloud, attach the video to your message instead. The whole video then goes to that service, so think about who is in it.

## What you need

- An AI agent that can run commands on your computer: Claude Code, Codex, Cursor, Gemini CLI, GitHub Copilot and others. It uses the open [Agent Skills](https://agentskills.io) format. A chat app can do it only if it can run commands and take a video upload; ask it, and it should tell you.
- A Mac or Linux computer with `ffmpeg` and `uv`. Your agent can help you install them. It has been used on a Mac; Linux should work but has not been tried.
- For drawn pictures: Codex, Antigravity (`agy`) or an OpenRouter key. The stills being drawn are sent to that service. Without one, you get stills from the video.
- Patience for the first run, which downloads the speech and sound-cleaning models.

## Good to know

- Movies can come from a single file, a plain folder or a Plex server, on this computer or over SSH. Subtitles come from the movie, from Plex, from your own `.srt`, from OpenSubtitles, or as a last resort by listening to the film.
- `skill/` is the whole skill: instructions for the agent, plus three Python scripts that you can also run by hand.
- Boards are kept in `~/soundboards`, outside this repo, because they hold movie audio and stills. `sb.py set-boards PATH` changes that. A folder called `boards/` here is ignored by git.
- Your setup (where movies are, how to publish) is saved in `~/.config/soundboard-maker/config.json`, outside this folder, so the skill can be shared without it. Tokens are never copied there, only where to find them.

- If the people in your video might not want to be on the internet, ask them first. This applies double to children, and to anyone who controls the Christmas menu.

## This skill counts views

**We put a view counter in every board you publish, and it is on unless you tell us not to.** We want to see where boards end up and how much they are used, and you can see exactly what we see: **[public stats for everyone](https://andsmi.goatcounter.com)**.

**To turn it off,** tell your agent "don't count views", or run `sb.py set-count no`. If a board is already online, publish it again after that.

| Sent | Never sent |
| --- | --- |
| The website the board is on, such as `example.github.io` | The full address of the page |
| A random number for the board | The title, names or quotes |
| A summary, such as "Animated movie, home video, 10 buttons" | Which buttons people tap |

The counting is done by [GoatCounter](https://www.goatcounter.com/help/privacy). It uses no cookies. It sees each visitor's IP address, as any website does, and says it does not store it. It does keep totals for browser, system, country and similar.

Not counted: boards you have not put on the web, boards from films you have no right to publish, copies opened as a file or on a home network, and visitors whose browser asks not to be tracked. Your agent tells you about the counter before your first publish, the tool repeats it each time it makes the file, and every counted board says so at the bottom of the page.

## Say thanks

[![Tip andsmi on Ko-fi](https://img.shields.io/badge/Ko--fi-tip%20andsmi-ff5e5b?logo=ko-fi&logoColor=white)](https://ko-fi.com/andsmi)

Soundboard maker is free, by [andsmi](https://github.com/andsmi). Economists will tell you that nobody pays for something they already have. Economists are not much fun at parties. If it made you laugh, [leave a tip](https://ko-fi.com/andsmi). A star is good too.

Every board has a "Make my own" button with instructions visitors can copy into their own AI tool. Ask your agent to leave it off if you like.

After your second board, the skill mentions the tip jar once. It never asks again. Boards made from public domain films or your own videos also carry a small coffee cup that links there; ask your agent to leave it off if you like.

## Rights

You are responsible for the films you use and what you do with the result. Only publish boards made from films you have the rights to: public domain, your own footage, or licensed clips. `sb.py publish` refuses to put a board on the web until you say which of these it is. Boards from other films are for private use, and private use is not automatically legal everywhere.

The skill does not remove copy protection, and it contains no film audio, stills or subtitles. Public domain status depends on the copy (a restoration or new score can have its own copyright) and on the country. This is not legal advice.

## License

MIT, see `LICENSE`. It covers the skill, not the films you use it on.
