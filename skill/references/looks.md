# Choosing a look

The look should come from the film's own world, so that someone who knows the film smiles at the first screen. Start from these questions: When and where is it set? What printed or painted thing would exist there? What is the light like? Is the film sincere, silly or tense? Then pick a medium, a palette and a lettering idea that agree with each other.

Describe the qualities, not an artist's name: medium, line, light, palette, texture. It gives steadier results, and some image tools refuse names.

| Film | Look | Lettering | Page |
|---|---|---|---|
| Jingle All the Way | 1990s superhero comic, bold ink, halftone, newsprint | white speech balloon | red and gold, snowy city, string lights |
| Titanic | sweeping painted cartoon epic: luminous high-contrast light, deep teal sea against amber lamplight, glowing rim light, fine brushwork on softly exaggerated faces | cream ocean-liner menu card with thin art nouveau border | deep teal, brass rivets, slow dark water |
| Die Hard | dark animated-noir action: black shadow shapes, angular jaws, one hard light, night blue with fire orange | yellow caption box with rough black edge | tower at night, lit window grid, vent slats |
| Christmas with the Kranks | warm mid-century magazine-cover oil painting: gentle humour, rosy faces, every household detail, soft window light | handwritten line on a small white gift tag | cream paper, red masthead, snowy suburban street |
| The Princess Bride | storybook ink and watercolour, deckled edges | hand-lettered ribbon | old book pages |
| Ghostbusters | 1980s cel animation with airbrushed slime glow | green neon balloon | brick firehouse, night sky |
| Jaws | bold flat 1970s screen-printed travel poster | block capitals on a beach sign | sea rising up the page |
| The Wizard of Oz | hand-tinted theatre lobby card | gold title-card script | sepia at the top turning to colour |
| Alien | grainy cathode-ray terminal art, green on black with one amber light | terminal text line | scan lines, ship corridor |
| Clueless | glossy 1990s teen-magazine collage, cut-out edges | sticker | plaid |

These are starting points. A new film deserves its own idea, so do not hand out the nearest row. Two films from the same decade or season should still look different.

Glossy 3D animated-movie art is what image tools drift to when a look is vague, so it makes every board look the same. Leave it out of your three suggestions, and say in `art.look` what the surface is really like: ink on newsprint, gouache on board, faded snapshot, screen print. If the user asks for it, do it well.

## Layouts

Pick one that suits the video, then change it. Each goes in the board's `theme.css`, and each has been checked at phone and desktop width.

**Lead picture.** One line everybody quotes, bigger than the rest. Put that button first.
```css
@media(min-width:700px){.c:first-child{grid-area:span 2/span 2}}
```

**Photo album.** Home videos. Loose prints, slightly crooked, with the title alone on the page.
```css
main{gap:26px 20px;padding-top:20px}
.c{border:0;border-radius:2px;padding:10px 10px 30px;box-shadow:0 4px 12px #0007}
.c:nth-child(3n+1){rotate:-1.6deg}.c:nth-child(3n){rotate:1.3deg}
header{min-height:0;background:none;border:0}header>img{display:none}
```

**One tall reel.** Few buttons, strong pictures, a story told in order. The header becomes a full-width still.
```css
main{max-width:720px;grid-template-columns:1fr;gap:6px}
.c{border:0;border-radius:0;box-shadow:none;padding:0}
header{min-height:420px}header>img{width:100%;-webkit-mask:none;mask:none}
```

The default title is slanted capitals with a thick outline. That suits a comic and little else. For a plain one:
```css
h1{font-style:normal;text-transform:none;transform:none;-webkit-text-stroke:0;filter:none}
```

## Icons

The replay, random and next symbols already take the board's colours. Match their line and button shape to the drawings as well. Change how they are drawn, never what they show, and keep each button at least 44px high.
```css
/* Fine and formal */ #nav button{flex:none;width:56px;height:56px;border:4px double var(--ink);border-radius:50%}#nav svg{stroke-width:1.5}
/* Comic ink */ #nav button{border-radius:0;box-shadow:3px 4px 0 var(--main)}#nav svg{stroke-width:3.4}
/* Hand-drawn */ #nav button{border-width:2px;border-radius:255px 18px 225px 18px/18px 225px 18px 255px}#nav svg{stroke-width:1.7;rotate:-4deg}
/* Newsprint */ #nav button{border:0;border-radius:0;background:none}#nav svg{stroke-width:1.9;stroke-linecap:square;stroke-linejoin:miter}
```

## Settings

Fields in `board.json`:
- `art.look` finishes the sentence "Redraw it as ...". One rich sentence.
- `art.lettering` finishes "Add exactly ..." and must be one object that holds the words. Use `"none"` when words would spoil the style; the page then prints the line under the picture.
- A picture named `style.jpg` or `style.png` in the board's folder is sent along as a style reference, if the user has one.

Likeness matters more than style. If faces drift, tone the exaggeration down in `art.look`.
